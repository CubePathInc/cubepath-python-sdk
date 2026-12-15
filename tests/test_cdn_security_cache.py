from __future__ import annotations

import json

import httpx

from cubepath import CubePathClient
from cubepath.models import (
    BYPASS_SKIPS,
    CDNBotProtectionUpdate,
    CDNSecurityAnalyticsParams,
    CDNSecurityTimelineParams,
    CDNSecurityUpdate,
    UpdateCDNZoneRequest,
)


def make_client(response: object) -> tuple[CubePathClient, list[httpx.Request]]:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json=response)

    client = CubePathClient(
        "test-token",
        base_url="https://api.test",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        rate_limit_interval=0,
    )
    return client, calls


def test_zone_detail_decodes_cache_limits_bot_protection_and_security() -> None:
    client, _ = make_client(
        {
            "uuid": "z1",
            "cache_limits": {
                "max_object_bytes": 104857600,
                "min_rule_ttl_seconds": None,
                "cache_rules": {"max": 10},
                "cache_key": {"level": "lists", "max_query_params": 50, "max_vary_headers": 3},
                "stale": {"max_grace_seconds": 60, "max_stale_if_error_seconds": None},
                "purge": {"per_hour": 100, "heavy_per_hour": 5},
                "quota_bytes": None,
                "analytics_days": 7,
            },
            "bot_protection": {"mode": "log", "ai_crawlers": "block", "available": True, "log_available": False},
            "security": {
                "level": "medium",
                "level_effective": "under_attack",
                "available": True,
                "lists": {"low": ["cp-firehol1"], "medium": ["cp-tor", "cp-offenders"]},
            },
        }
    )
    z = client.cdn.get_zone("z1")
    assert z.cache_limits is not None
    assert z.cache_limits.max_object_bytes == 104857600
    assert z.cache_limits.min_rule_ttl_seconds is None
    assert z.cache_limits.cache_rules.max == 10 and z.cache_limits.cache_rules.used is None
    assert z.cache_limits.cache_key.level == "lists"
    assert z.cache_limits.stale.max_grace_seconds == 60
    assert z.cache_limits.purge.per_hour == 100 and z.cache_limits.purge.used_last_hour is None
    assert z.cache_limits.analytics_days == 7
    assert z.bot_protection is not None and z.bot_protection.mode == "log" and not z.bot_protection.log_available
    assert z.security is not None and z.security.level_effective == "under_attack"
    assert z.security.lists["medium"] == ["cp-tor", "cp-offenders"]


def test_zone_without_the_new_fields_keeps_them_none() -> None:
    client, _ = make_client({"uuid": "z1"})
    z = client.cdn.get_zone("z1")
    assert z.cache_limits is None and z.bot_protection is None and z.security is None


def test_get_cache_limits_reads_usage() -> None:
    client, calls = make_client(
        {
            "cache_rules": {"max": 5, "used": 2},
            "purge": {"per_hour": 10, "heavy_per_hour": None, "used_last_hour": 3, "heavy_used_last_hour": 1},
            "quota_bytes_used": None,
        }
    )
    limits = client.cdn.get_cache_limits("z1")
    assert calls[0].method == "GET" and calls[0].url.path == "/cdn/zones/z1/cache-limits"
    assert limits.cache_rules.used == 2 and limits.purge.heavy_used_last_hour == 1
    assert limits.max_object_bytes is None and limits.quota_bytes_used is None


def test_update_zone_sends_bot_protection_and_security_only_when_set() -> None:
    client, calls = make_client({"uuid": "z1"})
    client.cdn.update_zone(
        "z1",
        UpdateCDNZoneRequest(
            bot_protection=CDNBotProtectionUpdate(mode="challenge"), security=CDNSecurityUpdate(level="high")
        ),
    )
    assert json.loads(calls[0].content) == {"bot_protection": {"mode": "challenge"}, "security": {"level": "high"}}
    client.cdn.update_zone("z1", UpdateCDNZoneRequest(name="n"))
    assert json.loads(calls[1].content) == {"name": "n"}


def test_security_analytics_and_timeline() -> None:
    client, calls = make_client(
        {
            "data": {
                "cdnSecurityTop": [
                    {
                        "key": "k",
                        "label": "l",
                        "displayLabel": "l",
                        "events": 10,
                        "blocked": 4,
                        "challenged": 3,
                        "monitored": 2,
                        "rateLimited": 1,
                    }
                ]
            }
        }
    )
    r = client.cdn.security_analytics("z1", "ja4", CDNSecurityAnalyticsParams(minutes=60, action="monitored", limit=10))
    sent = json.loads(calls[0].content)
    assert calls[0].url.path == "/graphql"
    assert sent["variables"] == {
        "zoneUuid": "z1",
        "minutes": 60,
        "by": "JA4",
        "limit": 10,
        "filter": {"actions": ["monitored"]},
    }
    assert "cdnSecurityTop(" in sent["query"]
    assert r.zone_uuid == "z1" and r.by == "ja4" and r.period_minutes == 60
    assert r.data[0].monitored == 2 and r.data[0].rate_limited == 1

    client, calls = make_client(
        {
            "data": {
                "cdnSecurityTimeline": [
                    {"ts": 1796292000, "blocked": 1, "challenged": 2, "monitored": 3, "rateLimited": 4}
                ]
            }
        }
    )
    pts = client.cdn.security_timeline("z1", CDNSecurityTimelineParams(minutes=60, bucket=300))
    assert calls[0].url.path == "/graphql"
    assert json.loads(calls[0].content)["variables"] == {"zoneUuid": "z1", "minutes": 60, "bucketSeconds": 300}
    assert pts[0].challenged == 2 and pts[0].ts == "2026-12-03T10:00:00Z"


def test_top_ja4() -> None:
    client, calls = make_client(
        {"data": {"cdnTopJa4": [{"ja4": "t13d1516h2_8daaf6152771_02713d6af862", "requests": 7, "userAgent": "curl"}]}}
    )
    from cubepath.models import CDNMetricsParams

    r = client.cdn.get_metrics_top_ja4("z1", CDNMetricsParams(minutes=30, limit=5))
    assert calls[0].url.path == "/graphql"
    assert json.loads(calls[0].content)["variables"] == {"zoneUuid": "z1", "minutes": 30, "limit": 5}
    assert r.data[0].requests == 7 and r.data[0].user_agent_sample == "curl"


def test_bypass_skips_include_the_new_values() -> None:
    assert "bot_protection" in BYPASS_SKIPS and "reputation" in BYPASS_SKIPS
