"""CDN metrics against answers captured from the live API on 2026-12-15: the GraphQL answer the SDK got and the REST
answer of the same route asked half a second later. The restshape fixtures only hold whole numbers and one decimal;
these hold the three decimals ClickHouse gives for the latency percentiles, and the summary without the comparison.

The zone is the made-up one of the fixtures; every number is as served. ``domain`` (and ``from``/``to`` but for the
summary) is not in the SDK answer: GraphQL does not carry it.
"""

from __future__ import annotations

import json
from typing import Any

import httpx

from cubepath import CubePathClient
from cubepath.models import CDNMetricsParams

ZONE = "3f0c9b1e-5a6d-4c7e-9f21-0a1b2c3d4e5f"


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


def same_json(a: Any, b: Any) -> bool:
    """Equal as JSON: 167 and 167.0 are not the same answer."""
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


# ── Summary ──────────────────────────────────────────────────────────────────


def test_summary_without_the_comparison_has_previous_and_delta_null() -> None:
    """Live: GET /cdn/zones/{zone}/metrics/summary with no parameter (60 minutes, no traffic)."""
    client, calls = client_for(
        {
            "data": {
                "cdnSummary": {
                    "cacheByteHitRate": 0,
                    "cacheHitBytes": 0,
                    "cacheHitRate": 0,
                    "cacheHits": 0,
                    "cacheMissBytes": 0,
                    "cacheMisses": 0,
                    "error4xxRate": 0,
                    "error5xxRate": 0,
                    "errorRate": 0,
                    "from": 1797322844,
                    "to": 1797326414,
                    "totalBandwidth": 0,
                    "totalRequests": 0,
                }
            }
        }
    )
    rest = {
        "cache_byte_hit_rate": 0.0,
        "cache_hit_bytes": 0,
        "cache_hit_rate": 0.0,
        "cache_hits": 0,
        "cache_miss_bytes": 0,
        "cache_misses": 0,
        "delta": None,
        "error_4xx_rate": 0.0,
        "error_5xx_rate": 0.0,
        "error_rate": 0.0,
        "from": "2026-12-15T08:20:44Z",
        "period_minutes": 60,
        "previous": None,
        "to": "2026-12-15T09:20:14Z",
        "total_bandwidth": 0,
        "total_requests": 0,
        "zone_uuid": ZONE,
    }
    result = client.cdn.get_metrics_summary(ZONE)
    assert result == rest
    assert result["previous"] is None and result["delta"] is None
    sent = json.loads(calls[0].content)
    assert sent["variables"] == {"zoneUuid": ZONE, "minutes": 60}
    assert "compare" not in sent["query"]


def test_summary_of_a_day_with_traffic() -> None:
    """Live: minutes=1440. The REST read came 0.5 s after the GraphQL one, so its window is 1 s later."""
    client, _ = client_for(
        {
            "data": {
                "cdnSummary": {
                    "cacheByteHitRate": 12.45,
                    "cacheHitBytes": 7700,
                    "cacheHitRate": 18.42,
                    "cacheHits": 14,
                    "cacheMissBytes": 54152,
                    "cacheMisses": 62,
                    "error4xxRate": 0,
                    "error5xxRate": 42.11,
                    "errorRate": 42.11,
                    "from": 1797240020,
                    "to": 1797326390,
                    "totalBandwidth": 655793,
                    "totalRequests": 127,
                }
            }
        }
    )
    rest = {
        "cache_byte_hit_rate": 12.45,
        "cache_hit_bytes": 7700,
        "cache_hit_rate": 18.42,
        "cache_hits": 14,
        "cache_miss_bytes": 54152,
        "cache_misses": 62,
        "delta": None,
        "error_4xx_rate": 0.0,
        "error_5xx_rate": 42.11,
        "error_rate": 42.11,
        "from": "2026-12-14T09:20:21Z",
        "period_minutes": 1440,
        "previous": None,
        "to": "2026-12-15T09:19:51Z",
        "total_bandwidth": 655793,
        "total_requests": 127,
        "zone_uuid": ZONE,
    }
    result = client.cdn.get_metrics(ZONE, "summary", CDNMetricsParams(minutes=1440))
    assert (result["from"], result["to"]) == ("2026-12-14T09:20:20Z", "2026-12-15T09:19:50Z")
    window = ("from", "to")
    assert {k: v for k, v in result.items() if k not in window} == {k: v for k, v in rest.items() if k not in window}


# ── Latency ──────────────────────────────────────────────────────────────────


def test_latency_percentiles_have_two_decimals_as_rest_rounded_them() -> None:
    """Live: GET /cdn/zones/{zone}/metrics/latency?minutes=1440. GraphQL gives the percentiles with three decimals
    (and 167 for 167.0); REST rounded them to two (round(float(p), 2))."""
    client, _ = client_for(
        {
            "data": {
                "cdnLatency": {
                    "hit": {"p50": 0.483, "p95": 0.628, "p99": 0.628, "samples": 14},
                    "miss": {"p50": 46.585, "p95": 129.804, "p99": 167, "samples": 62},
                    "total": {"p50": 26.512, "p95": 129.804, "p99": 167, "samples": 76},
                }
            }
        }
    )
    rest = {
        "period_minutes": 1440,
        "ttfb": {
            "hit": {"p50_ms": 0.48, "p95_ms": 0.63, "p99_ms": 0.63, "samples": 14},
            "miss": {"p50_ms": 46.59, "p95_ms": 129.8, "p99_ms": 167.0, "samples": 62},
            "total": {"p50_ms": 26.51, "p95_ms": 129.8, "p99_ms": 167.0, "samples": 76},
        },
        "zone_uuid": ZONE,
    }
    result = client.cdn.get_metrics(ZONE, "latency", CDNMetricsParams(minutes=1440))
    assert same_json(result, rest)


def test_latency_timeseries_percentiles_have_two_decimals_as_rest_rounded_them() -> None:
    """Live: GET /cdn/zones/{zone}/metrics/latency-timeseries?minutes=1440&interval_seconds=300."""
    client, _ = client_for(
        {
            "data": {
                "cdnLatencySeries": [
                    {"p50": 8.987, "p95": 128.615, "p99": 132.04, "samples": 53, "ts": 1797244500},
                    {"p50": 44.574, "p95": 140.783, "p99": 167, "samples": 23, "ts": 1797244800},
                ]
            }
        }
    )
    rest = {
        "data": [
            {"p50_ms": 8.99, "p95_ms": 128.62, "p99_ms": 132.04, "samples": 53, "timestamp": "2026-12-14 10:35:00"},
            {"p50_ms": 44.57, "p95_ms": 140.78, "p99_ms": 167.0, "samples": 23, "timestamp": "2026-12-14 10:40:00"},
        ],
        "interval_seconds": 300,
        "period_minutes": 1440,
        "zone_uuid": ZONE,
    }
    result = client.cdn.get_metrics(ZONE, "latency-timeseries", CDNMetricsParams(minutes=1440, interval_seconds=300))
    assert same_json(result, rest)


def test_latency_without_samples_is_null_not_zero() -> None:
    client, _ = client_for(
        {
            "data": {
                "cdnLatency": {part: {"p50": 0, "p95": 0, "p99": 0, "samples": 0} for part in ("total", "hit", "miss")}
            }
        }
    )
    result = client.cdn.get_metrics(ZONE, "latency", CDNMetricsParams(minutes=60))
    for part in ("total", "hit", "miss"):
        assert result["ttfb"][part] == {"samples": 0, "p50_ms": None, "p95_ms": None, "p99_ms": None}
