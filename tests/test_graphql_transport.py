from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from cubepath import APIError, CubePathClient
from cubepath.client import SDK_VERSION
from cubepath.models import (
    CDNMetricsParams,
    CDNSecurityAnalyticsParams,
    CDNSecurityTimelineParams,
    DDoSTrafficCaptureRequest,
    DDoSTrafficStatsRequest,
)
from cubepath.services import _graphql as gql

ZONE = "3f0c9b1e-5a6d-4c7e-9f21-0a1b2c3d4e5f"


def make_client(*answers: Any) -> tuple[CubePathClient, list[httpx.Request]]:
    calls: list[httpx.Request] = []
    queue = list(answers)

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        answer = queue.pop(0) if len(queue) > 1 else queue[0]
        return httpx.Response(200, json=answer)

    client = CubePathClient(
        "test-token",
        base_url="https://api.test",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        rate_limit_interval=0,
        max_retries=0,
    )
    return client, calls


def sent(request: httpx.Request) -> dict[str, Any]:
    return json.loads(request.content)


# ── Headers ──────────────────────────────────────────────────────────────────


def test_every_request_names_the_client_rest_and_graphql() -> None:
    client, calls = make_client({"data": {"cdnTopUrls": []}})
    client.cdn.get_metrics_top_urls(ZONE)
    client.get("/cdn/zones")
    assert [c.url.path for c in calls] == ["/graphql", "/cdn/zones"]
    for call in calls:
        assert call.headers["X-CubePath-Client"] == f"cubepath-python-sdk/{SDK_VERSION}"
        assert call.headers["Authorization"] == "Bearer test-token"
        assert call.headers["User-Agent"] == f"cubepath-sdk-python/{SDK_VERSION}"


def test_a_custom_user_agent_does_not_replace_the_client_header() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json={"data": {"cdnTopUrls": []}})

    client = CubePathClient(
        "t",
        base_url="https://api.test",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        rate_limit_interval=0,
        user_agent="my-tool/1.0",
    )
    client.cdn.get_metrics_top_urls(ZONE)
    assert calls[0].headers["User-Agent"] == "my-tool/1.0"
    assert calls[0].headers["X-CubePath-Client"] == f"cubepath-python-sdk/{SDK_VERSION}"


# ── Errors by extensions.code ────────────────────────────────────────────────


def error(code: str, message: str = "m", **extensions: Any) -> dict[str, Any]:
    return {"data": None, "errors": [{"message": message, "extensions": {"code": code, **extensions}}]}


@pytest.mark.parametrize(
    "code,status",
    [
        ("UNAUTHENTICATED", 401),
        ("FORBIDDEN", 403),
        ("NOT_FOUND", 404),
        ("BAD_USER_INPUT", 400),
        ("QUERY_TOO_COMPLEX", 400),
        ("RATE_LIMITED", 429),
        ("METRICS_UNAVAILABLE", 503),
        ("INTERNAL_ERROR", 500),
        ("SOMETHING_NEW", 400),
    ],
)
def test_graphql_error_codes_map_to_the_status_rest_gave(code: str, status: int) -> None:
    client, _ = make_client(error(code, "boom"))
    with pytest.raises(APIError) as caught:
        client.cdn.get_metrics_top_urls(ZONE)
    assert caught.value.status_code == status and "boom" in caught.value.detail


def test_rate_limited_carries_retry_after_in_whole_seconds() -> None:
    client, _ = make_client(error("RATE_LIMITED", "slow down", reason="budget", retryAfterMs=1500))
    with pytest.raises(APIError) as caught:
        client.cdn.get_metrics_top_urls(ZONE)
    assert caught.value.is_rate_limited() and caught.value.retry_after == 2


def retrying_client(*answers: Any, max_retries: int = 2) -> tuple[CubePathClient, list[httpx.Request]]:
    client, calls = make_client(*answers)
    client._max_retries = max_retries
    return client, calls


def test_a_short_rate_limited_answer_is_retried_like_a_429(monkeypatch: pytest.MonkeyPatch) -> None:
    slept: list[float] = []
    monkeypatch.setattr("cubepath.client.time.sleep", slept.append)
    client, calls = retrying_client(
        error("RATE_LIMITED", "busy", reason="busy", retryAfterMs=250), {"data": {"cdnTopUrls": []}}
    )
    client.cdn.get_metrics_top_urls(ZONE)
    assert [c.url.path for c in calls] == ["/graphql", "/graphql"]
    assert slept == [0.25]


