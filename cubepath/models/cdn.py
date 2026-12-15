from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

__all__ = [
    "CDNZone",
    "CDNOrigin",
    "CDNRule",
    "CDNPlan",
    "CDNMetricsParams",
    "CreateCDNZoneRequest",
    "UpdateCDNZoneRequest",
    "CreateCDNOriginRequest",
    "UpdateCDNOriginRequest",
    "CreateCDNRuleRequest",
    "UpdateCDNRuleRequest",
    "CDNPurge",
    "CDNPurgePop",
    "CDNPurgeStatus",
    "CDNSignedURL",
    "CDNCacheLimits",
    "CDNCacheRulesLimit",
    "CDNCacheKeyLimit",
    "CDNCacheStaleLimit",
    "CDNCachePurgeLimit",
    "CDNBotProtection",
    "CDNBotProtectionUpdate",
    "CDNSecurity",
    "CDNSecurityUpdate",
    "CDNSecurityAnalyticsParams",
    "CDNSecurityTimelineParams",
    "CDNSecurityTopRow",
    "CDNSecurityTopResponse",
    "CDNSecurityTimelinePoint",
    "CDNJa4Row",
    "CDNTopJa4Response",
    "FIREWALL_ACTIONS",
    "BYPASS_SKIPS",
    "SECURITY_ANALYTICS_BY",
    "SECURITY_ANALYTICS_ACTIONS",
    "RATE_LIMIT_BY",
    "RATE_LIMIT_ACTIONS",
]

FIREWALL_ACTIONS = ("block", "challenge", "allow")
"""Values of action_config["action"] of the firewall_ip, firewall_country and firewall_asn rules (a
rule without action blocks). firewall_ua takes block and challenge only."""

BYPASS_SKIPS = ("bot_protection", "reputation")
"""Values added to action_config["skip"] of a bypass rule: skip the bot protection or the security level."""

SECURITY_ANALYTICS_BY = ("reason", "rule", "ip", "asn", "country", "path", "user_agent", "pop", "ja4")
"""Values of the by parameter of CDNService.security_analytics. ip, user_agent and ja4 need the
cdn_visitors:view permission."""

SECURITY_ANALYTICS_ACTIONS = ("blocked", "challenged", "rate_limited", "monitored")

RATE_LIMIT_BY = ("ip", "ip_path", "net", "asn", "country", "ja4", "header", "cookie", "query")
"""Values of action_config["by"] of a rate_limit rule. header, cookie and query need "by_name"."""

RATE_LIMIT_ACTIONS = ("block", "challenge")
"""Values of action_config["action"] of a rate_limit rule. Other keys: "count_status" (list of status
codes) and "mitigation_timeout" (0 or 60 to 86400 seconds). match_conditions accept "ja4" (a list of
fingerprints)."""


def _opt_int(data: dict[str, Any], key: str) -> int | None:
    v = data.get(key)
    return None if v is None else int(v)


@dataclass
class CDNCacheRulesLimit:
    max: int | None = None
    """Most cache rules the zone admits; None is no limit."""
    used: int | None = None
    """Cache rules the zone has. Only in get_cache_limits."""

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> CDNCacheRulesLimit:
        data = data or {}
        return cls(max=_opt_int(data, "max"), used=_opt_int(data, "used"))


@dataclass
class CDNCacheKeyLimit:
    level: str = "headers"
    """basic, lists or headers: how much a cache key rule may use."""
    max_query_params: int = 50
    max_vary_headers: int = 3

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> CDNCacheKeyLimit:
        data = data or {}
        return cls(
            level=data.get("level", "headers"),
            max_query_params=data.get("max_query_params", 50),
            max_vary_headers=data.get("max_vary_headers", 3),
        )


@dataclass
class CDNCacheStaleLimit:
    max_grace_seconds: int | None = None
    max_stale_if_error_seconds: int | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> CDNCacheStaleLimit:
        data = data or {}
        return cls(
            max_grace_seconds=_opt_int(data, "max_grace_seconds"),
            max_stale_if_error_seconds=_opt_int(data, "max_stale_if_error_seconds"),
        )


