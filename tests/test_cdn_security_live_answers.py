"""Security analytics against answers captured from the live API on 2026-12-15 (10080 minutes, by reason and by rule):
the REST answer is what the SDK must give. The counters of the GraphQL answers are as served; that server did not have
``displayLabel`` and ``resolvedRule`` yet, so the two fields are written here as the contract of cubepath-graphql gives
them for these keys (schema/schema.graphql, CdnSecurityTopRow and CdnRuleRef). These tests hold that the SDK gives
``displayLabel`` back as the label; that ``displayLabel`` is the REST label is held by cubepath-graphql, which computes
it, and by the live smoke once it serves the field.

The zone is the made-up one of the fixtures. ``domain`` and ``retention_days`` have no GraphQL field: the SDK gives ""
and 0. ``visitor_data_visible`` is True by ip, user_agent and ja4, which the server refuses without cdn_visitors:view,
and False by the other dimensions (REST answered True for each of them to that token).
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from cubepath import APIError, CubePathClient
from cubepath.models import CDNSecurityAnalyticsParams, CDNSecurityTopResponse

ZONE = "3f0c9b1e-5a6d-4c7e-9f21-0a1b2c3d4e5f"

# (key, REST label, events, blocked, challenged, monitored, rate_limited), as the REST route answered.
BY_REASON = [
    ("bot_js_score", "Browser signals scored low", 6171, 38, 0, 6133, 0),
    ("bot_tool_ua", "bot_tool_ua", 396, 26, 0, 370, 0),
    ("bot_no_score", "No browser signals after several pages", 310, 0, 0, 310, 0),
    ("bot_no_client_hints", "bot_no_client_hints", 79, 9, 0, 70, 0),
    ("js_challenge", "js_challenge", 23, 0, 23, 0, 0),
    ("bot_no_accept_language", "bot_no_accept_language", 20, 20, 0, 0, 0),
    ("bot_fake_crawler", "bot_fake_crawler", 5, 3, 0, 2, 0),
    ("bot_ja4_mismatch", "Browser fingerprint does not match its User-Agent", 3, 0, 0, 3, 0),
    ("invalid_method", "invalid_method", 3, 3, 0, 0, 0),
]
BY_RULE = [
    ("bf_js", "Bot protection: browser signals", 6171, 38, 0, 6133, 0),
    ("bf_tool", "Bot protection: known scripting tool", 408, 26, 12, 370, 0),
    ("bf_nojs", "Bot protection: no browser signals", 312, 0, 2, 310, 0),
    ("bf_chr", "Bot protection: browser without client hints", 81, 9, 2, 70, 0),
    ("bf_nav", "Bot protection: browser without Accept-Language", 20, 20, 0, 0, 0),
    ("bf_ja4", "Bot protection: browser fingerprint mismatch", 8, 0, 5, 3, 0),
    ("bf_fake", "Bot protection: fake search crawler", 7, 3, 2, 2, 0),
    ("allow_methods", "allow_methods", 3, 3, 0, 0, 0),
]


def client_for(answer: dict[str, Any]) -> tuple[CubePathClient, list[httpx.Request]]:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        assert request.method == "POST" and request.url.path == "/graphql", "a REST call was made"
        return httpx.Response(200, json=answer)

    client = CubePathClient(
        "test-token",
        base_url="https://api.test",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        rate_limit_interval=0,
        max_retries=0,
    )
    return client, calls


def graphql_row(row: tuple[Any, ...], resolved: dict[str, Any] | None = None) -> dict[str, Any]:
    key, display, events, blocked, challenged, monitored, rate_limited = row
    out: dict[str, Any] = {"key": key, "label": key, "displayLabel": display}
    if resolved is not None:
        out["resolvedRule"] = resolved
    out.update(events=events, blocked=blocked, challenged=challenged, monitored=monitored, rateLimited=rate_limited)
    return out


def rest_answer(by: str, rows: list[tuple[Any, ...]], visible: bool = False) -> dict[str, Any]:
    return {
        "zone_uuid": ZONE,
        "period_minutes": 10080,
        "by": by,
        "visitor_data_visible": visible,
        "data": [
            {
                "key": key,
                "label": label,
                "events": events,
                "blocked": blocked,
                "challenged": challenged,
                "monitored": monitored,
                "rate_limited": rate_limited,
            }
            for key, label, events, blocked, challenged, monitored, rate_limited in rows
        ],
    }


def test_by_reason_gives_the_rest_labels() -> None:
    client, calls = client_for({"data": {"cdnSecurityTop": [graphql_row(r) for r in BY_REASON]}})
    result = client.cdn.security_analytics(ZONE, "reason", CDNSecurityAnalyticsParams(minutes=10080))
    assert result == CDNSecurityTopResponse.from_dict(rest_answer("reason", BY_REASON))
    assert len(calls) == 1
    query = json.loads(calls[0].content)["query"]
    assert "displayLabel" in query and "resolvedRule" not in query


def test_by_rule_gives_the_rest_labels_with_one_request() -> None:
    def system(name: str | None) -> dict[str, Any]:
        return {"kind": "system", "uuid": None, "name": name, "type": None}

    # Every rule of this zone's answer is a protection of the platform; allow_methods is a system rule with no name.
    rows = [graphql_row(r, system(r[1] if r[0] != "allow_methods" else None)) for r in BY_RULE]
    client, calls = client_for({"data": {"cdnSecurityTop": rows}})
    result = client.cdn.security_analytics(ZONE, "rule", CDNSecurityAnalyticsParams(minutes=10080))
    assert result == CDNSecurityTopResponse.from_dict(rest_answer("rule", BY_RULE))
    # Before, the SDK read GET /cdn/zones/{zone}/rules and /waf-rules to name the rules; now the server names them.
    assert len(calls) == 1
    sent = json.loads(calls[0].content)
    assert sent["variables"] == {"zoneUuid": ZONE, "minutes": 10080, "by": "RULE", "limit": 20}
    assert "displayLabel resolvedRule { kind uuid name type }" in sent["query"]


def test_visitor_groups_say_the_visitor_is_visible() -> None:
    """By ip, user_agent and ja4 REST answered visitor_data_visible true (and a 403 without cdn_visitors:view); GraphQL
    refuses those groups without the permission too, so an answer says it. The keys are made up: the live ones are
    visitor data."""
    rows = {
        "ip": [("192.0.2.10", "192.0.2.10", 3, 3, 0, 0, 0)],
        "user_agent": [("curl/8.5.0", "curl/8.5.0", 26, 26, 0, 0, 0)],
        "ja4": [("t13d1516h2_8daaf6152771_02713d6af862", "t13d1516h2_8daaf6152771_02713d6af862", 5, 0, 5, 0, 0)],
    }
    for by, by_rows in rows.items():
        client, calls = client_for({"data": {"cdnSecurityTop": [graphql_row(r) for r in by_rows]}})
        result = client.cdn.security_analytics(ZONE, by, CDNSecurityAnalyticsParams(minutes=10080))
        assert result == CDNSecurityTopResponse.from_dict(rest_answer(by, by_rows, visible=True)), by
        assert result.visitor_data_visible is True and len(calls) == 1

    client, _ = client_for({"data": {"cdnSecurityTop": [graphql_row(r) for r in BY_REASON]}})
    assert client.cdn.security_analytics(ZONE, "reason").visitor_data_visible is False


def test_a_visitor_group_without_the_permission_is_a_403() -> None:
    forbidden = {
        "data": None,
        "errors": [
            {
                "message": "Visitor data requires the cdn_visitors:view permission.",
                "path": ["cdnSecurityTop"],
                "extensions": {"code": "FORBIDDEN", "reason": "visitor_permission", "field": "by"},
            }
        ],
    }
    client, calls = client_for(forbidden)
    with pytest.raises(APIError) as caught:
        client.cdn.security_analytics(ZONE, "ip")
    assert caught.value.status_code == 403 and len(calls) == 1