def test_rate_limited_is_raised_after_max_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    slept: list[float] = []
    monkeypatch.setattr("cubepath.client.time.sleep", slept.append)
    client, calls = retrying_client(error("RATE_LIMITED", "busy", retryAfterMs=1000), max_retries=2)
    with pytest.raises(APIError) as caught:
        client.cdn.get_metrics_top_urls(ZONE)
    assert caught.value.is_rate_limited() and caught.value.retry_after == 1
    assert len(calls) == 3 and slept == [1.0, 1.0]


def test_a_long_rate_limited_wait_is_raised_instead_of_slept(monkeypatch: pytest.MonkeyPatch) -> None:
    slept: list[float] = []
    monkeypatch.setattr("cubepath.client.time.sleep", slept.append)
    client, calls = retrying_client(error("RATE_LIMITED", "budget", reason="budget", retryAfterMs=600_000))
    with pytest.raises(APIError) as caught:
        client.cdn.get_metrics_top_urls(ZONE)
    assert caught.value.retry_after == 600 and len(calls) == 1 and slept == []


def test_other_errors_are_not_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("cubepath.client.time.sleep", lambda _s: None)
    client, calls = retrying_client(error("INTERNAL_ERROR"), {"data": {"cdnTopUrls": []}})
    with pytest.raises(APIError):
        client.cdn.get_metrics_top_urls(ZONE)
    assert len(calls) == 1


def test_visitor_permission_is_a_403_like_the_rest_route() -> None:
    client, _ = make_client(error("FORBIDDEN", "needs cdn_visitors:view", reason="visitor_permission"))
    with pytest.raises(APIError) as caught:
        client.cdn.get_metrics_top_user_agents(ZONE)
    assert caught.value.status_code == 403


def test_an_error_does_not_fall_back_to_rest() -> None:
    client, calls = make_client(error("INTERNAL_ERROR"))
    with pytest.raises(APIError):
        client.cdn.get_metrics_summary(ZONE)
    assert [c.url.path for c in calls] == ["/graphql"]


# ── CDN metrics ──────────────────────────────────────────────────────────────


def test_the_rest_defaults_are_sent_explicitly() -> None:
    client, calls = make_client({"data": {"cdnRequests": [], "cdnTopUrls": [], "cdnOriginServers": []}})
    client.cdn.get_metrics_requests(ZONE)
    client.cdn.get_metrics_top_urls(ZONE)
    client.cdn.get_metrics(ZONE, "origin-servers")
    assert sent(calls[0])["variables"] == {"zoneUuid": ZONE, "minutes": 60, "intervalSeconds": 60}
    assert sent(calls[1])["variables"] == {"zoneUuid": ZONE, "minutes": 60, "limit": 20}
    assert sent(calls[2])["variables"] == {"zoneUuid": ZONE, "minutes": 60, "limit": 50}


def test_filters_become_a_cdn_filter_and_each_route_drops_the_ones_it_does_not_take() -> None:
    params = CDNMetricsParams(
        minutes=30,
        country="es, fr",
        asn="64496,64497",
        status_range="5xx",
        cache_status="hit",
        device_type="bot",
        path_prefix="/api",
    )
    codes = {"status2xx": 0, "status3xx": 0, "status4xx": 0, "status5xx": 0, "blocked": 0}
    client, calls = make_client(
        {"data": {"cdnTopUrls": [], "cdnTopCountries": [], "cdnStatusCodes": codes, "cdnBlocked": []}}
    )
    client.cdn.get_metrics_top_urls(ZONE, params)
    assert sent(calls[0])["variables"]["filter"] == {
        "countries": ["ES", "FR"],
        "asns": [64496, 64497],
        "statusRange": {"min": 500, "max": 600},
        "cacheStatus": "HIT",
        "deviceType": "BOT",
        "pathPrefix": "/api",
    }
    assert "$filter: CdnFilter" in sent(calls[0])["query"] and "filter: $filter" in sent(calls[0])["query"]
    # This endpoint IS the country breakdown, status-codes IS the status breakdown, blocked has no status or cache.
    client.cdn.get_metrics_top_countries(ZONE, params)
    assert "countries" not in sent(calls[1])["variables"]["filter"]
    client.cdn.get_metrics_status_codes(ZONE, params)
    assert set(sent(calls[2])["variables"]["filter"]) == {
        "countries",
        "asns",
        "cacheStatus",
        "deviceType",
        "pathPrefix",
    }
    client.cdn.get_metrics_blocked(ZONE, params)
    assert set(sent(calls[3])["variables"]["filter"]) == {"countries", "asns", "deviceType", "pathPrefix"}