@dataclass
class CDNCachePurgeLimit:
    per_hour: int | None = None
    heavy_per_hour: int | None = None
    """Whole-zone and prefix purges per hour."""
    used_last_hour: int | None = None
    heavy_used_last_hour: int | None = None
    """The two used_* fields are only in get_cache_limits."""

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> CDNCachePurgeLimit:
        data = data or {}
        return cls(
            per_hour=_opt_int(data, "per_hour"),
            heavy_per_hour=_opt_int(data, "heavy_per_hour"),
            used_last_hour=_opt_int(data, "used_last_hour"),
            heavy_used_last_hour=_opt_int(data, "heavy_used_last_hour"),
        )


@dataclass
class CDNCacheLimits:
    """What the cache of a zone is limited to. Read only: the CubePath team sets it. None is no limit."""

    max_object_bytes: int | None = None
    """Largest object stored in the cache; a larger one is served without storing it."""
    min_rule_ttl_seconds: int | None = None
    cache_rules: CDNCacheRulesLimit = field(default_factory=CDNCacheRulesLimit)
    cache_key: CDNCacheKeyLimit = field(default_factory=CDNCacheKeyLimit)
    stale: CDNCacheStaleLimit = field(default_factory=CDNCacheStaleLimit)
    purge: CDNCachePurgeLimit = field(default_factory=CDNCachePurgeLimit)
    quota_bytes: int | None = None
    quota_bytes_used: int | None = None
    analytics_days: int | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CDNCacheLimits:
        return cls(
            max_object_bytes=_opt_int(data, "max_object_bytes"),
            min_rule_ttl_seconds=_opt_int(data, "min_rule_ttl_seconds"),
            cache_rules=CDNCacheRulesLimit.from_dict(data.get("cache_rules")),
            cache_key=CDNCacheKeyLimit.from_dict(data.get("cache_key")),
            stale=CDNCacheStaleLimit.from_dict(data.get("stale")),
            purge=CDNCachePurgeLimit.from_dict(data.get("purge")),
            quota_bytes=_opt_int(data, "quota_bytes"),
            quota_bytes_used=_opt_int(data, "quota_bytes_used"),
            analytics_days=_opt_int(data, "analytics_days"),
        )


@dataclass
class CDNBotProtection:
    mode: str = "off"
    """off, log, challenge or block."""
    ai_crawlers: str = "allow"
    """allow or block."""
    available: bool = False
    """False while the platform has not enabled the feature: modes other than off are refused."""
    log_available: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CDNBotProtection:
        return cls(**{k: data.get(k, f.default) for k, f in cls.__dataclass_fields__.items()})


@dataclass
class CDNBotProtectionUpdate:
    """Only the keys that are set change."""

    mode: str | None = None
    ai_crawlers: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {k: v for k in ("mode", "ai_crawlers") if (v := getattr(self, k)) is not None}


