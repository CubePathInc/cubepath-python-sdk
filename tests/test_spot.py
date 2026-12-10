from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any

import httpx
import pytest

from cubepath import CubePathClient, StorageEventSignatureError, verify_storage_event_signature
from cubepath.models import (
    SPOT_EVENT_INTERRUPTION_NOTICE,
    VPS,
    CreateSpotEventRuleRequest,
    SpotEvent,
    UpdateSpotEventRuleRequest,
    VPSPlan,
    VPSPlanOption,
)

INTERRUPTION = {
    "id": "6f1c2a0e-8b1d-4c63-9e1f-0a5b7d3c9e11",
    "vps_id": 12345,
    "vps_name": "worker-7",
    "plan_name": "gp.small.spot",
    "location": "us-mia-1",
    "project_id": 7,
    "kubernetes": None,
    "action": "delete",
    "state": "notified",
    "notice_at": "2026-12-10T10:00:00Z",
    "action_at": "2026-12-10T10:02:00Z",
    "hard_stop_at": "2026-12-10T10:02:30Z",
    "completed_at": None,
}
RULE = {
    "uuid": "7a1d",
    "name": "failover",
    "destination_uuid": "0b0e",
    "destination_name": "Main hook",
    "events": ["vps.spot.interruption_notice", "vps.spot.interrupted"],
    "project_id": None,
    "enabled": True,
    "created_at": "2026-12-10T10:00:00Z",
    "updated_at": None,
}


def make_client(responses: dict[str, Any]) -> tuple[CubePathClient, list[httpx.Request]]:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json=responses.get(f"{request.method} {request.url.path}", {}))

    client = CubePathClient(
        "test-token",
        base_url="https://api.test",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        rate_limit_interval=0,
    )
    return client, calls


def test_plan_and_vps_spot_fields() -> None:
    assert VPSPlan.from_dict({"plan_name": "gp.small.spot", "spot": True}).spot is True
    assert VPSPlan.from_dict({"plan_name": "gp.small"}).spot is False
    assert VPSPlanOption.from_dict({"plan_name": "gp.small.spot", "spot": True}).spot is True

    plain = VPS.from_dict({"id": "1", "spot": None})
    assert plain.spot is None

    quiet = VPS.from_dict({"id": "1", "spot": {"interruption": None, "interruption_risk": "elevated"}})
    assert quiet.spot is not None
    assert quiet.spot.interruption is None
    assert quiet.spot.interruption_risk == "elevated"

    noticed = VPS.from_dict(
        {
            "id": "1",
            "spot": {
                "interruption": {
                    "id": "u1",
                    "action": "delete",
                    "notice_at": "a",
                    "action_at": "b",
                    "hard_stop_at": "c",
                },
                "interruption_risk": "normal",
            },
        }
    )
    assert noticed.spot is not None and noticed.spot.interruption is not None
    assert noticed.spot.interruption.hard_stop_at == "c"


def test_vps_spot_and_history() -> None:
    client, calls = make_client(
        {
            "GET /vps/12345/spot": {"interruption": None, "interruption_risk": "normal"},
            "GET /vps/12345/spot/interruptions": {
                "interruptions": [INTERRUPTION],
                "next_before": "2026-12-10T10:00:00Z",
            },
        }
    )
    spot = client.vps.spot(12345)
    assert spot.interruption is None and spot.interruption_risk == "normal"

    page = client.vps.spot_interruptions(12345, state="notified", limit=10, before="2026-12-11T00:00:00Z")
    assert page.next_before == "2026-12-10T10:00:00Z"
    item = page.interruptions[0]
    assert item.vps_id == 12345 and item.kubernetes is None and item.completed_at is None
    assert dict(calls[1].url.params) == {"state": "notified", "limit": "10", "before": "2026-12-11T00:00:00Z"}


def test_list_interruptions_filters_and_kubernetes() -> None:
    k8s = {**INTERRUPTION, "kubernetes": {"cluster_uuid": "c1", "pool_uuid": "p1"}}
    client, calls = make_client({"GET /spot/interruptions": {"interruptions": [k8s], "next_before": None}})
    page = client.spot.list_interruptions(state="cancelled", project_id=7, vps_id=12345, since="2026-12-01T00:00:00Z")
    assert page.next_before is None
    assert page.interruptions[0].kubernetes is not None
    assert page.interruptions[0].kubernetes.pool_uuid == "p1"
    assert dict(calls[0].url.params) == {
        "limit": "50",
        "state": "cancelled",
        "project_id": "7",
        "vps_id": "12345",
        "since": "2026-12-01T00:00:00Z",
    }


def test_capacity() -> None:
    client, calls = make_client(
        {
            "GET /spot/capacity": {
                "generated_at": "2026-12-10T10:00:00Z",
                "window_days": 30,
                "plans": [
                    {
                        "plan_name": "gp.small.spot",
                        "location": "us-mia-1",
                        "available": True,
                        "interruptions_30d": 3,
                        "instance_months_30d": 412.5,
                        "interruption_rate_30d": 0.0073,
                        "interruption_band": "<5%",
                    }
                ],
            }
        }
    )
    cap = client.spot.capacity(location="us-mia-1", plan_name="gp.small.spot")
    assert cap.window_days == 30
    assert cap.plans[0].available and cap.plans[0].interruption_band == "<5%"
    assert cap.plans[0].instance_months_30d == 412.5
    assert dict(calls[0].url.params) == {"location": "us-mia-1", "plan_name": "gp.small.spot"}
    client.spot.capacity()
    assert not calls[1].url.params