def test_the_origin_routes_take_no_filter() -> None:
    client, calls = make_client({"data": {"cdnOriginSeries": []}})
    client.cdn.get_metrics(ZONE, "origin-timeseries", CDNMetricsParams(minutes=30, country="ES"))
    assert "filter" not in sent(calls[0])["variables"] and "filter" not in sent(calls[0])["query"]


def test_a_bad_filter_is_a_400_before_any_request() -> None:
    client, calls = make_client({"data": {}})
    for params in (
        CDNMetricsParams(asn="x"),
        CDNMetricsParams(status="x"),
        CDNMetricsParams(status_range="6xx"),
        CDNMetricsParams(cache_status="STALE"),
        CDNMetricsParams(device_type="fridge"),
        CDNMetricsParams(group_by="day"),
    ):
        with pytest.raises(APIError) as caught:
            client.cdn.get_metrics(ZONE, "bandwidth", params)
        assert caught.value.is_bad_request()
    assert calls == []


def test_a_metric_type_graphql_does_not_serve_is_not_sent_to_rest() -> None:
    client, calls = make_client({"data": {}})
    with pytest.raises(APIError) as caught:
        client.cdn.get_metrics(ZONE, "nope")
    assert caught.value.is_not_found() and "top-urls" in caught.value.detail
    assert calls == []


def test_waf_and_waf_events_are_served_from_the_cdn_waf_fields() -> None:
    """F11-R-05: the PHP SDK served them; the four SDKs now have the same surface."""
    summary = {
        "evaluated": 950000,
        "flagged": 630,
        "wouldBlock": 210,
        "blocked": 45,
        "skipped": 2000,
        "ruleset": "managed@2026.11",
        "notes": ["log mode"],
    }
    event = {
        "timestampMs": 1796118072345,
        "host": "www.shop.example",
        "method": "GET",
        "path": "/search",
        "status": 200,
        "country": "US",
        "asn": 64497,
        "clientIp": None,
        "score": 8,
        "wouldBlock": True,
        "ruleIds": ["942100"],
        "ruleset": "managed@2026.11",
        "requestId": "r1",
        "pop": "AMS",
    }
    client, calls = make_client(
        {
            "data": {
                "summary": summary,
                "rules": [{"ruleId": "942100", "category": "sqli", "description": "SQL injection", "hits": 410}],
                "paths": [{"path": "/search", "hits": 380}],
                "countries": [{"country": "US", "hits": 300}],
            }
        },
        {"data": {"cdnWafEvents": [event]}},
    )
    out = client.cdn.get_metrics(ZONE, "waf", CDNMetricsParams(minutes=30))
    assert list(out) == [
        "ruleset",
        "period_minutes",
        "evaluated",
        "flagged",
        "would_block",
        "blocked",
        "skipped",
        "top_rules",
        "top_paths",
        "top_countries",
        "notes",
    ]
    assert out["ruleset"] == "managed@2026.11" and out["top_rules"][0]["category"] == "sqli"
    assert out["top_countries"] == [{"country": "US", "hits": 300}]
    assert sent(calls[0])["variables"] == {"zoneUuid": ZONE, "minutes": 30}

    events = client.cdn.get_metrics(ZONE, "waf/events", CDNMetricsParams(minutes=30, limit=2))
    assert events["events"][0]["timestamp"] == "2026-12-01T09:41:12.345Z"
    assert events["events"][0]["client_ip"] is None and events["visitor_data_visible"] is False
    assert sent(calls[1])["variables"] == {"zoneUuid": ZONE, "minutes": 30, "limit": 2, "minScore": 0}


def test_bandwidth_by_region_uses_its_own_field() -> None:
    client, calls = make_client({"data": {"cdnBandwidthByRegion": [{"region": "", "bandwidth": 5, "requests": 2}]}})
    result = client.cdn.get_metrics_bandwidth(
        ZONE, CDNMetricsParams(minutes=30, group_by="region", interval_seconds=600)
    )
    assert sent(calls[0])["variables"] == {"zoneUuid": ZONE, "minutes": 30}
    assert result == {
        "zone_uuid": ZONE,
        "period_minutes": 30,
        "group_by": "region",
        "data": [{"region": "Unknown", "bandwidth": 5, "requests": 2}],
    }