@dataclass
class CDNSecurity:
    level: str = "off"
    """off, low, medium or high."""
    level_effective: str = "off"
    """under_attack while the Under Attack mode is on, otherwise the same as level. Read only."""
    available: bool = False
    lists: dict[str, list[str]] = field(default_factory=dict)
    """The reputation lists each level applies, by level."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CDNSecurity:
        return cls(
            level=data.get("level", "off"),
            level_effective=data.get("level_effective", "off"),
            available=data.get("available", False),
            lists=data.get("lists") or {},
        )


@dataclass
class CDNSecurityUpdate:
    level: str | None = None
    """off, low, medium or high. under_attack is not a level: use the Under Attack settings."""

    def to_dict(self) -> dict[str, Any]:
        return {} if self.level is None else {"level": self.level}


@dataclass
class CDNSecurityAnalyticsParams:
    minutes: int | None = None
    """1 to 43200, default 60."""
    action: str = ""
    """One of SECURITY_ANALYTICS_ACTIONS."""
    reason: str = ""
    rule_uuid: str = ""
    limit: int | None = None
    """1 to 100, default 20."""

    def to_params(self) -> dict[str, Any]:
        d: dict[str, Any] = {}
        if self.minutes is not None:
            d["minutes"] = self.minutes
        if self.limit is not None:
            d["limit"] = self.limit
        for k in ("action", "reason", "rule_uuid"):
            v = getattr(self, k)
            if v:
                d[k] = v
        return d


@dataclass
class CDNSecurityTimelineParams:
    minutes: int | None = None
    bucket: int | None = None
    """Width of each point in seconds, 60 to 86400, default 300."""
    action: str = ""
    reason: str = ""
    rule_uuid: str = ""

    def to_params(self) -> dict[str, Any]:
        d: dict[str, Any] = {}
        if self.minutes is not None:
            d["minutes"] = self.minutes
        if self.bucket is not None:
            d["bucket"] = self.bucket
        for k in ("action", "reason", "rule_uuid"):
            v = getattr(self, k)
            if v:
                d[k] = v
        return d


@dataclass
class CDNSecurityTopRow:
    key: str = ""
    label: str = ""
    """Readable name of the key, given by the server: by rule the name of the rule (text a member wrote) or of the
    platform protection, by reason the name of the reason; the key when there is none (the organization by asn)."""
    events: int = 0
    blocked: int = 0
    challenged: int = 0
    monitored: int = 0
    """What a bot protection in log mode would have refused."""
    rate_limited: int = 0

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CDNSecurityTopRow:
        return cls(**{k: data.get(k, f.default) for k, f in cls.__dataclass_fields__.items()})


@dataclass
class CDNSecurityTopResponse:
    zone_uuid: str = ""
    domain: str = ""
    period_minutes: int = 0
    by: str = ""
    retention_days: int = 0
    """0: GraphQL does not give the retention of the security log (REST answered 30)."""
    visitor_data_visible: bool = False
    """True by ip, user_agent and ja4, which the server refuses (403) without cdn_visitors:view; False by the other
    dimensions, whatever the permission (GraphQL does not say it there)."""
    data: list[CDNSecurityTopRow] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CDNSecurityTopResponse:
        return cls(
            zone_uuid=data.get("zone_uuid", ""),
            domain=data.get("domain", ""),
            period_minutes=data.get("period_minutes", 0),
            by=data.get("by", ""),
            retention_days=data.get("retention_days", 0),
            visitor_data_visible=data.get("visitor_data_visible", False),
            data=[CDNSecurityTopRow.from_dict(r) for r in data.get("data", [])],
        )


@dataclass
class CDNSecurityTimelinePoint:
    ts: str = ""
    blocked: int = 0
    challenged: int = 0
    monitored: int = 0
    rate_limited: int = 0

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CDNSecurityTimelinePoint:
        return cls(**{k: data.get(k, f.default) for k, f in cls.__dataclass_fields__.items()})


@dataclass
class CDNJa4Row:
    ja4: str = ""
    requests: int = 0
    user_agent_sample: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CDNJa4Row:
        return cls(**{k: data.get(k, f.default) for k, f in cls.__dataclass_fields__.items()})


@dataclass
class CDNTopJa4Response:
    zone_uuid: str = ""
    domain: str = ""
    period_minutes: int = 0
    data: list[CDNJa4Row] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CDNTopJa4Response:
        return cls(
            zone_uuid=data.get("zone_uuid", ""),
            domain=data.get("domain", ""),
            period_minutes=data.get("period_minutes", 0),
            data=[CDNJa4Row.from_dict(r) for r in data.get("data", [])],
        )


@dataclass
class CDNOrigin:
    uuid: str = ""
    name: str = ""
    address: str = ""
    port: int = 0
    protocol: str = ""
    weight: int = 0
    priority: int = 0
    is_backup: bool = False
    health_check_enabled: bool = False
    health_check_path: str = ""
    health_check_type: str = "tcp"
    """"tcp" or "http". The path, method and expected status only apply to "http"."""
    health_check_method: str = "GET"
    health_check_expected_status: str = "2xx 3xx"
    health_check_interval: int = 10
    health_check_threshold: int = 3
    health_status: str = ""
    """healthy, unhealthy or unknown. "unknown" also when no origin of the zone has its check on (not checked):
    the nodes check every origin of a zone once one has it on."""
    health_detail: str | None = None
    """Why the origin is down."""
    health_changed_at: str | None = None
    """ISO 8601 UTC time of the last health status change."""
    verify_ssl: bool = False
    host_header: str = ""
    base_path: str = ""
    enabled: bool = True
    object_storage_bucket_uuid: str | None = None
    """Set when the origin serves a CubePath Object Storage bucket."""
    created_at: str = ""
    updated_at: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CDNOrigin:
        return cls(**{k: data.get(k, f.default) for k, f in cls.__dataclass_fields__.items()})


@dataclass
class CDNRule:
    uuid: str = ""
    name: str = ""
    rule_type: str = ""
    priority: int = 0
    match_conditions: Any = None
    action_config: Any = None
    enabled: bool = True
    expires_at: str = ""
    created_at: str = ""
    updated_at: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CDNRule:
        return cls(**{k: data.get(k, f.default) for k, f in cls.__dataclass_fields__.items()})


@dataclass
class CDNZone:
    uuid: str = ""
    name: str = ""
    domain: str = ""
    custom_domain: str = ""
    status: str = ""
    plan_name: str = ""
    ssl_type: str = ""
    project_id: str = ""
    origins: list[CDNOrigin] = field(default_factory=list)
    rules: list[CDNRule] = field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""
    token_auth_enabled: bool = False
    token_auth_ip_binding: bool = False
    token_auth_secret: str | None = None
    """Only returned by the update that first enabled Token Auth."""
    cors_enabled: bool = False
    cors_allow_origins: str | None = None
    cache_limits: CDNCacheLimits | None = None
    """Only in the zone detail. Read only."""
    bot_protection: CDNBotProtection | None = None
    security: CDNSecurity | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CDNZone:
        return cls(
            uuid=data.get("uuid", ""),
            name=data.get("name", ""),
            domain=data.get("domain", ""),
            custom_domain=data.get("custom_domain", ""),
            status=data.get("status", ""),
            plan_name=data.get("plan_name", ""),
            ssl_type=data.get("ssl_type", ""),
            project_id=data.get("project_id", ""),
            origins=[CDNOrigin.from_dict(o) for o in data.get("origins", [])],
            rules=[CDNRule.from_dict(r) for r in data.get("rules", [])],
            created_at=data.get("created_at", ""),
            updated_at=data.get("updated_at", ""),
            token_auth_enabled=data.get("token_auth_enabled", False),
            token_auth_ip_binding=data.get("token_auth_ip_binding", False),
            token_auth_secret=data.get("token_auth_secret"),
            cors_enabled=data.get("cors_enabled", False),
            cors_allow_origins=data.get("cors_allow_origins"),
            cache_limits=CDNCacheLimits.from_dict(data["cache_limits"]) if data.get("cache_limits") else None,
            bot_protection=CDNBotProtection.from_dict(data["bot_protection"]) if data.get("bot_protection") else None,
            security=CDNSecurity.from_dict(data["security"]) if data.get("security") else None,
        )


@dataclass
class CDNPlan:
    uuid: str = ""
    name: str = ""
    description: str = ""
    price_per_gb: str = ""
    base_price_per_hour: str = ""
    max_zones: int = 0
    max_origins_per_zone: int = 0
    max_rules_per_zone: int = 0
    custom_ssl_allowed: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CDNPlan:
        return cls(**{k: data.get(k, f.default) for k, f in cls.__dataclass_fields__.items()})


@dataclass
class CDNMetricsParams:
    """Window and filters of the metrics endpoints; each endpoint ignores the ones it does not take."""

    minutes: int | None = None
    """Window looking back, default 60."""
    interval_seconds: int | None = None
    """Bucket size of the time series."""
    group_by: str = ""
    """bandwidth only: time (default) or region."""
    limit: int | None = None
    """top-* and file-extensions endpoints: number of rows, default 20 (waf/events: 50)."""
    min_score: int | None = None
    """waf/events only: lowest score of the events returned, default 0."""
    country: str = ""
    asn: str = ""
    status_range: str = ""
    status: str = ""
    cache_status: str = ""
    device_type: str = ""
    path_prefix: str = ""

    def to_params(self) -> dict[str, Any]:
        d: dict[str, Any] = {}
        if self.minutes is not None:
            d["minutes"] = self.minutes
        if self.interval_seconds is not None:
            d["interval_seconds"] = self.interval_seconds
        if self.group_by:
            d["group_by"] = self.group_by
        if self.limit is not None:
            d["limit"] = self.limit
        if self.min_score is not None:
            d["min_score"] = self.min_score
        for k in ("country", "asn", "status_range", "status", "cache_status", "device_type", "path_prefix"):
            v = getattr(self, k)
            if v:
                d[k] = v
        return d


# ── Requests ─────────────────────────────────────────────────────


@dataclass
class CreateCDNZoneRequest:
    name: str
    plan_name: str
    custom_domain: str = ""
    project_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"name": self.name, "plan_name": self.plan_name}
        if self.custom_domain:
            d["custom_domain"] = self.custom_domain
        if self.project_id:
            d["project_id"] = self.project_id
        return d


@dataclass
class UpdateCDNZoneRequest:
    name: str = ""
    custom_domain: str = ""
    ssl_type: str = ""
    certificate_uuid: str = ""
    token_auth_enabled: bool | None = None
    """Require signed URLs. The first activation generates the secret and returns it in the zone."""
    token_auth_ip_binding: bool | None = None
    """Bind signed URLs to the client IP."""
    cors_enabled: bool | None = None
    cors_allow_origins: str | None = None
    """"*" or a comma-separated list of origins."""
    bot_protection: CDNBotProtectionUpdate | None = None
    """Bot protection mode (off, log, challenge, block) and AI crawlers (allow, block)."""
    security: CDNSecurityUpdate | None = None
    """Security level (off, low, medium, high)."""

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {}
        if self.bot_protection is not None:
            d["bot_protection"] = self.bot_protection.to_dict()
        if self.security is not None:
            d["security"] = self.security.to_dict()
        if self.name:
            d["name"] = self.name
        if self.custom_domain:
            d["custom_domain"] = self.custom_domain
        if self.ssl_type:
            d["ssl_type"] = self.ssl_type
        if self.certificate_uuid:
            d["certificate_uuid"] = self.certificate_uuid
        for k in ("token_auth_enabled", "token_auth_ip_binding", "cors_enabled", "cors_allow_origins"):
            v = getattr(self, k)
            if v is not None:
                d[k] = v
        return d


@dataclass
class CreateCDNOriginRequest:
    name: str
    weight: int
    priority: int
    is_backup: bool = False
    health_check_enabled: bool = False
    health_check_path: str = ""
    """Only used when health_check_type is "http" (the API defaults it to "/")."""
    health_check_type: str = ""
    """"tcp" (default) or "http". The health check fields below are omitted when unset so the API
    defaults apply."""
    health_check_method: str = ""
    """"GET" (default) or "HEAD"."""
    health_check_expected_status: str = ""
    """1 to 8 statuses or classes separated by spaces, such as "200" or "2xx 3xx" (default)."""
    health_check_interval: int | None = None
    """Seconds, 5 to 300 (default 10)."""
    health_check_threshold: int | None = None
    """Checks that flip the status, 1 to 10 (default 3)."""
    verify_ssl: bool = False
    enabled: bool = True
    origin_url: str = ""
    address: str = ""
    port: int | None = None
    protocol: str = ""
    host_header: str = ""
    base_path: str = ""
    object_storage_bucket_uuid: str = ""
    """Serve a CubePath Object Storage bucket. The API then sets every connection field itself,
    so only name, weight, priority and is_backup are sent next to it."""

    def to_dict(self) -> dict[str, Any]:
        if self.object_storage_bucket_uuid:
            return {
                "name": self.name,
                "object_storage_bucket_uuid": self.object_storage_bucket_uuid,
                "weight": self.weight,
                "priority": self.priority,
                "is_backup": self.is_backup,
            }
        d: dict[str, Any] = {
            "name": self.name,
            "weight": self.weight,
            "priority": self.priority,
            "is_backup": self.is_backup,
            "health_check_enabled": self.health_check_enabled,
            "verify_ssl": self.verify_ssl,
            "enabled": self.enabled,
        }
        if self.origin_url:
            d["origin_url"] = self.origin_url
        if self.address:
            d["address"] = self.address
        if self.port is not None:
            d["port"] = self.port
        if self.protocol:
            d["protocol"] = self.protocol
        if self.health_check_path:
            d["health_check_path"] = self.health_check_path
        if self.health_check_type:
            d["health_check_type"] = self.health_check_type
        if self.health_check_method:
            d["health_check_method"] = self.health_check_method
        if self.health_check_expected_status:
            d["health_check_expected_status"] = self.health_check_expected_status
        if self.health_check_interval is not None:
            d["health_check_interval"] = self.health_check_interval
        if self.health_check_threshold is not None:
            d["health_check_threshold"] = self.health_check_threshold
        if self.host_header:
            d["host_header"] = self.host_header
        if self.base_path:
            d["base_path"] = self.base_path
        return d


@dataclass
class UpdateCDNOriginRequest:
    name: str = ""
    address: str = ""
    port: int | None = None
    protocol: str = ""
    weight: int | None = None
    priority: int | None = None
    host_header: str = ""
    base_path: str = ""
    health_check_enabled: bool | None = None
    health_check_path: str = ""
    health_check_type: str = ""
    health_check_method: str = ""
    health_check_expected_status: str = ""
    health_check_interval: int | None = None
    health_check_threshold: int | None = None
    verify_ssl: bool | None = None
    enabled: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {}
        if self.name:
            d["name"] = self.name
        if self.address:
            d["address"] = self.address
        if self.port is not None:
            d["port"] = self.port
        if self.protocol:
            d["protocol"] = self.protocol
        if self.weight is not None:
            d["weight"] = self.weight
        if self.priority is not None:
            d["priority"] = self.priority
        if self.host_header:
            d["host_header"] = self.host_header
        if self.base_path:
            d["base_path"] = self.base_path
        if self.health_check_enabled is not None:
            d["health_check_enabled"] = self.health_check_enabled
        if self.health_check_path:
            d["health_check_path"] = self.health_check_path
        if self.health_check_type:
            d["health_check_type"] = self.health_check_type
        if self.health_check_method:
            d["health_check_method"] = self.health_check_method
        if self.health_check_expected_status:
            d["health_check_expected_status"] = self.health_check_expected_status
        if self.health_check_interval is not None:
            d["health_check_interval"] = self.health_check_interval
        if self.health_check_threshold is not None:
            d["health_check_threshold"] = self.health_check_threshold
        if self.verify_ssl is not None:
            d["verify_ssl"] = self.verify_ssl
        if self.enabled is not None:
            d["enabled"] = self.enabled
        return d


@dataclass
class CreateCDNRuleRequest:
    name: str
    rule_type: str
    priority: int
    action_config: Any
    match_conditions: Any = None
    enabled: bool = True

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "name": self.name,
            "rule_type": self.rule_type,
            "priority": self.priority,
            "action_config": self.action_config,
            "enabled": self.enabled,
        }
        if self.match_conditions is not None:
            d["match_conditions"] = self.match_conditions
        return d


@dataclass
class UpdateCDNRuleRequest:
    name: str = ""
    priority: int | None = None
    match_conditions: Any = None
    action_config: Any = None
    enabled: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {}
        if self.name:
            d["name"] = self.name
        if self.priority is not None:
            d["priority"] = self.priority
        if self.match_conditions is not None:
            d["match_conditions"] = self.match_conditions
        if self.action_config is not None:
            d["action_config"] = self.action_config
        if self.enabled is not None:
            d["enabled"] = self.enabled
        return d


# ── Cache purge and Token Auth ───────────────────────────────────


@dataclass
class CDNPurge:
    """A queued purge, or the equivalent one already running."""

    detail: str = ""
    purge_uuid: str = ""
    status: str = ""
    """pending, in_progress, completed, partial, failed or expired."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CDNPurge:
        return cls(**{k: data.get(k, f.default) for k, f in cls.__dataclass_fields__.items()})


