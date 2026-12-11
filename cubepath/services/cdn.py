from __future__ import annotations

from typing import TYPE_CHECKING, Any

from cubepath.models.cdn import (
    CDNCacheLimits,
    CDNMetricsParams,
    CDNOrigin,
    CDNPlan,
    CDNPurge,
    CDNPurgeStatus,
    CDNRule,
    CDNSecurityAnalyticsParams,
    CDNSecurityTimelineParams,
    CDNSecurityTimelinePoint,
    CDNSecurityTopResponse,
    CDNSignedURL,
    CDNTopJa4Response,
    CDNZone,
    CreateCDNOriginRequest,
    CreateCDNRuleRequest,
    CreateCDNZoneRequest,
    UpdateCDNOriginRequest,
    UpdateCDNRuleRequest,
    UpdateCDNZoneRequest,
)
from cubepath.services import _graphql as _gql

if TYPE_CHECKING:
    from cubepath.client import CubePathClient


class CDNService:
    def __init__(self, client: CubePathClient) -> None:
        self._client = client

    # ── Zones ────────────────────────────────────────────────────

    def list_zones(self) -> list[CDNZone]:
        data: list[dict[str, Any]] = self._client.get("/cdn/zones")
        return [CDNZone.from_dict(z) for z in data]

    def get_zone(self, zone_uuid: str) -> CDNZone:
        data: dict[str, Any] = self._client.get(f"/cdn/zones/{zone_uuid}")
        return CDNZone.from_dict(data)

    def create_zone(self, req: CreateCDNZoneRequest) -> CDNZone:
        data: dict[str, Any] = self._client.post("/cdn/zones", json=req.to_dict())
        return CDNZone.from_dict(data)

    def update_zone(self, zone_uuid: str, req: UpdateCDNZoneRequest) -> CDNZone:
        data: dict[str, Any] = self._client.patch(f"/cdn/zones/{zone_uuid}", json=req.to_dict())
        return CDNZone.from_dict(data)

    def delete_zone(self, zone_uuid: str) -> None:
        self._client.delete(f"/cdn/zones/{zone_uuid}")

    def get_zone_pricing(self, zone_uuid: str) -> Any:
        return self._client.get(f"/cdn/zones/{zone_uuid}/pricing")

    def list_plans(self) -> list[CDNPlan]:
        data: list[dict[str, Any]] = self._client.get("/cdn/plans")
        return [CDNPlan.from_dict(p) for p in data]

    # ── Origins ──────────────────────────────────────────────────

    def list_origins(self, zone_uuid: str) -> list[CDNOrigin]:
        data: list[dict[str, Any]] = self._client.get(f"/cdn/zones/{zone_uuid}/origins")
        return [CDNOrigin.from_dict(o) for o in data]

    def create_origin(self, zone_uuid: str, req: CreateCDNOriginRequest) -> CDNOrigin:
        data: dict[str, Any] = self._client.post(f"/cdn/zones/{zone_uuid}/origins", json=req.to_dict())
        return CDNOrigin.from_dict(data)

    def update_origin(self, zone_uuid: str, origin_uuid: str, req: UpdateCDNOriginRequest) -> CDNOrigin:
        data: dict[str, Any] = self._client.patch(
            f"/cdn/zones/{zone_uuid}/origins/{origin_uuid}",
            json=req.to_dict(),
        )
        return CDNOrigin.from_dict(data)

    def delete_origin(self, zone_uuid: str, origin_uuid: str) -> None:
        self._client.delete(f"/cdn/zones/{zone_uuid}/origins/{origin_uuid}")

    # ── Rules ────────────────────────────────────────────────────

    def list_rules(self, zone_uuid: str) -> list[CDNRule]:
        data: list[dict[str, Any]] = self._client.get(f"/cdn/zones/{zone_uuid}/rules")
        return [CDNRule.from_dict(r) for r in data]

    def get_rule(self, zone_uuid: str, rule_uuid: str) -> CDNRule:
        data: dict[str, Any] = self._client.get(f"/cdn/zones/{zone_uuid}/rules/{rule_uuid}")
        return CDNRule.from_dict(data)

    def create_rule(self, zone_uuid: str, req: CreateCDNRuleRequest) -> CDNRule:
        data: dict[str, Any] = self._client.post(f"/cdn/zones/{zone_uuid}/rules", json=req.to_dict())
        return CDNRule.from_dict(data)

    def update_rule(self, zone_uuid: str, rule_uuid: str, req: UpdateCDNRuleRequest) -> CDNRule:
        data: dict[str, Any] = self._client.patch(
            f"/cdn/zones/{zone_uuid}/rules/{rule_uuid}",
            json=req.to_dict(),
        )
        return CDNRule.from_dict(data)

    def delete_rule(self, zone_uuid: str, rule_uuid: str) -> None:
        self._client.delete(f"/cdn/zones/{zone_uuid}/rules/{rule_uuid}")

    # ── WAF Rules ────────────────────────────────────────────────

    def list_waf_rules(self, zone_uuid: str) -> list[CDNRule]:
        data: list[dict[str, Any]] = self._client.get(f"/cdn/zones/{zone_uuid}/waf-rules")
        return [CDNRule.from_dict(r) for r in data]

    def get_waf_rule(self, zone_uuid: str, rule_uuid: str) -> CDNRule:
        data: dict[str, Any] = self._client.get(f"/cdn/zones/{zone_uuid}/waf-rules/{rule_uuid}")
        return CDNRule.from_dict(data)

    def create_waf_rule(self, zone_uuid: str, req: CreateCDNRuleRequest) -> CDNRule:
        data: dict[str, Any] = self._client.post(f"/cdn/zones/{zone_uuid}/waf-rules", json=req.to_dict())
        return CDNRule.from_dict(data)

    def update_waf_rule(self, zone_uuid: str, rule_uuid: str, req: UpdateCDNRuleRequest) -> CDNRule:
        data: dict[str, Any] = self._client.patch(
            f"/cdn/zones/{zone_uuid}/waf-rules/{rule_uuid}",
            json=req.to_dict(),
        )
        return CDNRule.from_dict(data)

    def delete_waf_rule(self, zone_uuid: str, rule_uuid: str) -> None:
        self._client.delete(f"/cdn/zones/{zone_uuid}/waf-rules/{rule_uuid}")

    # ── Metrics ──────────────────────────────────────────────────

    def get_metrics(self, zone_uuid: str, metric_type: str, params: CDNMetricsParams | None = None) -> Any:
        """One metrics route of the zone, served through GraphQL; the answer has the shape the REST route had.

        ``metric_type`` is one of ``_graphql.METRICS`` (summary, requests, bandwidth, cache, status-codes,
        status-series, top-urls, top-countries, top-asn, top-user-agents, top-ja4, top-ips, top-referers,
        top-cached-urls, top-uncached-urls, blocked, latency, latency-timeseries, origin, origin-servers,
        origin-timeseries, pops, file-extensions) or ``waf`` / ``waf/events`` (the latter takes ``limit`` and
        ``min_score``; ``client_ip`` is None without cdn_visitors:view). ``domain`` and the ``from``/``to`` window
        (but for the summary) are not in the answer: GraphQL does not carry them.
        """
        if metric_type in _gql.WAF_METRIC_TYPES:
            document, variables = _gql.waf_request(zone_uuid, metric_type, params)
            data = self._client.graphql(document, variables)
            if metric_type == "waf":
                return _gql.shape_waf(data, variables["minutes"])
            return _gql.shape_waf_events(data)
        metric, document, variables, ctx, region = _gql.metric_request(zone_uuid, metric_type, params)
        data = self._client.graphql(document, variables)
        return _gql.shape_metric(metric, data, ctx, region=region)

    def get_metrics_summary(self, zone_uuid: str, params: CDNMetricsParams | None = None) -> Any:
        """Totals: requests, bandwidth, cache hit rate and error rate."""
        return self.get_metrics(zone_uuid, "summary", params)

    def get_metrics_requests(self, zone_uuid: str, params: CDNMetricsParams | None = None) -> Any:
        """Requests over time."""
        return self.get_metrics(zone_uuid, "requests", params)

    def get_metrics_bandwidth(self, zone_uuid: str, params: CDNMetricsParams | None = None) -> Any:
        """Bandwidth over time, or by region with group_by="region"."""
        return self.get_metrics(zone_uuid, "bandwidth", params)

    def get_metrics_cache(self, zone_uuid: str, params: CDNMetricsParams | None = None) -> Any:
        """Cache hits and misses over time."""
        return self.get_metrics(zone_uuid, "cache", params)

    def get_metrics_status_codes(self, zone_uuid: str, params: CDNMetricsParams | None = None) -> Any:
        """Requests by HTTP status code."""
        return self.get_metrics(zone_uuid, "status-codes", params)

    def get_metrics_top_urls(self, zone_uuid: str, params: CDNMetricsParams | None = None) -> Any:
        """Most requested URLs."""
        return self.get_metrics(zone_uuid, "top-urls", params)

    def get_metrics_top_countries(self, zone_uuid: str, params: CDNMetricsParams | None = None) -> Any:
        """Countries sending the most requests."""
        return self.get_metrics(zone_uuid, "top-countries", params)

    def get_metrics_top_asn(self, zone_uuid: str, params: CDNMetricsParams | None = None) -> Any:
        """Networks (ASN) sending the most requests."""
        return self.get_metrics(zone_uuid, "top-asn", params)

    def get_metrics_top_user_agents(self, zone_uuid: str, params: CDNMetricsParams | None = None) -> Any:
        """Most common user agents."""
        return self.get_metrics(zone_uuid, "top-user-agents", params)

    def get_metrics_blocked(self, zone_uuid: str, params: CDNMetricsParams | None = None) -> Any:
        """Requests blocked by WAF and rate limit rules."""
        return self.get_metrics(zone_uuid, "blocked", params)

    def get_metrics_pops(self, zone_uuid: str, params: CDNMetricsParams | None = None) -> Any:
        """Requests by CDN location."""
        return self.get_metrics(zone_uuid, "pops", params)

    def get_metrics_file_extensions(self, zone_uuid: str, params: CDNMetricsParams | None = None) -> Any:
        """Requests by file extension."""
        return self.get_metrics(zone_uuid, "file-extensions", params)

    def get_metrics_top_ja4(self, zone_uuid: str, params: CDNMetricsParams | None = None) -> CDNTopJa4Response:
        """Most frequent JA4 TLS fingerprints (needs the cdn_visitors:view permission)."""
        return CDNTopJa4Response.from_dict(self.get_metrics(zone_uuid, "top-ja4", params))

    # ── Cache limits ─────────────────────────────────────────────

    def get_cache_limits(self, zone_uuid: str) -> CDNCacheLimits:
        """Limits of the cache of the zone and how much of them is used. Set by the CubePath team; None is no limit."""
        data: dict[str, Any] = self._client.get(f"/cdn/zones/{zone_uuid}/cache-limits")
        return CDNCacheLimits.from_dict(data)

    # ── Security analytics ───────────────────────────────────────

    def security_analytics(
        self, zone_uuid: str, by: str, params: CDNSecurityAnalyticsParams | None = None
    ) -> CDNSecurityTopResponse:
        """Security events of the zone ranked by one dimension (see SECURITY_ANALYTICS_BY)."""
        document, variables, ctx = _gql.security_top_request(zone_uuid, by, params)
        data = self._client.graphql(document, variables)
        rules: list[tuple[str, str]] | None = None
        if by == "rule":
            # GraphQL labels a rule with the name the edge gave it; REST showed the name of the rule of the zone.
            rules = [(r.uuid, r.name) for r in [*self.list_rules(zone_uuid), *self.list_waf_rules(zone_uuid)]]
        return CDNSecurityTopResponse.from_dict(_gql.shape_security_top(data, ctx, rules))

    def security_timeline(
        self, zone_uuid: str, params: CDNSecurityTimelineParams | None = None
    ) -> list[CDNSecurityTimelinePoint]:
        """Security events of the zone over time."""
        document, variables = _gql.timeline_request(zone_uuid, params)
        data = self._client.graphql(document, variables)
        return [CDNSecurityTimelinePoint.from_dict(p) for p in _gql.shape_timeline(data)]

    # ── Actions ──────────────────────────────────────────────────

    def request_ssl(self, zone_uuid: str) -> Any:
        """Re-trigger automatic SSL issuance for the zone's current custom_domain.

        Use after fixing a missing/incorrect CNAME — the PATCH zone flow only
        queues a cert task when custom_domain changes, so this is the way to
        retry without resetting the field.
        """
        return self._client.post(f"/cdn/zones/{zone_uuid}/request-ssl")

    def move_zone_to_project(self, zone_uuid: str, project_id: int) -> Any:
        """Reassign a CDN zone to a different project in the same organization."""
        return self._client.post(
            f"/cdn/zones/{zone_uuid}/move-project",
            json={"project_id": project_id},
        )

    # ── Cache purge ──────────────────────────────────────────────

    def purge_cache(self, zone_uuid: str, *, everything: bool = False, paths: list[str] | None = None) -> CDNPurge:
        """Purge every cached file, or up to 100 paths (a trailing * purges a prefix). Set exactly one."""
        data: dict[str, Any] = self._client.post(
            f"/cdn/zones/{zone_uuid}/purge-cache",
            json={"everything": everything, "paths": paths or []},
        )
        return CDNPurge.from_dict(data)

    def list_purges(self, zone_uuid: str) -> list[CDNPurgeStatus]:
        """Latest 20 purges of the zone, newest first, with their progress per CDN location."""
        data: list[dict[str, Any]] = self._client.get(f"/cdn/zones/{zone_uuid}/purge-cache")
        return [CDNPurgeStatus.from_dict(p) for p in data]

    # ── Token Auth ───────────────────────────────────────────────

    def rotate_token_secret(self, zone_uuid: str) -> str:
        """Generate a new Token Auth secret and return it. It cannot be read again later."""
        data: dict[str, Any] = self._client.post(f"/cdn/zones/{zone_uuid}/token-auth/rotate-secret")
        secret: str = data.get("token_auth_secret", "")
        return secret

    def sign_url(
        self, zone_uuid: str, path: str, *, expires_in: int = 3600, client_ip: str | None = None
    ) -> CDNSignedURL:
        """Signed URL for a zone with Token Auth, valid expires_in seconds (60 to 604800).

        client_ip is required when the zone binds URLs to the client IP.
        """
        body: dict[str, Any] = {"path": path, "expires_in": expires_in}
        if client_ip is not None:
            body["client_ip"] = client_ip
        data: dict[str, Any] = self._client.post(f"/cdn/zones/{zone_uuid}/token-auth/sign-url", json=body)
        return CDNSignedURL.from_dict(data)