def test_latency_without_samples_is_null_like_rest() -> None:
    empty = {"samples": 0, "p50": 0.0, "p95": 0.0, "p99": 0.0}
    client, _ = make_client({"data": {"cdnLatency": {"total": empty, "hit": empty, "miss": empty}}})
    result = client.cdn.get_metrics(ZONE, "latency")
    assert result["ttfb"]["hit"] == {"samples": 0, "p50_ms": None, "p95_ms": None, "p99_ms": None}


def test_the_origin_offload_is_empty_without_the_edge() -> None:
    row = {
        "originRequests": 10,
        "answered": 9,
        "failed": 1,
        "status2xx": 9,
        "status3xx": 0,
        "status4xx": 0,
        "status5xx": 0,
        "bytesRead": 100,
        "p50Ms": 1.0,
        "p95Ms": 2.0,
        "p99Ms": 3.0,
        "totalP95Ms": 4.0,
        "edgeIncluded": False,
        "edgeRequests": 0,
        "edgeBytes": 0,
    }
    client, _ = make_client({"data": {"cdnOriginSummary": row}})
    result = client.cdn.get_metrics(ZONE, "origin")
    assert result["edge_requests"] is None and result["offload_requests_pct"] is None
    assert result["error_rate"] == 10.0


# ── Security analytics ───────────────────────────────────────────────────────


def test_security_analytics_filters_and_defaults() -> None:
    rule = "0a1b2c3d-1111-4222-8333-444455556666"
    client, calls = make_client({"data": {"cdnSecurityTop": []}})
    client.cdn.security_analytics(
        ZONE, "country", CDNSecurityAnalyticsParams(action="blocked", reason="x", rule_uuid=rule)
    )
    assert sent(calls[0])["variables"] == {
        "zoneUuid": ZONE,
        "minutes": 60,
        "by": "COUNTRY",
        "limit": 20,
        "filter": {
            "actions": ["blocked"],
            "reason": "x",
            "ruleNames": [
                "r0a1b2c3d",
                "r0a1b2c3d111142228333444455556666",
                "r0a1b2c3d_blk",
                "r0a1b2c3d111142228333444455556666_blk",
            ],
        },
    }
    assert "$filter: CdnSecurityTopFilter" in sent(calls[0])["query"]
    with pytest.raises(APIError):
        client.cdn.security_analytics(ZONE, "planet")
    with pytest.raises(APIError):
        client.cdn.security_analytics(ZONE, "ip", CDNSecurityAnalyticsParams(action="sleepy"))
    assert len(calls) == 1


def test_security_analytics_labels_come_from_the_server() -> None:
    """label is displayLabel as served: the SDK keeps no copy of the names and reads no rule of the zone."""
    counters = {"events": 1, "blocked": 1, "challenged": 0, "monitored": 0, "rateLimited": 0}
    unknown = {"kind": "unknown", "uuid": None, "name": None, "type": None}
    rows = [
        {
            "key": "r0a1b2c3d_blk",
            "label": "r0a1b2c3d_blk",
            "displayLabel": "Block bots",
            "resolvedRule": {
                "kind": "customer",
                "uuid": "0a1b2c3d-1111-4222-8333-444455556666",
                "name": "Block bots",
                "type": "firewall_ua",
            },
            **counters,
        },
        # A protection the platform adds later is named by the server alone.
        {
            "key": "bf_new",
            "label": "bf_new",
            "displayLabel": "Bot protection: new check",
            "resolvedRule": {"kind": "system", "uuid": None, "name": "Bot protection: new check", "type": None},
            **counters,
        },
        {"key": "rffffffff", "label": "rffffffff", "displayLabel": "rffffffff", "resolvedRule": unknown, **counters},
    ]
    client, calls = make_client({"data": {"cdnSecurityTop": rows}})
    result = client.cdn.security_analytics(ZONE, "rule")
    assert [r.label for r in result.data] == ["Block bots", "Bot protection: new check", "rffffffff"]
    assert [r.key for r in result.data] == ["r0a1b2c3d_blk", "bf_new", "rffffffff"]
    assert [c.url.path for c in calls] == ["/graphql"]
    assert sent(calls[0])["query"] == (
        "query CdnSecurityAnalyticsByRule($zoneUuid: ID!, $minutes: Int!, $by: CdnSecurityTopBy!, $limit: Int!) "
        "{ cdnSecurityTop(zoneUuid: $zoneUuid, minutes: $minutes, by: $by, limit: $limit) { key label displayLabel "
        "resolvedRule { kind uuid name type } events blocked challenged monitored rateLimited } }"
    )

    by_reason = {"key": "bot_js_score", "label": "bot_js_score", "displayLabel": "Browser signals scored low"}
    client, calls = make_client({"data": {"cdnSecurityTop": [{**by_reason, **counters}]}})
    assert client.cdn.security_analytics(ZONE, "reason").data[0].label == "Browser signals scored low"
    assert len(calls) == 1
    assert "query CdnSecurityAnalytics(" in sent(calls[0])["query"]
    assert "resolvedRule" not in sent(calls[0])["query"]

    by_asn = {"key": "64496", "label": "Example Networks", "displayLabel": "Example Networks"}
    client, calls = make_client({"data": {"cdnSecurityTop": [{**by_asn, **counters}]}})
    assert client.cdn.security_analytics(ZONE, "asn").data[0].label == "Example Networks"


