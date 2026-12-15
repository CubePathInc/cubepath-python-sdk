"""Contract tests: every method moved from REST to GraphQL gives, for the recorded GraphQL answer, what the REST route
answered (tests/fixtures/restshape, copied from testdata/restshape of cubepath-graphql by scripts/sync-restshape.sh;
the last sync, of 2026-12-15 from branch cdnlogs-rule-labels, adds displayLabel and resolvedRule).

Each fixture directory holds rest.request.json, rest.response.json, graphql.query.graphql, graphql.variables.json and
graphql.response.json. The tests check three things per route: the SDK sends the fixture's document (same tokens) and
variables, and the value it returns is the REST answer. Where the REST answer holds something GraphQL does not carry, or
where the fixture and the code of cubepath-api disagree, the difference is named in DIFFERENCES below and asserted
as such: nothing is silently skipped.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from cubepath import CubePathClient
from cubepath.exceptions import APIError
from cubepath.models import (
    CDNMetricsParams,
    CDNSecurityAnalyticsParams,
    CDNSecurityTimelineParams,
    CDNSecurityTimelinePoint,
    CDNSecurityTopResponse,
    CDNTopJa4Response,
    DDoSTrafficCapture,
    DDoSTrafficCaptureRequest,
    DDoSTrafficStats,
    DDoSTrafficStatsRequest,
    KubernetesMetrics,
    ManagedDatabaseMetrics,
    ObjectStorageEventDeliveries,
    ObjectStorageUsage,
)
from cubepath.services import _graphql as gql

FIXTURES = Path(__file__).parent / "fixtures" / "restshape"
INDEX = json.loads((FIXTURES / "index.json").read_text())
IDS = [r["id"] for r in INDEX["routes"] if "python-sdk" in r["consumers"]]

# Keys of the REST answers GraphQL does not carry (the caller knows the zone and the window it asked for).
WINDOW_KEYS = ("domain", "from", "to")

# Where the SDK answer differs from the fixture's REST answer, and why. Each entry is asserted, not ignored.
DIFFERENCES: dict[str, str] = {
    "cdn-metrics-top-countries": (
        "country_name: the fixture holds the English name; the REST route of cubepath-api answers the code in "
        "country_name too (cdn_endpoints.py get_zone_top_countries), and so does the SDK."
    ),
    "cdn-metrics-origin-servers": (
        "origin_uuid, origin_name, enabled, is_backup, priority, weight and health_* are joined from the origins of "
        "the zone by REST: GraphQL has none of them, they are None. share_pct has one decimal and last_seen has no "
        "milliseconds in cubepath-api (cdn_origin_metrics.py _row); the fixture has two decimals and milliseconds."
    ),
    "cdn-security-analytics": (
        "retention_days and visitor_data_visible have no GraphQL field: 0, and False by reason (only a group of "
        "visitor data, which the server refuses without cdn_visitors:view, says it is True)."
    ),
    "cdn-security-analytics-rule": (
        "retention_days and visitor_data_visible have no GraphQL field: 0, and False by rule."
    ),
}


def read(route: str, name: str) -> Any:
    return json.loads((FIXTURES / route / name).read_text())


def tokens(document: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9_$!]+|[^\sA-Za-z0-9_$!]", document)


class Recorder:
    def __init__(self, answers: list[Any]) -> None:
        self.answers = answers
        self.requests: list[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        assert request.method == "POST" and request.url.path == "/graphql", "a REST call was made"
        return httpx.Response(200, json=self.answers[len(self.requests) - 1])

    @property
    def sent(self) -> list[dict[str, Any]]:
        return [json.loads(r.content) for r in self.requests]


def client_for(answers: list[Any]) -> tuple[CubePathClient, Recorder]:
    rec = Recorder(answers)
    client = CubePathClient(
        "test-token",
        base_url="https://api.test",
        http_client=httpx.Client(transport=httpx.MockTransport(rec.handler)),
        rate_limit_interval=0,
        max_retries=0,
    )
    return client, rec


def metric_params(query: dict[str, Any]) -> CDNMetricsParams:
    return CDNMetricsParams(
        minutes=query.get("minutes"),
        interval_seconds=query.get("interval_seconds"),
        limit=query.get("limit"),
        group_by=query.get("group_by", ""),
    )


def zone_of(request: dict[str, Any]) -> str:
    return request["path"].split("/")[3]


# route id -> (call on the SDK, model the return value has when the method returns one)
Call = Callable[[CubePathClient, dict[str, Any]], Any]


def cdn_metric(client: CubePathClient, req: dict[str, Any]) -> Any:
    metric_type = req["path"].rsplit("/", 1)[1]
    return client.cdn.get_metrics(zone_of(req), metric_type, metric_params(req["query"]))


def security_analytics(client: CubePathClient, req: dict[str, Any]) -> Any:
    q = req["query"]
    return client.cdn.security_analytics(
        zone_of(req), q["by"], CDNSecurityAnalyticsParams(minutes=q["minutes"], limit=q["limit"])
    )


def security_timeline(client: CubePathClient, req: dict[str, Any]) -> Any:
    q = req["query"]
    return client.cdn.security_timeline(
        zone_of(req), CDNSecurityTimelineParams(minutes=q["minutes"], bucket=q["bucket"])
    )


def capture(client: CubePathClient, req: dict[str, Any]) -> Any:
    b = req["body"]
    return client.ddos_mitigation.capture_traffic(
        DDoSTrafficCaptureRequest(
            start_time=b["start_time"],
            end_time=b["end_time"],
            destination_ip=b["destination_ip"],
            include_protocols=b["include_protocols"],
            limit=b["limit"],
        )
    )


def stats(client: CubePathClient, req: dict[str, Any]) -> Any:
    b = req["body"]
    return client.ddos_mitigation.get_traffic_stats(
        DDoSTrafficStatsRequest(
            start_time=b["start_time"],
            end_time=b["end_time"],
            destination_ips=b["destination_ips"],
            interval=b["interval"],
        )
    )


def k8s_metrics(client: CubePathClient, req: dict[str, Any]) -> Any:
    return client.kubernetes.get_metrics(req["path"].split("/")[2], req["query"]["time_range"])


def k8s_node_metrics(client: CubePathClient, req: dict[str, Any]) -> Any:
    parts = req["path"].split("/")
    return client.kubernetes.get_node_metrics(parts[2], parts[4], req["query"]["time_range"])


def mdb_metrics(client: CubePathClient, req: dict[str, Any]) -> Any:
    q = req["query"]
    return client.managed_databases.get_metrics(
        req["path"].split("/")[2], metrics=q["metrics"].split(","), time_range=q["time_range"]
    )


def deliveries(client: CubePathClient, req: dict[str, Any]) -> Any:
    return client.object_storage.list_event_deliveries(req["path"].split("/")[3], limit=req["query"]["limit"])


def usage(client: CubePathClient, req: dict[str, Any]) -> Any:
    return client.object_storage.get_usage(period=req["query"]["period"])


def top_ja4(client: CubePathClient, req: dict[str, Any]) -> Any:
    return client.cdn.get_metrics_top_ja4(zone_of(req), metric_params(req["query"]))


CALLS: dict[str, Call] = {
    "cdn-metrics-top-ja4": top_ja4,
    "cdn-security-analytics": security_analytics,
    "cdn-security-analytics-rule": security_analytics,
    "cdn-security-timeline": security_timeline,
    "ddos-traffic-capture": capture,
    "ddos-traffic-stats": stats,
    "kubernetes-metrics": k8s_metrics,
    "kubernetes-node-metrics": k8s_node_metrics,
    "managed-database-metrics": mdb_metrics,
    "object-storage-event-deliveries": deliveries,
    "object-storage-usage": usage,
}

# The methods that return a model: the expected value is the model built from the REST answer.
MODELS: dict[str, Callable[[Any], Any]] = {
    "cdn-metrics-top-ja4": CDNTopJa4Response.from_dict,
    "cdn-security-analytics": CDNSecurityTopResponse.from_dict,
    "cdn-security-analytics-rule": CDNSecurityTopResponse.from_dict,
    "cdn-security-timeline": lambda d: [CDNSecurityTimelinePoint.from_dict(p) for p in d],
    "ddos-traffic-capture": DDoSTrafficCapture.from_dict,
    "ddos-traffic-stats": DDoSTrafficStats.from_dict,
    "kubernetes-metrics": KubernetesMetrics.from_dict,
    "kubernetes-node-metrics": KubernetesMetrics.from_dict,
    "managed-database-metrics": ManagedDatabaseMetrics.from_dict,
    "object-storage-event-deliveries": ObjectStorageEventDeliveries.from_dict,
    "object-storage-usage": ObjectStorageUsage.from_dict,
}


def expected_rest(route: str) -> Any:
    """The REST answer of the fixture as the SDK must give it, after the documented differences."""
    rest = read(route, "rest.response.json")
    if isinstance(rest, dict) and route != "cdn-metrics-summary":
        rest = {k: v for k, v in rest.items() if k not in WINDOW_KEYS}
    if route == "cdn-metrics-top-countries":
        for row in rest["data"]:
            row["country_name"] = row["country_code"]
    if route == "cdn-metrics-origin-servers":
        total = sum(r["origin_requests"] for r in rest["data"])
        for row in rest["data"]:
            row["share_pct"] = round(row["origin_requests"] * 100 / total, 1)
            row["last_seen"] = row["last_seen"].replace(".000Z", "Z")
    if route in ("cdn-security-analytics", "cdn-security-analytics-rule"):
        rest["retention_days"] = 0
        rest["visitor_data_visible"] = False
    return rest


def graphql_answer(route: str) -> dict[str, Any]:
    answer = read(route, "graphql.response.json")
    if route == "kubernetes-node-metrics":
        # The REST route gave millicores; GraphQL a ratio of the allocatable CPU (2000 m in this fixture), which the
        # SDK needs in order to give the millicores back.
        for node in answer["data"]["kubernetesCluster"]["nodes"]:
            node["allocatable"] = {"cpuM": 2000}
    return answer


def fixture_call(route: str) -> tuple[Any, Recorder]:
    request = read(route, "rest.request.json")
    answers: list[Any] = [graphql_answer(route)]
    if route == "object-storage-event-deliveries":
        answers.append({"data": {"b0": {"name": "assets-prod"}}})
    client, rec = client_for(answers)
    call = CALLS.get(route, cdn_metric)
    return call(client, request), rec


def test_the_fixtures_of_this_sdk_are_all_covered() -> None:
    assert len(IDS) == 34
    assert set(CALLS) <= set(IDS)
    assert {"cdn-metrics-summary", "cdn-metrics-bandwidth-region", "cdn-metrics-bandwidth-time"} <= set(IDS)
    assert set(DIFFERENCES) <= set(IDS)


@pytest.mark.parametrize("route", [r for r in IDS if r != "cdn-metrics-summary"])
def test_the_sdk_returns_what_the_rest_route_answered(route: str) -> None:
    result, _ = fixture_call(route)
    expected = expected_rest(route)
    if route in MODELS:
        expected = MODELS[route](expected)
    assert result == expected


@pytest.mark.parametrize("route", [r for r in IDS if r != "cdn-metrics-summary"])
def test_the_sdk_sends_the_fixture_document_and_variables(route: str) -> None:
    _, rec = fixture_call(route)
    sent = rec.sent[0]
    variables = read(route, "graphql.variables.json")
    if route == "kubernetes-node-metrics":
        # One more field (the allocatable CPU) and every series of the server: see test_node_metrics below.
        assert sent["variables"] == variables
        assert "allocatable { cpuM }" in sent["query"]
        return
    assert tokens(sent["query"]) == tokens((FIXTURES / route / "graphql.query.graphql").read_text())
    assert sent["variables"] == variables


def test_security_analytics_by_rule_takes_the_names_from_the_server() -> None:
    """The label of each row is displayLabel: a rule of the zone, a protection of the platform, or the key when the rule
    has no name (allow_methods, waf, a rule deleted since). One GraphQL request: the SDK reads no rule of the zone."""
    route = "cdn-security-analytics-rule"
    result, rec = fixture_call(route)
    rows = read(route, "graphql.response.json")["data"]["cdnSecurityTop"]
    assert len(rec.requests) == 1
    assert [r.label for r in result.data] == [r["displayLabel"] for r in rows]
    assert [r.label for r in result.data] == [
        "Under attack",
        "Block scanners",
        "Bot protection: browser signals",
        "allow_methods",
        "waf",
        "r0b0c0d0e_blk",
    ]
    assert any(r["label"] != r["displayLabel"] for r in rows)


def test_summary_with_the_previous_period() -> None:
    """The summary document of the fixture asks for the comparison; the SDK does not (CDNMetricsParams has no compare)
    so the shaping of previous and delta is checked on the helper the document is built with."""
    route = "cdn-metrics-summary"
    request = read(route, "rest.request.json")
    metric, document, variables, ctx, region = gql.metric_request(
        zone_of(request), "summary", metric_params(request["query"]), compare=True
    )
    assert tokens(document) == tokens((FIXTURES / route / "graphql.query.graphql").read_text())
    assert variables == read(route, "graphql.variables.json")
    shaped = gql.shape_metric(metric, read(route, "graphql.response.json")["data"], ctx, region=region)
    expected = {k: v for k, v in read(route, "rest.response.json").items() if k != "domain"}
    assert shaped == expected


def test_summary_without_the_comparison_through_the_client() -> None:
    route = "cdn-metrics-summary"
    request = read(route, "rest.request.json")
    answer = read(route, "graphql.response.json")
    answer["data"]["cdnSummary"].pop("previous")
    answer["data"]["cdnSummary"].pop("delta")
    client, rec = client_for([answer])
    result = client.cdn.get_metrics_summary(zone_of(request), CDNMetricsParams(minutes=30))
    # Without the comparison REST answers "previous": null and "delta": null; the keys are there.
    expected = {k: v for k, v in read(route, "rest.response.json").items() if k != "domain"}
    expected["previous"] = expected["delta"] = None
    assert result == expected
    assert result["previous"] is None and result["delta"] is None
    assert rec.sent[0]["variables"] == {"zoneUuid": zone_of(request), "minutes": 30}
    assert "previous" not in rec.sent[0]["query"] and "compare" not in rec.sent[0]["query"]


@pytest.mark.parametrize("route", sorted(DIFFERENCES))
def test_each_documented_difference_is_real(route: str) -> None:
    """If the fixture and the SDK ever agree, the entry of DIFFERENCES is stale."""
    raw = read(route, "rest.response.json")
    result, _ = fixture_call(route)
    if route in MODELS:
        raw = MODELS[route](raw)
    assert result != raw


def test_node_metrics() -> None:
    """The kubelet series are renamed and rescaled as the fixture's note says, and the server series are prefixed."""
    result, _ = fixture_call("kubernetes-node-metrics")
    assert set(result.metrics) == {"ready", "cpu_m", "mem_bytes"} | {
        "vps_" + m
        for m in (
            "cpu_usage",
            "disk_read_usage",
            "disk_write_usage",
            "network_receive_usage",
            "network_transmit_usage",
            "memory_usage",
        )
    }
    assert [p[1] for p in result.metrics["cpu_m"]] == [400.0, 500.0, 450.0]
    assert result.metrics["vps_cpu_usage"][0] == [1796116800, 0.21]


