"""GraphQL documents of the routes the SDK moved off REST, and the adapters that give back the REST shape.

Every method that used to call a REST route of the CDN analytics, the DDoS traffic capture, the Object Storage
usage and event deliveries or the Kubernetes metrics now sends one of the documents below to ``POST /graphql`` and
turns the answer into the dict the REST route returned (same keys, same units, same formats), so the callers and the
models of the SDK see no change. The documents are the ones of the fixtures of cubepath-graphql
(``testdata/restshape``); ``tests/test_graphql_contract.py`` checks both the documents and the shaped answers against
the copies in ``tests/fixtures/restshape``.

What REST computed from MySQL or from the server clock and GraphQL does not carry is not invented here:
``domain`` and the ``from``/``to`` window of an answer (only ``cdnSummary`` has them) are left out, and the joined
origin fields of ``origin-servers`` are ``None``. Each of those is listed in the README.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from cubepath.exceptions import APIError

UTC = timezone.utc

# ── Small helpers ────────────────────────────────────────────────────────────


def _utc(ts: int | float) -> datetime:
    return datetime.fromtimestamp(ts, tz=UTC)


def _sql_time(ts: int) -> str:
    """``2026-12-01 09:20:00``, the ``timestamp`` of the series of REST."""
    return _utc(ts).strftime("%Y-%m-%d %H:%M:%S")


def _z_time(ts: int) -> str:
    """``2026-12-01T09:20:00Z``."""
    return _utc(ts).strftime("%Y-%m-%dT%H:%M:%SZ")


def _naive_time(ts: int) -> str:
    """``2026-12-01T09:20:00``, the ``since`` and ``until`` of the usage."""
    return _utc(ts).strftime("%Y-%m-%dT%H:%M:%S")


def _bad_request(detail: str) -> APIError:
    return APIError(400, "Bad Request", detail)


_SNAKE_RE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])|(?<=[a-z])(?=[0-9])")


def _snake(name: str) -> str:
    """``classARequests`` -> ``class_a_requests``, ``status2xx`` -> ``status_2xx``."""
    return _SNAKE_RE.sub("_", name).lower()


def _snake_keys(value: Any) -> Any:
    if isinstance(value, dict):
        return {_snake(k): _snake_keys(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_snake_keys(v) for v in value]
    return value


def _rows(data: dict[str, Any], field: str) -> Any:
    value = data.get(field)
    if value is None:
        raise APIError(404, "Not Found", f"{field} returned no data")
    return value


# ── CDN analytics ────────────────────────────────────────────────────────────

DEFAULT_MINUTES = 60
DEFAULT_INTERVAL_SECONDS = 60
DEFAULT_LIMIT = 20
DEFAULT_ORIGIN_SERVERS_LIMIT = 50

_STATUS_RANGES = {"2xx": (200, 300), "3xx": (300, 400), "4xx": (400, 500), "5xx": (500, 600)}
_CACHE_STATUSES = ("HIT", "MISS")
_DEVICE_TYPES = ("MOBILE", "DESKTOP", "BOT")
_STATUS_FILTERS = ("status", "status_range")


def _csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def build_filter(params: Any, omit: tuple[str, ...] = ()) -> dict[str, Any] | None:
    """The ``CdnFilter`` of the filters of a ``CDNMetricsParams``; ``omit`` are the ones the route does not take."""
    if params is None:
        return None
    out: dict[str, Any] = {}

    def wanted(name: str) -> str:
        return "" if name in omit else str(getattr(params, name, "") or "")

    country = wanted("country")
    if country:
        countries = [c.upper() for c in _csv(country)]
        if countries:
            out["countries"] = countries
    asn = wanted("asn")
    if asn:
        try:
            asns = [int(a) for a in _csv(asn)]
        except ValueError as exc:
            raise _bad_request("asn filter must be a CSV of integers") from exc
        if asns:
            out["asns"] = asns
    status, status_range = wanted("status"), wanted("status_range")
    if status:
        try:
            statuses = [int(s) for s in _csv(status)]
        except ValueError as exc:
            raise _bad_request("status filter must be a CSV of integers") from exc
        if statuses:
            out["statuses"] = statuses
    elif status_range:
        bounds = _STATUS_RANGES.get(status_range.lower())
        if bounds is None:
            raise _bad_request("status_range must be one of 2xx, 3xx, 4xx, 5xx")
        out["statusRange"] = {"min": bounds[0], "max": bounds[1]}
    cache_status = wanted("cache_status")
    if cache_status:
        if cache_status.upper() not in _CACHE_STATUSES:
            raise _bad_request("cache_status must be one of HIT, MISS")
        out["cacheStatus"] = cache_status.upper()
    device_type = wanted("device_type")
    if device_type:
        if device_type.upper() not in _DEVICE_TYPES:
            raise _bad_request("device_type must be one of bot, desktop, mobile")
        out["deviceType"] = device_type.upper()
    path_prefix = wanted("path_prefix")
    if path_prefix:
        out["pathPrefix"] = path_prefix
    return out or None


def _context(zone_uuid: str, minutes: int, **extra: Any) -> dict[str, Any]:
    return {"zone_uuid": zone_uuid, "period_minutes": minutes, **extra}


def _data(ctx: dict[str, Any], rows: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
    return {**ctx, **extra, "data": rows}


def _series_rows(rows: list[dict[str, Any]], renames: dict[str, str]) -> list[dict[str, Any]]:
    return [{"timestamp": _sql_time(r["ts"]), **{renames[k]: r[k] for k in renames}} for r in rows]


def _plain(renames: dict[str, str]) -> Callable[[list[dict[str, Any]]], list[dict[str, Any]]]:
    return lambda rows: [{new: r[old] for old, new in renames.items()} for r in rows]


def _top_rows(rows: list[dict[str, Any]], renames: dict[str, str]) -> list[dict[str, Any]]:
    return _plain(renames)(rows)


@dataclass(frozen=True)
class Metric:
    """One ``/cdn/zones/{zone}/metrics/{type}`` route: its document and how its answer is shaped."""

    name: str  # operation name, as in the fixtures
    field: str
    selection: str
    shape: Callable[[list[dict[str, Any]] | dict[str, Any], dict[str, Any]], dict[str, Any]]
    interval: bool = False
    limit: int | None = None  # default limit, None when the route takes none
    filtered: bool = True
    omit: tuple[str, ...] = ()


def _summary(row: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "zone_uuid": ctx["zone_uuid"],
        "period_minutes": ctx["period_minutes"],
        "from": _z_time(row["from"]),
        "to": _z_time(row["to"]),
    }
    for key, value in row.items():
        if key in ("from", "to", "previous", "delta"):
            continue
        out[_snake(key)] = value
    # REST always has both keys: null without the comparison, or when the period before is out of the retention.
    out["previous"] = None
    out["delta"] = None
    if row.get("previous") is not None:
        previous = row["previous"]
        out["previous"] = {
            "from": _z_time(previous["from"]),
            "to": _z_time(previous["to"]),
            **{_snake(k): v for k, v in previous.items() if k not in ("from", "to")},
        }
    if row.get("delta") is not None:
        out["delta"] = _snake_keys(row["delta"])
    return out


def _bandwidth_time(rows: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    return _data(
        ctx,
        _series_rows(rows, {"value": "value"}),
        interval_seconds=ctx["interval_seconds"],
        group_by="time",
    )


def _bandwidth_region(rows: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    data = [{"region": r["region"] or "Unknown", "bandwidth": r["bandwidth"], "requests": r["requests"]} for r in rows]
    return _data(ctx, data, group_by="region")


def _cache(rows: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    buckets: dict[int, dict[str, int]] = {}
    for r in rows:
        status = r["cacheStatus"]
        if status not in _CACHE_STATUSES:
            continue  # REST ignores "-" and any other value
        bucket = buckets.setdefault(r["ts"], {"hits": 0, "misses": 0, "hit_bytes": 0, "miss_bytes": 0})
        if status == "HIT":
            bucket["hits"] += r["requests"]
            bucket["hit_bytes"] += r["bytes"] or 0
        else:
            bucket["misses"] += r["requests"]
            bucket["miss_bytes"] += r["bytes"] or 0
    hits = sum(b["hits"] for b in buckets.values())
    misses = sum(b["misses"] for b in buckets.values())
    hit_bytes = sum(b["hit_bytes"] for b in buckets.values())
    miss_bytes = sum(b["miss_bytes"] for b in buckets.values())
    total = hits + misses
    total_bytes = hit_bytes + miss_bytes
    return {
        "hits": hits,
        "misses": misses,
        "hit_rate": round(hits / total * 100, 2) if total > 0 else 0,
        "hit_bytes": hit_bytes,
        "miss_bytes": miss_bytes,
        "byte_hit_rate": round(hit_bytes / total_bytes * 100, 2) if total_bytes > 0 else 0,
        "data": [{"timestamp": _sql_time(ts), **values} for ts, values in sorted(buckets.items())],
    }


def _status_codes(row: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    return {
        **ctx,
        "status_2xx": row["status2xx"],
        "status_3xx": row["status3xx"],
        "status_4xx": row["status4xx"],
        "status_5xx": row["status5xx"],
        "blocked": row["blocked"],
    }


def _status_series(rows: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    renames = {
        "status2xx": "status_2xx",
        "status3xx": "status_3xx",
        "status4xx": "status_4xx",
        "status5xx": "status_5xx",
        "blocked": "blocked",
    }
    return _data(ctx, _series_rows(rows, renames), interval_seconds=ctx["interval_seconds"])


def _percentiles(row: dict[str, Any]) -> dict[str, Any]:
    """In ms with two decimals, as REST rounded them; REST gives null where there are no samples, GraphQL gives 0."""
    empty = not row["samples"]
    return {
        "samples": row["samples"],
        **{f"{p}_ms": None if empty else round(float(row[p]), 2) for p in ("p50", "p95", "p99")},
    }


def _latency(row: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    return {**ctx, "ttfb": {kind: _percentiles(row[kind]) for kind in ("total", "hit", "miss")}}


def _latency_series(rows: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    data = [{"timestamp": _sql_time(r["ts"]), **_percentiles(r)} for r in rows]
    return _data(ctx, data, interval_seconds=ctx["interval_seconds"])


def _offload(origin: int, edge: int) -> float | None:
    return round(min(max(100 - origin * 100 / edge, 0), 100), 1) if edge else None


def _ms(row: Any, key: str) -> float | None:
    """A time in ms; None when no attempt got an answer (0 ms would be a lie), as REST did."""
    return round(float(row[key]), 2) if row["answered"] else None


def _origin(row: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    requests = row["originRequests"]
    errors = row["failed"] + row["status5xx"]
    edge = row["edgeIncluded"]
    return {
        **ctx,
        "origin_requests": requests,
        "answered": row["answered"],
        "failed": row["failed"],
        "status_2xx": row["status2xx"],
        "status_3xx": row["status3xx"],
        "status_4xx": row["status4xx"],
        "status_5xx": row["status5xx"],
        "error_rate": round(errors * 100 / requests, 2) if requests else 0.0,
        "bytes_from_origin": row["bytesRead"],
        "response_time_p50_ms": _ms(row, "p50Ms"),
        "response_time_p95_ms": _ms(row, "p95Ms"),
        "response_time_p99_ms": _ms(row, "p99Ms"),
        "total_time_p95_ms": _ms(row, "totalP95Ms"),
        "edge_requests": row["edgeRequests"] if edge else None,
        "edge_bytes_sent": row["edgeBytes"] if edge else None,
        "offload_requests_pct": _offload(requests, row["edgeRequests"]) if edge else None,
        "offload_bytes_pct": _offload(row["bytesRead"], row["edgeBytes"]) if edge else None,
    }


def _origin_servers(rows: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    total = sum(r["originRequests"] for r in rows)
    data = []
    for r in rows:
        requests, failed, errors_5xx = r["originRequests"], r["failed"], r["status5xx"]
        last_seen = r.get("lastSeenMs") or 0
        data.append(
            {
                "server": r["server"],
                # What REST joins from the origins of the zone: GraphQL has no such fields.
                "origin_uuid": None,
                "origin_name": None,
                "enabled": None,
                "is_backup": None,
                "priority": None,
                "weight": None,
                "health_status": None,
                "health_detail": None,
                "health_changed_at": None,
                "origin_requests": requests,
                "share_pct": round(requests * 100 / total, 1) if total else 0.0,
                "failed": failed,
                "status_4xx": r["status4xx"],
                "status_5xx": errors_5xx,
                "error_rate": round((failed + errors_5xx) * 100 / requests, 2) if requests else 0.0,
                "bytes_from_origin": r["bytesRead"],
                "response_time_p50_ms": _ms(r, "p50Ms"),
                "response_time_p95_ms": _ms(r, "p95Ms"),
                "total_time_p95_ms": _ms(r, "totalP95Ms"),
                "last_seen": _z_time(last_seen // 1000) if last_seen else None,
            }
        )
    return _data(ctx, data)


def _origin_series(rows: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    data = [
        {
            "timestamp": _sql_time(r["ts"]),
            "origin_requests": r["originRequests"],
            "failed": r["failed"],
            "status_5xx": r["status5xx"],
            "response_time_p50_ms": _ms(r, "p50Ms"),
            "response_time_p95_ms": _ms(r, "p95Ms"),
            "response_time_p99_ms": _ms(r, "p99Ms"),
        }
        for r in rows
    ]
    return {"zone_uuid": ctx["zone_uuid"], "interval_seconds": ctx["interval_seconds"], "data": data}


def _top(renames: dict[str, str]) -> Callable[[Any, dict[str, Any]], dict[str, Any]]:
    return lambda rows, ctx: _data(ctx, _top_rows(rows, renames))


def _top_asn(rows: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    data = [
        {
            "asn": r["asn"],
            "asn_name": r["organization"] or f"AS{r['asn']}",
            "requests": r["requests"],
            "bandwidth": r["bandwidth"],
        }
        for r in rows
    ]
    return _data(ctx, data)


def _top_countries(rows: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    # The REST route names the country with its code too.
    data = [
        {
            "country_code": r["country"],
            "country_name": r["country"],
            "requests": r["requests"],
            "bandwidth": r["bandwidth"],
        }
        for r in rows
    ]
    return _data(ctx, data)


def _file_extensions(rows: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    return {"data": _top_rows(rows, {"extension": "extension", "requests": "requests", "bandwidth": "bandwidth"})}


def _requests(rows: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    return _data(ctx, _series_rows(rows, {"value": "value"}), interval_seconds=ctx["interval_seconds"])


_URL_ROWS = {"url": "url", "requests": "requests", "bandwidth": "bandwidth"}
_CACHE_URL_ROWS = {
    "url": "url",
    "requests": "requests",
    "bandwidth": "bandwidth",
    "totalRequests": "total_requests",
    "hitRate": "hit_rate",
}

METRICS: dict[str, Metric] = {
    "summary": Metric(
        "CdnMetricsSummary",
        "cdnSummary",
        "totalRequests totalBandwidth cacheHitRate errorRate cacheHits cacheMisses cacheHitBytes cacheMissBytes "
        "cacheByteHitRate error4xxRate error5xxRate from to",
        _summary,
    ),
    "requests": Metric("CdnMetricsRequests", "cdnRequests", "ts value", _requests, interval=True),
    "bandwidth": Metric("CdnMetricsBandwidthTime", "cdnBandwidth", "ts value", _bandwidth_time, interval=True),
    "cache": Metric(
        "CdnMetricsCache",
        "cdnCache",
        "ts cacheStatus requests bytes",
        _cache,
        interval=True,
        omit=("cache_status",),
    ),
    "status-codes": Metric(
        "CdnMetricsStatusCodes",
        "cdnStatusCodes",
        "status2xx status3xx status4xx status5xx blocked",
        _status_codes,
        omit=_STATUS_FILTERS,
    ),
    "status-series": Metric(
        "CdnMetricsStatusSeries",
        "cdnStatusSeries",
        "ts status2xx status3xx status4xx status5xx blocked",
        _status_series,
        interval=True,
        omit=_STATUS_FILTERS,
    ),
    "top-urls": Metric(
        "CdnMetricsTopUrls", "cdnTopUrls", "url requests bandwidth", _top(_URL_ROWS), limit=DEFAULT_LIMIT
    ),
    "top-countries": Metric(
        "CdnMetricsTopCountries",
        "cdnTopCountries",
        "country requests bandwidth",
        _top_countries,
        limit=DEFAULT_LIMIT,
        omit=("country",),
    ),
    "top-asn": Metric(
        "CdnMetricsTopAsn",
        "cdnTopAsns",
        "asn organization requests bandwidth",
        _top_asn,
        limit=DEFAULT_LIMIT,
        omit=("asn",),
    ),
    "top-user-agents": Metric(
        "CdnMetricsTopUserAgents",
        "cdnTopUserAgents",
        "userAgent requests",
        _top({"userAgent": "user_agent", "requests": "requests"}),
        limit=DEFAULT_LIMIT,
    ),
    "top-ja4": Metric(
        "CdnMetricsTopJa4",
        "cdnTopJa4",
        "ja4 requests userAgent",
        _top({"ja4": "ja4", "requests": "requests", "userAgent": "user_agent_sample"}),
        limit=DEFAULT_LIMIT,
    ),
    "top-ips": Metric(
        "CdnMetricsTopIps",
        "cdnTopIps",
        "clientIp requests bandwidth blockedRequests country asn organization",
        _top(
            {
                "clientIp": "client_ip",
                "requests": "requests",
                "bandwidth": "bandwidth",
                "blockedRequests": "blocked_requests",
                "country": "country_code",
                "asn": "asn",
                "organization": "asn_name",
            }
        ),
        limit=DEFAULT_LIMIT,
    ),
    "top-referers": Metric(
        "CdnMetricsTopReferers",
        "cdnTopReferers",
        "referer requests bandwidth",
        _top({"referer": "referer_host", "requests": "requests", "bandwidth": "bandwidth"}),
        limit=DEFAULT_LIMIT,
    ),
    "top-cached-urls": Metric(
        "CdnMetricsTopCachedUrls",
        "cdnTopCachedUrls",
        "url requests bandwidth totalRequests hitRate",
        _top(_CACHE_URL_ROWS),
        limit=DEFAULT_LIMIT,
        omit=("cache_status",),
    ),
    "top-uncached-urls": Metric(
        "CdnMetricsTopUncachedUrls",
        "cdnTopUncachedUrls",
        "url requests bandwidth totalRequests hitRate",
        _top(_CACHE_URL_ROWS),
        limit=DEFAULT_LIMIT,
        omit=("cache_status",),
    ),
    "blocked": Metric(
        "CdnMetricsBlocked",
        "cdnBlocked",
        "reason requests",
        _top({"reason": "reason", "requests": "requests"}),
        omit=(*_STATUS_FILTERS, "cache_status"),
    ),
    "latency": Metric(
        "CdnMetricsLatency",
        "cdnLatency",
        "total { samples p50 p95 p99 } hit { samples p50 p95 p99 } miss { samples p50 p95 p99 }",
        _latency,
    ),
    "latency-timeseries": Metric(
        "CdnMetricsLatencyTimeseries",
        "cdnLatencySeries",
        "ts samples p50 p95 p99",
        _latency_series,
        interval=True,
    ),
    "origin": Metric(
        "CdnMetricsOrigin",
        "cdnOriginSummary",
        "originRequests answered failed status2xx status3xx status4xx status5xx bytesRead p50Ms p95Ms p99Ms "
        "totalP95Ms edgeIncluded edgeRequests edgeBytes",
        _origin,
        filtered=False,
    ),
    "origin-servers": Metric(
        "CdnMetricsOriginServers",
        "cdnOriginServers",
        "server originRequests answered failed status4xx status5xx bytesRead p50Ms p95Ms totalP95Ms lastSeenMs",
        _origin_servers,
        limit=DEFAULT_ORIGIN_SERVERS_LIMIT,
        filtered=False,
    ),
    "origin-timeseries": Metric(
        "CdnMetricsOriginTimeseries",
        "cdnOriginSeries",
        "ts originRequests answered failed status5xx p50Ms p95Ms p99Ms",
        _origin_series,
        interval=True,
        filtered=False,
    ),
    "pops": Metric(
        "CdnMetricsPops",
        "cdnPops",
        "pop requests bandwidth cacheHitPct",
        _top({"pop": "pop", "requests": "requests", "bandwidth": "bandwidth", "cacheHitPct": "cache_hit_pct"}),
    ),
    "file-extensions": Metric(
        "CdnMetricsFileExtensions",
        "cdnFileExtensions",
        "extension requests bandwidth",
        _file_extensions,
        limit=DEFAULT_LIMIT,
    ),
}


def metric_document(metric: Metric, *, filter_: bool = False, compare: bool = False, region: bool = False) -> str:
    """The GraphQL document of a metrics route. ``compare`` adds the previous period to the summary."""
    field, selection, name = metric.field, metric.selection, metric.name
    declared = ["$zoneUuid: ID!", "$minutes: Int!"]
    args = ["zoneUuid: $zoneUuid", "minutes: $minutes"]
    if region:
        field, selection, name = "cdnBandwidthByRegion", "region bandwidth requests", "CdnMetricsBandwidthRegion"
    else:
        if metric.interval:
            declared.append("$intervalSeconds: Int!")
            args.append("intervalSeconds: $intervalSeconds")
        if metric.limit is not None:
            declared.append("$limit: Int!")
            args.append("limit: $limit")
    if compare:
        declared.append("$compare: CdnCompare")
        args.append("compare: $compare")
        selection += " previous { from to totalRequests totalBandwidth cacheHitRate errorRate }"
        selection += " delta { totalRequestsPct totalBandwidthPct cacheHitRatePp errorRatePp }"
    if filter_:
        declared.append("$filter: CdnFilter")
        args.append("filter: $filter")
    return f"query {name}({', '.join(declared)}) {{ {field}({', '.join(args)}) {{ {selection} }} }}"


def metric_request(
    zone_uuid: str, metric_type: str, params: Any, *, compare: bool = False
) -> tuple[Metric, str, dict[str, Any], dict[str, Any], bool]:
    """(metric, document, variables, context, region) of ``get_metrics(zone_uuid, metric_type, params)``."""
    metric = METRICS.get(metric_type)
    if metric is None:
        raise APIError(
            404,
            "Not Found",
            f"metric type {metric_type!r} is not available through GraphQL; supported: {', '.join(sorted(METRICS))}",
        )
    minutes = getattr(params, "minutes", None)
    minutes = DEFAULT_MINUTES if minutes is None else minutes
    interval = getattr(params, "interval_seconds", None)
    interval = DEFAULT_INTERVAL_SECONDS if interval is None else interval
    limit = getattr(params, "limit", None)
    group_by = (getattr(params, "group_by", "") or "time").lower()
    region = metric_type == "bandwidth" and group_by == "region"
    if metric_type == "bandwidth" and group_by not in ("time", "region"):
        raise _bad_request("group_by must be time or region")

    variables: dict[str, Any] = {"zoneUuid": zone_uuid, "minutes": minutes}
    ctx = _context(zone_uuid, minutes)
    if not region:
        if metric.interval:
            variables["intervalSeconds"] = interval
            ctx["interval_seconds"] = interval
        if metric.limit is not None:
            variables["limit"] = metric.limit if limit is None else limit
    if compare:
        variables["compare"] = "PREVIOUS_PERIOD"
    cdn_filter = build_filter(params, metric.omit) if metric.filtered else None
    if cdn_filter is not None:
        variables["filter"] = cdn_filter
    return (
        metric,
        metric_document(metric, filter_=cdn_filter is not None, compare=compare, region=region),
        variables,
        ctx,
        region,
    )


def shape_metric(metric: Metric, data: dict[str, Any], ctx: dict[str, Any], *, region: bool = False) -> dict[str, Any]:
    if region:
        return _bandwidth_region(_rows(data, "cdnBandwidthByRegion"), ctx)
    return metric.shape(_rows(data, metric.field), ctx)


# ── CDN WAF metrics (metrics/waf and metrics/waf/events) ─────────────────────

WAF_DOCUMENT = (
    "query CdnMetricsWaf($zoneUuid: ID!, $minutes: Int!) { "
    "summary: cdnWafSummary(zoneUuid: $zoneUuid, minutes: $minutes) "
    "{ evaluated flagged wouldBlock blocked skipped ruleset notes } "
    "rules: cdnWafRules(zoneUuid: $zoneUuid, minutes: $minutes, limit: 20) { ruleId category description hits } "
    "paths: cdnWafPaths(zoneUuid: $zoneUuid, minutes: $minutes, limit: 20) { path hits } "
    "countries: cdnWafCountries(zoneUuid: $zoneUuid, minutes: $minutes, limit: 20) { country hits } }"
)
WAF_EVENTS_DOCUMENT = (
    "query CdnMetricsWafEvents($zoneUuid: ID!, $minutes: Int!, $limit: Int!, $minScore: Int!) { "
    "cdnWafEvents(zoneUuid: $zoneUuid, minutes: $minutes, limit: $limit, minScore: $minScore) { "
    "timestampMs host method path status country asn clientIp score wouldBlock ruleIds ruleset requestId pop } }"
)
WAF_METRIC_TYPES = ("waf", "waf/events")


def waf_request(zone_uuid: str, metric_type: str, params: Any) -> tuple[str, dict[str, Any]]:
    """(document, variables) of ``get_metrics(zone_uuid, "waf" | "waf/events", params)``."""
    minutes = getattr(params, "minutes", None) or DEFAULT_MINUTES
    variables: dict[str, Any] = {"zoneUuid": zone_uuid, "minutes": minutes}
    if metric_type == "waf":
        return WAF_DOCUMENT, variables
    variables["limit"] = getattr(params, "limit", None) or 50
    variables["minScore"] = getattr(params, "min_score", None) or 0
    return WAF_EVENTS_DOCUMENT, variables


def shape_waf(data: dict[str, Any], minutes: int) -> dict[str, Any]:
    s = data["summary"]
    return {
        "ruleset": s["ruleset"] if s["ruleset"] != "" else None,
        "period_minutes": minutes,
        "evaluated": s["evaluated"],
        "flagged": s["flagged"],
        "would_block": s["wouldBlock"],
        "blocked": s["blocked"],
        "skipped": s["skipped"],
        "top_rules": [
            {"rule_id": r["ruleId"], "category": r["category"], "description": r["description"], "hits": r["hits"]}
            for r in data.get("rules") or []
        ],
        "top_paths": [{"path": r["path"], "hits": r["hits"]} for r in data.get("paths") or []],
        "top_countries": [{"country": r["country"], "hits": r["hits"]} for r in data.get("countries") or []],
        "notes": s["notes"],
    }


def shape_waf_events(data: dict[str, Any]) -> dict[str, Any]:
    events = data.get("cdnWafEvents") or []
    return {
        "events": [
            {
                "timestamp": _utc(int(e["timestampMs"]) // 1000).strftime("%Y-%m-%dT%H:%M:%S.")
                + f"{int(e['timestampMs']) % 1000:03d}Z",
                "score": e["score"],
                "would_block": e["wouldBlock"],
                "rule_ids": e["ruleIds"],
                "ruleset": e["ruleset"],
                "host": e["host"],
                "method": e["method"],
                "path": e["path"],
                "status": e["status"],
                "country": e["country"],
                "asn": e["asn"],
                "client_ip": e["clientIp"],
                "request_id": e["requestId"],
                "pop": e["pop"],
            }
            for e in events
        ],
        # The IPs come back null without cdn_visitors:view; no events is "visible", as REST said.
        "visitor_data_visible": not events or any(e["clientIp"] is not None for e in events),
    }


# ── CDN security analytics ───────────────────────────────────────────────────

SECURITY_BY = ("reason", "rule", "ip", "asn", "country", "path", "user_agent", "pop", "ja4")
SECURITY_ACTIONS = ("blocked", "challenged", "rate_limited", "monitored")
DEFAULT_TIMELINE_BUCKET = 300
MAX_TIMELINE_BUCKETS = 1500

SECURITY_TOP_DOCUMENT = (
    "query CdnSecurityAnalytics($zoneUuid: ID!, $minutes: Int!, $by: CdnSecurityTopBy!, $limit: Int!"
    "{filter_decl}) {{ cdnSecurityTop(zoneUuid: $zoneUuid, minutes: $minutes, by: $by, limit: $limit"
    "{filter_arg}) {{ key label events blocked challenged monitored rateLimited }} }}"
)
SECURITY_TIMELINE_DOCUMENT = (
    "query CdnSecurityTimeline($zoneUuid: ID!, $minutes: Int!, $bucketSeconds: Int!{filter_decl}) "
    "{{ cdnSecurityTimeline(zoneUuid: $zoneUuid, minutes: $minutes, bucketSeconds: $bucketSeconds{filter_arg}) "
    "{{ ts blocked challenged monitored rateLimited }} }}"
)

# Mirrors cubepath-api utils/cdn_security.py: the readable names of the edge causes.
MANAGED_RULES = {
    "attack_live": "Under attack",
    "bf_tool": "Bot protection: known scripting tool",
    "bf_chr": "Bot protection: browser without client hints",
    "bf_chr_any": "Bot protection: browser without Accept",
    "bf_nav": "Bot protection: browser without Accept-Language",
    "bf_fake": "Bot protection: fake search crawler",
    "ai_ua": "AI crawlers",
    "rep_fh1": "FireHOL level1",
    "rep_tor": "Tor exit nodes",
    "rep_off": "CubePath offenders",
    "rep_host": "Hosting networks",
    "bf_js": "Bot protection: browser signals",
    "bf_ja4": "Bot protection: browser fingerprint mismatch",
    "bf_nojs": "Bot protection: no browser signals",
}
REASON_LABELS = {
    "rep_firehol": "Listed by FireHOL level1",
    "bot_js_score": "Browser signals scored low",
    "bot_ja4_mismatch": "Browser fingerprint does not match its User-Agent",
    "bot_no_score": "No browser signals after several pages",
}
_MATCHER_RE = re.compile(r"^r([0-9a-f]{8}|[0-9a-f]{32})(_blk)?$")


def matcher_names(rule_uuid: str) -> list[str]:
    """The four names the edge can give a rule: the short and the long base, each with and without ``_blk``."""
    clean = rule_uuid.replace("-", "").lower()
    bases = [f"r{clean[:8]}", f"r{clean}"]
    return bases + [f"{b}_blk" for b in bases]


def rule_name(key: str, rules: list[tuple[str, str]]) -> str | None:
    """The name of the rule of the zone (``(uuid, name)`` pairs) a matcher of the edge refers to."""
    if key in MANAGED_RULES:
        return MANAGED_RULES[key]
    match = _MATCHER_RE.match(key)
    if not match:
        return None
    ident = match.group(1)
    if len(ident) == 32:
        found = [name for uuid, name in rules if uuid.replace("-", "").lower() == ident]
    else:
        found = [name for uuid, name in rules if uuid.replace("-", "").lower()[:8] == ident]
        if len(found) != 1:  # two rules sharing the prefix: the short name is not a guess
            return None
    return found[0] if found else None


def security_filter(action: str, reason: str, rule_uuid: str) -> dict[str, Any] | None:
    out: dict[str, Any] = {}
    if action:
        if action not in SECURITY_ACTIONS:
            raise _bad_request(f"action must be one of {', '.join(SECURITY_ACTIONS)}")
        out["actions"] = [action]
    if reason:
        out["reason"] = reason
    if rule_uuid:
        out["ruleNames"] = matcher_names(rule_uuid)
    return out or None


def security_top_request(zone_uuid: str, by: str, params: Any) -> tuple[str, dict[str, Any], dict[str, Any]]:
    if by not in SECURITY_BY:
        raise _bad_request(f"by must be one of {', '.join(SECURITY_BY)}")
    minutes = getattr(params, "minutes", None)
    limit = getattr(params, "limit", None)
    minutes = DEFAULT_MINUTES if minutes is None else minutes
    limit = DEFAULT_LIMIT if limit is None else limit
    variables: dict[str, Any] = {"zoneUuid": zone_uuid, "minutes": minutes, "by": by.upper(), "limit": limit}
    sec_filter = security_filter(
        getattr(params, "action", ""), getattr(params, "reason", ""), getattr(params, "rule_uuid", "")
    )
    if sec_filter is not None:
        variables["filter"] = sec_filter
    document = SECURITY_TOP_DOCUMENT.format(
        filter_decl=", $filter: CdnSecurityTopFilter" if sec_filter else "",
        filter_arg=", filter: $filter" if sec_filter else "",
    )
    return document, variables, {"zone_uuid": zone_uuid, "period_minutes": minutes, "by": by}


def shape_security_top(
    data: dict[str, Any], ctx: dict[str, Any], rules: list[tuple[str, str]] | None = None
) -> dict[str, Any]:
    rows = []
    for row in _rows(data, "cdnSecurityTop"):
        label = row["label"]
        if ctx["by"] == "rule":
            label = rule_name(row["key"], rules or []) or label
        elif ctx["by"] == "reason":
            label = REASON_LABELS.get(row["key"], label)
        rows.append(
            {
                "key": row["key"],
                "label": label,
                "events": row["events"],
                "blocked": row["blocked"],
                "challenged": row["challenged"],
                "monitored": row["monitored"],
                "rate_limited": row["rateLimited"],
            }
        )
    return {**ctx, "data": rows}


def timeline_request(zone_uuid: str, params: Any) -> tuple[str, dict[str, Any]]:
    minutes = getattr(params, "minutes", None)
    minutes = DEFAULT_MINUTES if minutes is None else minutes
    bucket = getattr(params, "bucket", None)
    if bucket is None:
        bucket = max(DEFAULT_TIMELINE_BUCKET, -(-minutes * 60 // MAX_TIMELINE_BUCKETS))
    variables: dict[str, Any] = {"zoneUuid": zone_uuid, "minutes": minutes, "bucketSeconds": bucket}
    sec_filter = security_filter(
        getattr(params, "action", ""), getattr(params, "reason", ""), getattr(params, "rule_uuid", "")
    )
    if sec_filter is not None:
        variables["filter"] = sec_filter
    document = SECURITY_TIMELINE_DOCUMENT.format(
        filter_decl=", $filter: CdnSecurityTopFilter" if sec_filter else "",
        filter_arg=", filter: $filter" if sec_filter else "",
    )
    return document, variables


def shape_timeline(data: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "ts": _z_time(r["ts"]),
            "blocked": r["blocked"],
            "challenged": r["challenged"],
            "monitored": r["monitored"],
            "rate_limited": r["rateLimited"],
        }
        for r in _rows(data, "cdnSecurityTimeline")
    ]


# ── DDoS traffic capture ─────────────────────────────────────────────────────

CAPTURE_DOCUMENT = (
    "query DdosTrafficCapture($filter: DdosCaptureFilter!) { ddosTrafficCapture(filter: $filter) { "
    "tsUs node srcIp dstIp srcCountry srcPort dstPort protocol mitigationName isDrop packetLen ttl sampleRate "
    "tcpFlags icmpType icmpCode payloadLen payload } }"
)
STATS_DOCUMENT = (
    "query DdosTrafficStats($filter: DdosStatsFilter!) { ddosTrafficStats(filter: $filter) { intervalSeconds "
    "scrubber { ts passCount dropCount passBytes dropBytes } edge { ts totalCount totalBytes } "
    "buckets { ts passCount droppedCount totalCount passBytes droppedBytes totalBytes } } }"
)

_STATS_INTERVALS = {"10s": "S10", "30s": "S30", "1m": "M1", "5m": "M5", "15m": "M15", "1h": "H1"}
_CAPTURE_LISTS = {
    "include_src_ips": ("includeSrcIps", None),
    "exclude_src_ips": ("excludeSrcIps", None),
    "include_src_ports": ("includeSrcPorts", None),
    "exclude_src_ports": ("excludeSrcPorts", None),
    "include_dst_ports": ("includeDstPorts", None),
    "exclude_dst_ports": ("excludeDstPorts", None),
    "include_protocols": ("includeProtocols", str.upper),
    "exclude_protocols": ("excludeProtocols", str.upper),
    "include_actions": ("includeActions", str.upper),
    "exclude_actions": ("excludeActions", str.upper),
    "include_tcp_flags": ("includeTcpFlags", str.upper),
    "exclude_tcp_flags": ("excludeTcpFlags", str.upper),
}
_CAPTURE_SCALARS = {
    "min_src_port": "minSrcPort",
    "max_src_port": "maxSrcPort",
    "min_dst_port": "minDstPort",
    "max_dst_port": "maxDstPort",
    "min_packet_len": "minPacketLen",
    "max_packet_len": "maxPacketLen",
    "min_ttl": "minTtl",
    "max_ttl": "maxTtl",
    "has_payload": "hasPayload",
    "limit": "limit",
}


# Python 3.10 reads only 3 or 6 digits of fraction and a UTC offset with a colon; 3.11 reads any count
# (truncating past 6) and +HHMM. Written out the 3.11 way so every supported Python reads the same times.
_TIME_FRACTION = re.compile(r"(\d{2}:\d{2}:\d{2})\.(\d+)")
_TIME_OFFSET = re.compile(r"(\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?)([+-]\d{2})(\d{2})$")


def parse_time(value: str) -> datetime:
    """An ISO 8601 time (UTC when it has no zone)."""
    text = value.strip()
    if text[-1:] in ("Z", "z"):
        text = text[:-1] + "+00:00"
    text = _TIME_FRACTION.sub(lambda m: f"{m.group(1)}.{(m.group(2) + '000000')[:6]}", text, count=1)
    text = _TIME_OFFSET.sub(r"\1\2:\3", text, count=1)
    try:
        moment = datetime.fromisoformat(text)
    except ValueError as exc:
        raise _bad_request(f"invalid time {value!r}: use ISO 8601") from exc
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC)


_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def _unix_us(moment: datetime) -> int:
    return (moment - _EPOCH) // timedelta(microseconds=1)


def _floor_seconds(moment: datetime) -> int:
    """The Unix second at or before the moment: the REST routes started the window at the exact instant."""
    return _unix_us(moment) // 1_000_000


def _ceil_seconds(moment: datetime) -> int:
    """The Unix second at or after the moment: cutting the fraction off would leave out the last second."""
    return -(-_unix_us(moment) // 1_000_000)


def capture_request(req: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """(variables, context) of ``DDoSTrafficCaptureRequest``."""
    start, end = parse_time(req.start_time), parse_time(req.end_time)
    flt: dict[str, Any] = {
        "startTime": _floor_seconds(start),
        "endTime": _ceil_seconds(end),
        "destinationIp": req.destination_ip,
    }
    for attr, (name, convert) in _CAPTURE_LISTS.items():
        values = getattr(req, attr)
        if values:
            flt[name] = [convert(v) if convert else v for v in values]
    for attr, name in _CAPTURE_SCALARS.items():
        value = getattr(req, attr)
        if value is not None:
            flt[name] = value
    # The query is in whole seconds: ``window_us`` lets the answer keep only the packets inside the exact window.
    ctx = {"start_time": start.isoformat(), "end_time": end.isoformat(), "window_us": (_unix_us(start), _unix_us(end))}
    return {"filter": flt}, ctx


def _packet_time(ts_us: int) -> str:
    return _utc(ts_us // 1_000_000).replace(microsecond=ts_us % 1_000_000).isoformat()


def shape_capture(data: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    ctx = dict(ctx)
    window = ctx.pop("window_us", None)
    logs = []
    for p in _rows(data, "ddosTrafficCapture"):
        if window is not None and not window[0] <= int(p["tsUs"]) <= window[1]:
            continue
        logs.append(
            {
                "timestamp": _packet_time(p["tsUs"]),
                "node": p["node"],
                "src_ip": p["srcIp"],
                "dst_ip": p["dstIp"],
                "src_port": p["srcPort"],
                "dst_port": p["dstPort"],
                "protocol": p["protocol"],
                "action": "DROP" if p["isDrop"] else "PASS",
                "mitigation_name": p["mitigationName"],
                "is_drop": p["isDrop"],
                "packet_len": p["packetLen"],
                "ttl": p["ttl"],
                "sample_rate": p["sampleRate"],
                "tcp_flags": p["tcpFlags"],
                "icmp_type": p["icmpType"],
                "icmp_code": p["icmpCode"],
                "src_country": p["srcCountry"] or None,
                "payload_len": p["payloadLen"],
                "payload": p["payload"],
            }
        )
    return {**ctx, "total_logs": len(logs), "logs": logs}


def stats_request(req: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    interval = _STATS_INTERVALS.get(req.interval)
    if interval is None:
        raise _bad_request(f"interval must be one of {', '.join(_STATS_INTERVALS)}")
    start, end = parse_time(req.start_time), parse_time(req.end_time)
    flt: dict[str, Any] = {"startTime": _floor_seconds(start), "endTime": _ceil_seconds(end)}
    if req.destination_ips:
        flt["destinationIps"] = list(req.destination_ips)
    flt["interval"] = interval
    ctx = {"start_time": start.isoformat(), "end_time": end.isoformat(), "interval": req.interval}
    return {"filter": flt}, ctx


def shape_stats(data: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    stats = _rows(data, "ddosTrafficStats")
    seconds = stats["intervalSeconds"] or 1
    scrubber = {b["ts"]: b for b in stats["scrubber"]}

    def rate(value: float, per: int = 1) -> float:
        return round(value * per / seconds, 2)

    # Without the edge counters REST gave null totals, not what the scrubber alone adds up to.
    has_edge = stats["edge"] is not None
    buckets = []
    for b in stats["buckets"]:
        s = scrubber.get(b["ts"], {})
        drop_count, drop_bytes = s.get("dropCount", 0), s.get("dropBytes", 0)
        buckets.append(
            {
                "timestamp": _utc(b["ts"]).isoformat(),
                "pass_count": b["passCount"],
                "drop_count": drop_count,
                "pass_bytes": b["passBytes"],
                "drop_bytes": drop_bytes,
                "pass_pps": rate(b["passCount"]),
                "drop_pps": rate(drop_count),
                "pass_bps": rate(b["passBytes"], 8),
                "drop_bps": rate(drop_bytes, 8),
                "total_count": b["totalCount"] if has_edge else None,
                "total_bytes": b["totalBytes"] if has_edge else None,
                "total_pps": rate(b["totalCount"]) if has_edge else None,
                "total_bps": rate(b["totalBytes"], 8) if has_edge else None,
                "dropped_count": b["droppedCount"],
                "dropped_bytes": b["droppedBytes"],
                "dropped_pps": rate(b["droppedCount"]),
                "dropped_bps": rate(b["droppedBytes"], 8),
            }
        )
    return {
        **ctx,
        "total_pass": sum(b["pass_count"] for b in buckets),
        "total_drop": sum(b["drop_count"] for b in buckets),
        "total_packets": sum(b["total_count"] for b in buckets) if has_edge else None,
        "dropped_packets": sum(b["dropped_count"] for b in buckets),
        "edge_available": stats["edge"] is not None,
        "buckets": buckets,
    }


# ── Object Storage ───────────────────────────────────────────────────────────

USAGE_DOCUMENT = (
    "query ObjectStorageUsage($period: String, $projectId: ID, $tier: String, $tag: [String!]) { "
    "objectStorageUsage(period: $period, projectId: $projectId, tier: $tier, tag: $tag) { "
    "period since until metricsAvailable totalCost projectedCost availableMonths "
    "tiers { tier { uuid slug name media } storageGibHours storageGibMonth egressBytes cdnBytes classARequests "
    "classBRequests classBCdnRequests replicationEgressBytes cost projectedCost "
    "freeTier { storageGbMonth { included used } egressGb { included used } requests { included used } } } "
    "buckets { uuid name status projectId tierUuid storageGibHours storageGibMonth egressBytes cdnBytes "
    "classARequests classBRequests classBCdnRequests replicationEgressBytes cost tags { key value } } } }"
)
DELIVERIES_DOCUMENT = (
    "query ObjectStorageEventDeliveries($destinationUuid: ID!, $status: DeliveryStatus, $limit: Int!, "
    "$before: Count) { objectStorageEventDeliveries(destinationUuid: $destinationUuid, status: $status, "
    "limit: $limit, before: $before) { available deliveries { tsMs eventId deliveryId eventType bucketUuid "
    "ruleUuid objectKey attempt status httpStatus latencyMs error } } }"
)
DEFAULT_DELIVERIES_LIMIT = 50
MAX_BUCKET_NAME_LOOKUPS = 15  # the endpoint rejects more than 15 aliases per document


def usage_variables(period: str | None, project_id: int | None, tier: str | None) -> dict[str, Any]:
    return {
        "period": period or None,
        "projectId": None if project_id is None else str(project_id),
        "tier": tier or None,
        "tag": None,
    }


def shape_usage(data: dict[str, Any]) -> dict[str, Any]:
    usage = _rows(data, "objectStorageUsage")
    buckets = []
    for b in usage["buckets"]:
        row = _snake_keys({k: v for k, v in b.items() if k != "tags"})
        row["project_id"] = None if b["projectId"] is None else int(b["projectId"])
        row["tags"] = {t["key"]: t["value"] for t in b["tags"]}
        buckets.append(row)
    return {
        "period": usage["period"],
        "since": _naive_time(usage["since"]),
        "until": _naive_time(usage["until"]),
        "metrics_available": usage["metricsAvailable"],
        "total_cost": usage["totalCost"],
        "projected_cost": usage["projectedCost"],
        "tiers": _snake_keys(usage["tiers"]),
        "buckets": buckets,
        "available_months": list(usage["availableMonths"]),
    }


def deliveries_variables(
    uuid: str, status: str | None, limit: int | None, before: int | None
) -> tuple[dict[str, Any], int]:
    count = DEFAULT_DELIVERIES_LIMIT if limit is None else limit
    return (
        {
            "destinationUuid": uuid,
            "status": status.upper() if status else None,
            "limit": count,
            "before": before,
        },
        count,
    )


def bucket_names_document(uuids: list[str]) -> tuple[str, dict[str, Any]]:
    declared = ", ".join(f"$u{i}: ID!" for i in range(len(uuids)))
    fields = " ".join(f"b{i}: objectStorageBucket(uuid: $u{i}) {{ name }}" for i in range(len(uuids)))
    return f"query BucketNames({declared}) {{ {fields} }}", {f"u{i}": u for i, u in enumerate(uuids)}


def shape_deliveries(data: dict[str, Any], limit: int, names: dict[str, str | None] | None = None) -> dict[str, Any]:
    page = _rows(data, "objectStorageEventDeliveries")
    if not page["available"]:
        raise APIError(503, "Service Unavailable", "The delivery history is temporarily unavailable")
    names = names or {}
    rows = []
    for d in page["deliveries"]:
        ms = d["tsMs"]
        rows.append(
            {
                "ts": _utc(ms // 1000).strftime("%Y-%m-%dT%H:%M:%S.") + f"{ms % 1000:03d}",
                "ts_ms": ms,
                "event_id": d["eventId"],
                "delivery_id": d["deliveryId"],
                "event_type": d["eventType"],
                "bucket_uuid": d["bucketUuid"],
                "bucket_name": names.get(d["bucketUuid"]),
                "rule_uuid": d["ruleUuid"],
                "object_key": d["objectKey"],
                "attempt": d["attempt"],
                "status": d["status"].lower(),
                "http_status": d["httpStatus"],
                "latency_ms": d["latencyMs"],
                "error": d["error"],
            }
        )
    return {"deliveries": rows, "next_before": rows[-1]["ts_ms"] if rows and len(rows) >= limit else None}


# ── Kubernetes ───────────────────────────────────────────────────────────────

_K8S_RANGES = {"1h": "H1", "3h": "H3", "6h": "H6", "12h": "H12", "24h": "H24", "3d": "D3", "7d": "D7", "30d": "D30"}
_SERIES = "start end step series { name unit points { ts value } }"
K8S_METRICS_DOCUMENT = (
    "query KubernetesMetrics($uuid: ID!, $range: TimeRange!) { kubernetesCluster(uuid: $uuid) { "
    f"metrics(range: $range) {{ {_SERIES} }} }} }}"
)
K8S_NODE_METRICS_DOCUMENT = (
    "query KubernetesNodeMetrics($uuid: ID!, $range: TimeRange!) { kubernetesCluster(uuid: $uuid) { nodes { name "
    f"allocatable {{ cpuM }} metrics(range: $range) {{ {_SERIES} }} "
    "vps { metrics(range: $range, "
    "metrics: [CPU_USAGE, DISK_READ, DISK_WRITE, NETWORK_RECEIVE, NETWORK_TRANSMIT, MEMORY_USAGE]) "
    "{ series { name unit points { ts value } } } } } } }"
)
# kubelet series of GraphQL -> the names of REST.
_NODE_SERIES = {"ready": "ready", "cpu_usage": "cpu_m", "memory_usage": "mem_bytes"}


def k8s_variables(uuid: str, time_range: str) -> dict[str, Any]:
    gql_range = _K8S_RANGES.get(time_range)
    if gql_range is None:
        raise _bad_request(f"time_range must be one of {', '.join(_K8S_RANGES)}")
    return {"uuid": uuid, "range": gql_range}


MDB_METRICS_DOCUMENT = (
    "query ManagedDatabaseMetrics($uuid: ID!, $range: TimeRange!, $metrics: [String!]) { "
    "managedDatabase(uuid: $uuid) { "
    f"metrics(range: $range, metrics: $metrics) {{ {_SERIES} }} }} }}"
)


def mdb_variables(uuid: str, time_range: str | None, metrics: list[str] | None) -> dict[str, Any]:
    """The variables of ManagedDatabase.metrics: the range preset (default 1h) and, when given, the series names."""
    gql_range = _K8S_RANGES.get(time_range or "1h")
    if gql_range is None:
        raise _bad_request(f"time_range must be one of {', '.join(_K8S_RANGES)}")
    variables: dict[str, Any] = {"uuid": uuid, "range": gql_range}
    if metrics:
        variables["metrics"] = list(metrics)
    return variables


def shape_mdb_metrics(data: dict[str, Any], uuid: str) -> dict[str, Any]:
    database = data.get("managedDatabase")
    if not database:
        raise APIError(404, "Not Found", f"Managed database {uuid} not found")
    result = database["metrics"]
    return {
        "start": result["start"],
        "end": result["end"],
        "step": result["step"],
        "metrics": {s["name"]: _points(s) for s in result["series"]},
    }


def _points(series: dict[str, Any], scale: float = 1.0) -> list[list[float]]:
    return [[p["ts"], round(p["value"] * scale, 6) if scale != 1.0 else p["value"]] for p in series["points"]]


def shape_k8s_metrics(data: dict[str, Any], uuid: str) -> dict[str, Any]:
    cluster = data.get("kubernetesCluster")
    if not cluster:
        raise APIError(404, "Not Found", f"Cluster {uuid} not found")
    result = cluster["metrics"]
    return {
        "start": result["start"],
        "end": result["end"],
        "step": result["step"],
        "metrics": {s["name"]: _points(s) for s in result["series"]},
    }


def other_node_vps_refusal(error: dict[str, Any], data: dict[str, Any], node_name: str) -> bool:
    """True for the refusal of the server of another node than ``node_name`` (a failed or suspended VPS is
    FORBIDDEN on KubernetesNode.vps): the query reads every node, the caller asked for one, and the REST
    route never looked at the other servers. The refusal of the node asked for is kept."""
    path = error.get("path") or []
    if (error.get("extensions") or {}).get("code") != "FORBIDDEN" or len(path) != 4:
        return False
    if path[0] != "kubernetesCluster" or path[1] != "nodes" or path[3] != "vps" or not isinstance(path[2], int):
        return False
    nodes = (data.get("kubernetesCluster") or {}).get("nodes") or []
    if isinstance(path[2], bool) or not 0 <= path[2] < len(nodes) or not nodes[path[2]]:
        return False
    return bool(nodes[path[2]].get("name") != node_name)


def shape_k8s_node_metrics(data: dict[str, Any], uuid: str, node_name: str) -> dict[str, Any]:
    cluster = data.get("kubernetesCluster")
    if not cluster:
        raise APIError(404, "Not Found", f"Cluster {uuid} not found")
    node = next((n for n in cluster["nodes"] if n["name"] == node_name), None)
    if node is None:
        raise APIError(404, "Not Found", f"Node {node_name} not found")
    result = node["metrics"]
    cpu_m = (node.get("allocatable") or {}).get("cpuM") or 0
    metrics: dict[str, list[list[float]]] = {}
    for s in result["series"]:
        if s["name"] == "cpu_usage":
            # The ratio of the allocatable CPU back to the millicores REST gave.
            metrics["cpu_m"] = _points(s, cpu_m)
        elif s["name"] in _NODE_SERIES:
            metrics[_NODE_SERIES[s["name"]]] = _points(s)
    for s in ((node.get("vps") or {}).get("metrics") or {}).get("series", []):
        metrics[f"vps_{s['name']}"] = _points(s)
    return {"start": result["start"], "end": result["end"], "step": result["step"], "metrics": metrics}