def test_security_analytics_by_rule_with_a_filter() -> None:
    client, calls = make_client({"data": {"cdnSecurityTop": []}})
    client.cdn.security_analytics(ZONE, "rule", CDNSecurityAnalyticsParams(action="monitored"))
    assert sent(calls[0])["query"] == (
        "query CdnSecurityAnalyticsByRule($zoneUuid: ID!, $minutes: Int!, $by: CdnSecurityTopBy!, $limit: Int!, "
        "$filter: CdnSecurityTopFilter) { cdnSecurityTop(zoneUuid: $zoneUuid, minutes: $minutes, by: $by, "
        "limit: $limit, filter: $filter) { key label displayLabel resolvedRule { kind uuid name type } events blocked "
        "challenged monitored rateLimited } }"
    )
    assert sent(calls[0])["variables"]["filter"] == {"actions": ["monitored"]}
    assert len(calls) == 1


def test_security_timeline_default_bucket_widens_for_long_windows() -> None:
    client, calls = make_client({"data": {"cdnSecurityTimeline": []}})
    client.cdn.security_timeline(ZONE)
    client.cdn.security_timeline(ZONE, CDNSecurityTimelineParams(minutes=43200, action="monitored"))
    assert sent(calls[0])["variables"] == {"zoneUuid": ZONE, "minutes": 60, "bucketSeconds": 300}
    assert sent(calls[1])["variables"]["bucketSeconds"] == 1728
    assert sent(calls[1])["variables"]["filter"] == {"actions": ["monitored"]}


# ── DDoS, Object Storage, Kubernetes ─────────────────────────────────────────


def test_ddos_stats_rejects_an_interval_it_cannot_send_and_a_bad_time() -> None:
    client, calls = make_client({"data": {}})
    with pytest.raises(APIError):
        client.ddos_mitigation.get_traffic_stats(
            DDoSTrafficStatsRequest("2026-12-01T00:00:00Z", "2026-12-01T01:00:00Z", interval="2m")
        )
    with pytest.raises(APIError):
        client.ddos_mitigation.get_traffic_stats(DDoSTrafficStatsRequest("yesterday", "now"))
    assert calls == []


def test_ddos_times_without_zone_are_utc_and_with_offset_are_converted() -> None:
    client, calls = make_client(
        {"data": {"ddosTrafficStats": {"intervalSeconds": 60, "scrubber": [], "edge": [], "buckets": []}}}
    )
    result = client.ddos_mitigation.get_traffic_stats(
        DDoSTrafficStatsRequest("2026-12-01T09:00:00", "2026-12-01T11:00:00+02:00", ["192.0.2.50"])
    )
    flt = sent(calls[0])["variables"]["filter"]
    assert flt == {"startTime": 1796115600, "endTime": 1796115600, "destinationIps": ["192.0.2.50"], "interval": "M1"}
    assert result.start_time == "2026-12-01T09:00:00+00:00" and result.end_time == "2026-12-01T09:00:00+00:00"


@pytest.mark.parametrize(
    ("text", "unix_us"),
    [
        ("2026-12-01T09:00:00.5Z", 1796115600500000),
        ("2026-12-01T09:00:00.123456789Z", 1796115600123456),
        ("2026-12-01T10:00:00.25+0100", 1796115600250000),
        ("2026-12-01T04:00:00-05:00", 1796115600000000),
        ("2026-12-01 09:00:00", 1796115600000000),
        ("2026-12-01T09:00Z", 1796115600000000),
    ],
)
def test_ddos_times_read_the_same_on_every_python(text: str, unix_us: int) -> None:
    # 3.10 alone refused fractions of other than 3 or 6 digits and +HHMM offsets
    assert gql._unix_us(gql.parse_time(text)) == unix_us


def test_ddos_time_that_is_not_iso_is_a_bad_request() -> None:
    with pytest.raises(APIError) as info:
        gql.parse_time("yesterday")
    assert info.value.status_code == 400