def test_managed_database_metrics_variables_and_errors() -> None:
    answer = {
        "data": {
            "managedDatabase": {
                "metrics": {
                    "start": 1,
                    "end": 2,
                    "step": 30,
                    "series": [
                        {"name": "up", "unit": "RATIO", "points": []},
                        {"name": "cpu", "unit": "RATIO", "points": [{"ts": 1, "value": 0.5}]},
                    ],
                }
            }
        }
    }
    client, rec = client_for([answer, answer])
    result = client.managed_databases.get_metrics("m1")
    assert result == ManagedDatabaseMetrics(start=1, end=2, step=30, metrics={"up": [], "cpu": [[1, 0.5]]})
    client.managed_databases.get_metrics("m1", metrics=["cpu"], time_range="7d")
    assert rec.sent[0]["variables"] == {"uuid": "m1", "range": "H1"}
    assert rec.sent[1]["variables"] == {"uuid": "m1", "range": "D7", "metrics": ["cpu"]}

    # A range GraphQL has no enum for is refused before any request, and there is no REST fallback.
    client, rec = client_for([])
    with pytest.raises(APIError) as bad:
        client.managed_databases.get_metrics("m1", time_range="2h")
    assert bad.value.status_code == 400 and rec.requests == []

    client, _ = client_for([{"data": {"managedDatabase": None}}])
    with pytest.raises(APIError) as missing:
        client.managed_databases.get_metrics("m1")
    assert missing.value.status_code == 404

    def failure(code: str) -> dict[str, Any]:
        return {"data": None, "errors": [{"message": "x", "extensions": {"code": code}}]}

    for code, status in (("BAD_USER_INPUT", 400), ("METRICS_UNAVAILABLE", 503)):
        client, _ = client_for([failure(code)])
        with pytest.raises(APIError) as err:
            client.managed_databases.get_metrics("m1", metrics=["x"])
        assert err.value.status_code == status