@dataclass
class CDNPurgePop:
    pop: str = ""
    expected: int = 0
    completed: int = 0
    failed: int = 0

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CDNPurgePop:
        return cls(**{k: data.get(k, f.default) for k, f in cls.__dataclass_fields__.items()})


@dataclass
class CDNPurgeStatus:
    purge_uuid: str = ""
    scope: str = ""
    """everything or paths."""
    paths: list[str] = field(default_factory=list)
    status: str = ""
    requested_at: str | None = None
    completed_at: str | None = None
    nodes_expected: int = 0
    nodes_completed: int = 0
    nodes_failed: int = 0
    pops: list[CDNPurgePop] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CDNPurgeStatus:
        nodes = data.get("nodes") or {}
        return cls(
            purge_uuid=data.get("purge_uuid", ""),
            scope=data.get("scope", ""),
            paths=data.get("paths") or [],
            status=data.get("status", ""),
            requested_at=data.get("requested_at"),
            completed_at=data.get("completed_at"),
            nodes_expected=nodes.get("expected", 0),
            nodes_completed=nodes.get("completed", 0),
            nodes_failed=nodes.get("failed", 0),
            pops=[CDNPurgePop.from_dict(p) for p in data.get("pops", [])],
        )


@dataclass
class CDNSignedURL:
    signed_url: str = ""
    token: str = ""
    expires: int = 0
    """Unix timestamp."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CDNSignedURL:
        return cls(**{k: data.get(k, f.default) for k, f in cls.__dataclass_fields__.items()})