def test_ddos_window_ends_at_the_exact_instant() -> None:
    def packet(us: int) -> dict[str, Any]:
        return {
            "tsUs": us, "node": None, "srcIp": "198.51.100.1", "dstIp": "192.0.2.1", "srcCountry": "", "srcPort": 1,
            "dstPort": 2, "protocol": "UDP", "mitigationName": None, "isDrop": False, "packetLen": 10, "ttl": 5,
            "sampleRate": None, "tcpFlags": None, "icmpType": None, "icmpCode": None, "payloadLen": None,
            "payload": None,
        }  # fmt: skip

    # before the start, at the start, inside, at the end, past the end
    rows = [
        packet(us) for us in (1796115600499999, 1796115600500000, 1796115630000000, 1796115660250000, 1796115660250001)
    ]
    client, calls = make_client({"data": {"ddosTrafficCapture": rows}})
    result = client.ddos_mitigation.capture_traffic(
        DDoSTrafficCaptureRequest("2026-12-01T09:00:00.5Z", "2026-12-01T09:01:00.25Z", "192.0.2.1")
    )
    flt = sent(calls[0])["variables"]["filter"]
    assert flt["startTime"] == 1796115600 and flt["endTime"] == 1796115661
    assert result.total_logs == 3 and len(result.logs) == 3

    client, calls = make_client(
        {"data": {"ddosTrafficStats": {"intervalSeconds": 60, "scrubber": [], "edge": [], "buckets": []}}}
    )
    client.ddos_mitigation.get_traffic_stats(
        DDoSTrafficStatsRequest("2026-12-01T09:00:00.5Z", "2026-12-01T09:01:00.25Z")
    )
    flt = sent(calls[0])["variables"]["filter"]
    assert flt["startTime"] == 1796115600 and flt["endTime"] == 1796115661


def test_deliveries_report_an_unavailable_history_as_503() -> None:
    client, _ = make_client({"data": {"objectStorageEventDeliveries": {"available": False, "deliveries": []}}})
    with pytest.raises(APIError) as caught:
        client.object_storage.list_event_deliveries("d1")
    assert caught.value.status_code == 503


def test_deliveries_of_an_empty_page_make_no_bucket_lookup_and_a_missing_bucket_has_no_name() -> None:
    page = {"available": True, "deliveries": []}
    client, calls = make_client({"data": {"objectStorageEventDeliveries": page}})
    result = client.object_storage.list_event_deliveries("d1")
    assert result.deliveries == [] and result.next_before is None and len(calls) == 1
    assert sent(calls[0])["variables"]["limit"] == 50

    row = {
        "tsMs": 1796118072345,
        "eventId": "e",
        "deliveryId": "d",
        "eventType": "t",
        "bucketUuid": "gone",
        "ruleUuid": "r",
        "objectKey": "k",
        "attempt": 1,
        "status": "DEAD",
        "httpStatus": 0,
        "latencyMs": 0,
        "error": "x",
    }
    client, calls = make_client(
        {"data": {"objectStorageEventDeliveries": {"available": True, "deliveries": [row]}}},
        {"data": {"b0": None}, "errors": [{"message": "not found", "extensions": {"code": "NOT_FOUND"}}]},
    )
    result = client.object_storage.list_event_deliveries("d1")
    assert result.deliveries[0].bucket_name is None and result.deliveries[0].status == "dead"


def test_kubernetes_errors_and_ranges() -> None:
    client, _ = make_client({"data": {"kubernetesCluster": None}})
    with pytest.raises(APIError) as caught:
        client.kubernetes.get_metrics("c1")
    assert caught.value.is_not_found()
    with pytest.raises(APIError) as caught:
        client.kubernetes.get_metrics("c1", "2h")
    assert caught.value.is_bad_request()
    client, _ = make_client({"data": {"kubernetesCluster": {"nodes": []}}})
    with pytest.raises(APIError) as caught:
        client.kubernetes.get_node_metrics("c1", "missing")
    assert caught.value.is_not_found()
    ranges = {"1h": "H1", "3h": "H3", "6h": "H6", "12h": "H12", "24h": "H24", "3d": "D3", "7d": "D7", "30d": "D30"}
    client, calls = make_client(
        {"data": {"kubernetesCluster": {"metrics": {"start": 1, "end": 2, "step": 3, "series": []}}}}
    )
    for given, expected in ranges.items():
        client.kubernetes.get_metrics("c1", given)
        assert sent(calls[-1])["variables"]["range"] == expected