def test_event_rules_crud() -> None:
    client, calls = make_client(
        {
            "GET /spot/event-rules": [RULE],
            "POST /spot/event-rules": RULE,
            "PUT /spot/event-rules/7a1d": {**RULE, "enabled": False},
            "DELETE /spot/event-rules/7a1d": {"detail": "ok"},
        }
    )
    rules = client.spot.list_event_rules()
    assert rules[0].project_id is None and rules[0].destination_name == "Main hook"

    created = client.spot.create_event_rule(
        CreateSpotEventRuleRequest(name="failover", destination_uuid="0b0e", events=list(RULE["events"]))
    )
    assert created.uuid == "7a1d"
    assert json.loads(calls[1].content) == {
        "name": "failover",
        "destination_uuid": "0b0e",
        "events": RULE["events"],
        "project_id": None,
        "enabled": True,
    }

    updated = client.spot.update_event_rule("7a1d", UpdateSpotEventRuleRequest(enabled=False))
    assert updated.enabled is False
    assert json.loads(calls[2].content) == {"enabled": False}

    client.spot.delete_event_rule("7a1d")
    assert calls[3].method == "DELETE"


def test_event_parse_and_signature() -> None:
    body = json.dumps(
        {
            "id": "evt_6f1c2a0e8b1d4c639e1f0a5b7d3c9e11",
            "type": SPOT_EVENT_INTERRUPTION_NOTICE,
            "created_at": "2026-12-10T10:00:00Z",
            "data": {
                "vps_id": 12345,
                "vps_name": "worker-7",
                "project_id": 7,
                "plan_name": "gp.small.spot",
                "location": "us-mia-1",
                "kubernetes": None,
                "interruption": {
                    "id": "u1",
                    "action": "delete",
                    "state": "notified",
                    "notice_at": "2026-12-10T10:00:00Z",
                    "action_at": "2026-12-10T10:02:00Z",
                    "hard_stop_at": "2026-12-10T10:02:30Z",
                    "completed_at": None,
                },
            },
        }
    )
    secret, ts = "whsec_test", "1790000000"
    sig = hmac.new(secret.encode(), f"{ts}.{body}".encode(), hashlib.sha256).hexdigest()
    verify_storage_event_signature(secret, ts, body, f"v1={sig}", now=1790000000.0)
    with pytest.raises(StorageEventSignatureError):
        verify_storage_event_signature(secret, ts, body + " ", f"v1={sig}", now=1790000000.0)

    event = SpotEvent.from_dict(json.loads(body))
    assert event.type == "vps.spot.interruption_notice"
    assert event.interruption is not None
    assert event.interruption.action_at == "2026-12-10T10:02:00Z"
    assert event.interruption.vps_name == "worker-7"
    assert event.risk is None

    risk = SpotEvent.from_dict(
        {
            "id": "evt_1",
            "type": "vps.spot.interruption_risk",
            "created_at": "x",
            "data": {"vps_id": 1, "risk": {"level": "elevated", "since": "x"}},
        }
    )
    assert risk.interruption is None and risk.risk == {"level": "elevated", "since": "x"}


def _event_body(type_: str, **extra: Any) -> dict[str, Any]:
    return {
        "id": "evt_1",
        "type": type_,
        "created_at": "2026-12-10T10:00:00Z",
        "data": {
            "vps_id": 1,
            "vps_name": "worker-1",
            "project_id": 7,
            "plan_name": "gp.small.spot",
            "location": "us-mia-1",
            **extra,
        },
    }


@pytest.mark.parametrize(
    ("type_", "state", "completed_at"),
    [
        ("vps.spot.interrupted", "completed", "2026-12-10T10:02:05Z"),
        ("vps.spot.interruption_cancelled", "cancelled", "2026-12-10T10:01:00Z"),
    ],
)
def test_event_worker_and_completed(type_: str, state: str, completed_at: str) -> None:
    body = _event_body(
        type_,
        kubernetes={"cluster_uuid": "c1", "pool_uuid": "p1"},
        interruption={**INTERRUPTION, "state": state, "completed_at": completed_at},
    )
    body["delivery"] = {"id": "dlv_1", "attempt": 2}
    event = SpotEvent.from_dict(body)
    assert event.kubernetes is not None and event.kubernetes.pool_uuid == "p1"
    assert event.interruption is not None
    assert event.interruption.state == state
    assert event.interruption.completed_at == completed_at
    assert event.interruption.kubernetes is not None and event.interruption.kubernetes.cluster_uuid == "c1"
    assert event.delivery == {"id": "dlv_1", "attempt": 2}


def test_event_without_delivery() -> None:
    assert SpotEvent.from_dict(_event_body("vps.spot.interruption_risk")).delivery is None


def test_models_tolerate_missing_fields() -> None:
    from cubepath.models import SpotCapacityPlan, SpotInterruptionNotice

    plan = SpotCapacityPlan.from_dict({"plan_name": "gp.small.spot"})
    assert plan.available is False and plan.interruptions_30d == 0 and plan.interruption_band == ""
    notice = SpotInterruptionNotice.from_dict({"id": "u1"})
    assert notice.id == "u1" and notice.action_at == ""


def test_update_rule_body_sent_as_is() -> None:
    assert UpdateSpotEventRuleRequest(events=[], enabled=False).to_dict() == {"events": [], "enabled": False}
    client, calls = make_client({"PUT /spot/event-rules/7a1d": RULE})
    client.spot.update_event_rule("7a1d", UpdateSpotEventRuleRequest(name="n", events=[], enabled=False))
    assert json.loads(calls[0].content) == {"name": "n", "events": [], "enabled": False}


def test_null_project_id_becomes_zero() -> None:
    from cubepath.models import SpotInterruption

    body = _event_body("vps.spot.interruption_risk")
    body["data"]["project_id"] = None
    assert SpotEvent.from_dict(body).project_id == 0
    assert SpotInterruption.from_dict({"id": "u1", "project_id": None}).project_id == 0