def k8s_node(name: str, vps: Any = None) -> dict[str, Any]:
    return {
        "name": name,
        "allocatable": {"cpuM": 1000},
        "metrics": {"start": 1, "end": 2, "step": 3, "series": [{"name": "ready", "unit": "RATIO", "points": [{"ts": 1, "value": 1}]}]},
        "vps": vps,
    }


def vps_refusal(index: int) -> dict[str, Any]:
    return {
        "message": "This VPS is suspended",
        "path": ["kubernetesCluster", "nodes", index, "vps"],
        "extensions": {"code": "FORBIDDEN"},
    }


def test_a_refused_server_of_another_node_does_not_fail_the_node_read() -> None:
    vps = {"metrics": {"series": [{"name": "cpu_usage", "unit": "RATIO", "points": [{"ts": 1, "value": 0.5}]}]}}
    client, _ = make_client(
        {"data": {"kubernetesCluster": {"nodes": [k8s_node("a"), k8s_node("b", vps)]}}, "errors": [vps_refusal(0)]}
    )
    m = client.kubernetes.get_node_metrics("c1", "b")
    assert m.metrics["ready"] == [[1, 1]] and m.metrics["vps_cpu_usage"] == [[1, 0.5]]


def test_the_refusal_of_the_node_asked_for_and_other_errors_are_kept() -> None:
    data = {"kubernetesCluster": {"nodes": [k8s_node("a"), k8s_node("b")]}}
    client, _ = make_client({"data": data, "errors": [vps_refusal(0)]})
    with pytest.raises(APIError) as caught:
        client.kubernetes.get_node_metrics("c1", "a")
    assert caught.value.status_code == 403
    down = {"message": "down", "path": ["kubernetesCluster", "nodes", 0, "metrics"], "extensions": {"code": "METRICS_UNAVAILABLE"}}
    client, _ = make_client({"data": data, "errors": [vps_refusal(0), down]})
    with pytest.raises(APIError) as caught:
        client.kubernetes.get_node_metrics("c1", "b")
    assert caught.value.status_code == 503


def test_node_metrics_of_30d_on_a_cluster_of_9_nodes_is_a_400_query_too_complex() -> None:
    # The budget is 24000 points and a node costs 2700 for 3h or more: the ninth node goes over and the
    # null bubbles up to the cluster.
    client, calls = make_client(
        {
            "data": {"kubernetesCluster": None},
            "errors": [
                {
                    "message": "Query exceeds the metrics budget of 200 series-equivalents per request; "
                    "ask for fewer resources, fewer metrics or a shorter range.",
                    "path": ["kubernetesCluster", "nodes", 8, "vps", "metrics"],
                    "extensions": {"code": "QUERY_TOO_COMPLEX"},
                }
            ],
        }
    )
    with pytest.raises(APIError) as caught:
        client.kubernetes.get_node_metrics("c1", "worker-1", "30d")
    assert caught.value.status_code == 400 and "shorter range" in caught.value.detail
    assert len(calls) == 1 and sent(calls[0])["variables"] == {"uuid": "c1", "range": "D30"}


def test_usage_when_the_metrics_did_not_answer_keeps_the_nulls() -> None:
    usage = {
        "period": "2026-12",
        "since": 1796083200,
        "until": 1798761600,
        "metricsAvailable": False,
        "totalCost": 0.0,
        "projectedCost": 0.0,
        "tiers": [],
        "buckets": [
            {
                "uuid": "b",
                "name": "n",
                "status": "active",
                "projectId": None,
                "tierUuid": "t",
                "storageGibHours": None,
                "storageGibMonth": None,
                "egressBytes": None,
                "cdnBytes": None,
                "classARequests": None,
                "classBRequests": None,
                "classBCdnRequests": None,
                "replicationEgressBytes": None,
                "cost": 0.0,
                "tags": [],
            }
        ],
        "availableMonths": [],
    }
    client, calls = make_client({"data": {"objectStorageUsage": usage}})
    result = client.object_storage.get_usage()
    assert result.metrics_available is False and result.buckets[0].storage_gib_hours is None
    assert sent(calls[0])["variables"] == {"period": None, "projectId": None, "tier": None, "tag": None}


ORIGIN_ROW = {
    "originRequests": 5,
    "answered": 0,
    "failed": 5,
    "status2xx": 0,
    "status3xx": 0,
    "status4xx": 0,
    "status5xx": 0,
    "bytesRead": 0,
    "p50Ms": 0.0,
    "p95Ms": 0.0,
    "p99Ms": 0.0,
    "totalP95Ms": 0.0,
    "edgeIncluded": False,
    "edgeRequests": 0,
    "edgeBytes": 0,
}


def test_origin_latencies_are_null_when_no_attempt_was_answered() -> None:
    ctx: dict[str, Any] = {"zone_uuid": ZONE, "interval_seconds": 60}
    out = gql._origin(ORIGIN_ROW, {})
    for key in ("response_time_p50_ms", "response_time_p95_ms", "response_time_p99_ms", "total_time_p95_ms"):
        assert out[key] is None
    answered = {**ORIGIN_ROW, "answered": 2, "p50Ms": 1.234, "totalP95Ms": 9.876}
    out = gql._origin(answered, {})
    assert out["response_time_p50_ms"] == 1.23 and out["total_time_p95_ms"] == 9.88

    server = {"server": "s", "originRequests": 5, "answered": 0, "failed": 5, "status4xx": 0, "status5xx": 0,
              "bytesRead": 0, "p50Ms": 0.0, "p95Ms": 0.0, "totalP95Ms": 0.0, "lastSeenMs": 0}  # fmt: skip
    row = gql._origin_servers([server], {})["data"][0]
    assert row["response_time_p50_ms"] is None and row["total_time_p95_ms"] is None
    row = gql._origin_servers([{**server, "answered": 1, "p50Ms": 2.0}], {})["data"][0]
    assert row["response_time_p50_ms"] == 2.0

    series = [
        {"ts": 1796115600, "originRequests": 1, "answered": 0, "failed": 1, "status5xx": 0,
         "p50Ms": 0.0, "p95Ms": 0.0, "p99Ms": 0.0},
        {"ts": 1796115660, "originRequests": 1, "answered": 1, "failed": 0, "status5xx": 0,
         "p50Ms": 3.456, "p95Ms": 4.0, "p99Ms": 5.0},
    ]  # fmt: skip
    data = gql._origin_series(series, ctx)["data"]
    assert data[0]["response_time_p50_ms"] is None and data[0]["response_time_p99_ms"] is None
    assert data[1]["response_time_p50_ms"] == 3.46


def test_ddos_totals_are_null_without_the_edge_counters() -> None:
    bucket = {"ts": 1796115600, "passCount": 10, "passBytes": 100, "totalCount": 0, "totalBytes": 0,
              "droppedCount": 0, "droppedBytes": 0}  # fmt: skip
    data = {"ddosTrafficStats": {"intervalSeconds": 60, "scrubber": [], "edge": None, "buckets": [bucket]}}
    out = gql.shape_stats(data, {})
    assert out["edge_available"] is False and out["total_packets"] is None
    b = out["buckets"][0]
    for key in ("total_count", "total_bytes", "total_pps", "total_bps"):
        assert b[key] is None
    assert b["pass_count"] == 10
    data["ddosTrafficStats"]["edge"] = []
    out = gql.shape_stats(data, {})
    assert out["total_packets"] == 0 and out["buckets"][0]["total_pps"] == 0.0


def test_deliveries_look_bucket_names_up_in_documents_of_at_most_15_aliases() -> None:
    document, _ = gql.bucket_names_document([f"u{i}" for i in range(gql.MAX_BUCKET_NAME_LOOKUPS)])
    assert document.count("objectStorageBucket(") <= 15

    def row(i: int) -> dict[str, Any]:
        return {"tsMs": 1796118072345 - i, "eventId": f"e{i}", "deliveryId": f"d{i}", "eventType": "t",
                "bucketUuid": f"bk{i}", "ruleUuid": "r", "objectKey": "k", "attempt": 1, "status": "SUCCESS",
                "httpStatus": 200, "latencyMs": 1, "error": ""}  # fmt: skip

    page = {"available": True, "deliveries": [row(i) for i in range(40)]}
    names = {f"b{i}": {"name": f"n{i}"} for i in range(15)}
    client, calls = make_client({"data": {"objectStorageEventDeliveries": page}}, {"data": names})
    result = client.object_storage.list_event_deliveries("d1", limit=40)
    lookups = calls[1:]
    assert [sent(c)["query"].count("objectStorageBucket(") for c in lookups] == [15, 15, 10]
    assert all(sent(c)["query"].count("objectStorageBucket(") <= 15 for c in lookups)
    assert result.deliveries[0].bucket_name == "n0" and result.deliveries[14].bucket_name == "n14"
    assert result.deliveries[15].bucket_name == "n0"
