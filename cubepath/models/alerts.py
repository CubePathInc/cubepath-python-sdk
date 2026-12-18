from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

__all__ = [
    "NOTIFICATOR_TYPES",
    "Notificator",
    "NotificatorTypeInfo",
    "NotificatorSecretRotation",
    "CreateNotificatorRequest",
    "UpdateNotificatorRequest",
    "AlertActionRequest",
    "AlertAction",
    "AlertSummary",
    "Alert",
    "CreateAlertRequest",
    "UpdateAlertRequest",
    "AlertHistoryEntry",
    "AlertCatalog",
    "AlertCatalogTarget",
    "AlertCatalogSignal",
]


def _simple(cls: Any, data: dict[str, Any] | None) -> Any:
    data = data or {}
    return cls(
        **{
            k: data.get(k, f.default_factory() if callable(f.default_factory) else f.default)
            for k, f in cls.__dataclass_fields__.items()
        }
    )


# ── Notification channels ────────────────────────────────────────

NOTIFICATOR_TYPES = (
    "email",
    "slack",
    "discord",
    "pagerduty",
    "squadcast",
    "betterstack",
    "signed_webhook",
    "teams",
    "telegram",
)
"""Channel types at the time of writing. The API may add more: ``AlertService.list_notificator_types()`` returns the
current list, and ``type`` accepts any text."""


@dataclass
class Notificator:
    id: str = ""
    name: str = ""
    type: str = ""
    """One of NOTIFICATOR_TYPES (email, slack, discord, pagerduty, squadcast, betterstack, signed_webhook, teams,
    telegram), or a type the API added later."""
    config: dict[str, Any] = field(default_factory=dict)
    """Public settings as saved. Secret settings (webhook URLs, routing keys, bot tokens) are masked in every
    response; send the mask back, or leave the setting out, to keep the stored value."""
    enabled: bool = True
    created_at: str = ""
    updated_at: str = ""
    signing_secret: str | None = field(default=None, repr=False)
    """Only on a new signed_webhook channel: its signing secret, shown once. Store it then."""
    warnings: list[str] = field(default_factory=list)
    """Advice about what was saved, for example a Teams URL outside Microsoft domains."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Notificator:
        result: Notificator = _simple(cls, data)
        return result


@dataclass
class CreateNotificatorRequest:
    name: str
    type: str
    """One of NOTIFICATOR_TYPES."""
    config: dict[str, Any] = field(default_factory=dict)
    """One flat dict of text settings; the API stores the secret ones encrypted.

    - slack, discord, squadcast, betterstack, teams: ``{"webhook_url": "https://..."}``
    - pagerduty: ``{"routing_key": "<32 characters>", "region": "us" | "eu"}``
    - signed_webhook: ``{"webhook_url": "https://..."}`` and optionally ``auth_token``; the signing secret is created
      by the API and returned once in ``Notificator.signing_secret``
    - telegram: ``{"bot_token": "...", "chat_id": "..."}``
    - email needs none (the account email is used)

    pagerduty, squadcast, betterstack and signed_webhook also take ``severity`` (auto, critical, error, warning,
    info) and all but slack, discord and email take ``lang`` (en or es). ``AlertService.list_notificator_types()``
    gives the exact settings of each type."""
    enabled: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "type": self.type, "config": self.config, "enabled": self.enabled}


@dataclass
class UpdateNotificatorRequest:
    name: str | None = None
    config: dict[str, Any] | None = None
    """Only what you send changes: a secret you leave out, or send masked, keeps its value."""
    enabled: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {}
        if self.name is not None:
            d["name"] = self.name
        if self.config is not None:
            d["config"] = self.config
        if self.enabled is not None:
            d["enabled"] = self.enabled
        return d


@dataclass
class NotificatorTypeInfo:
    """A type of notification channel, from ``GET /triggers/notificators/types``."""

    id: str = ""
    label: dict[str, str] = field(default_factory=dict)
    group: str = ""
    """messaging, oncall or generic."""
    fields: list[dict[str, Any]] = field(default_factory=list)
    """Settings: name, secret, required, kind, enum, default, min_len, max_len, pattern, help, generated."""
    supports_resolve: bool = False
    """True when a recovery closes the incident at the provider."""
    supports_events: bool = False
    needs_plan: bool = False
    test: dict[str, Any] = field(default_factory=dict)
    """steps (2 when the test opens and then closes an incident) and may_notify_oncall."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> NotificatorTypeInfo:
        result: NotificatorTypeInfo = _simple(cls, data)
        return result


@dataclass
class NotificatorSecretRotation:
    """Answer of ``AlertService.rotate_notificator_secret``. The new secret is shown only here."""

    id: str = ""
    type: str = ""
    config: dict[str, Any] = field(default_factory=dict)
    signing_secret: str = field(default="", repr=False)
    """The previous secret keeps working for 24 hours."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> NotificatorSecretRotation:
        result: NotificatorSecretRotation = _simple(cls, data)
        return result


# ── Alerts ───────────────────────────────────────────────────────


@dataclass
class AlertActionRequest:
    action_type: str
    """notify (needs notificator_id), destroy_vps or create_vps (needs config)."""
    notificator_id: str | None = None
    config: dict[str, Any] | None = None
    """For create_vps: name, template_name, plan_name and location_name."""
    order: int = 0
    enabled: bool = True

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"action_type": self.action_type, "order": self.order, "enabled": self.enabled}
        if self.notificator_id is not None:
            d["notificator_id"] = self.notificator_id
        if self.config is not None:
            d["config"] = self.config
        return d


@dataclass
class AlertAction:
    id: str = ""
    action_type: str = ""
    notificator_id: str | None = None
    config: dict[str, Any] | None = None
    order: int = 0
    enabled: bool = True
    created_at: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AlertAction:
        result: AlertAction = _simple(cls, data)
        return result


@dataclass
class AlertSummary:
    id: str = ""
    project_id: int = 0
    name: str = ""
    description: str | None = None
    target_type: str = ""
    """Kind of resource watched: a ``type`` of the alert catalog (``AlertService.catalog()``)."""
    target_id: str = ""
    target_name: str | None = None
    """Name of the watched resource, when it has one."""
    metric_type: str = ""
    """Signal watched: a ``key`` of the alert catalog for the target type."""
    rule_kind: str = "threshold"
    """``threshold`` (a limit the customer chose) or ``state`` (a resource in a bad state)."""
    operator: str = ""
    """gt, lt, gte, lte or eq. A state alert reads ``eq``."""
    threshold: float = 0.0
    """A state alert reads 1."""
    status: str = ""
    """enabled, disabled, triggered or resolved."""
    actions_count: int = 0
    created_at: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AlertSummary:
        result: AlertSummary = _simple(cls, data)
        return result


@dataclass
class Alert:
    id: str = ""
    project_id: int = 0
    name: str = ""
    description: str | None = None
    target_type: str = ""
    target_id: str = ""
    target_name: str | None = None
    metric_type: str = ""
    rule_kind: str = "threshold"
    operator: str = ""
    threshold: float = 0.0
    duration_seconds: int = 0
    cooldown_seconds: int = 0
    status: str = ""
    state: str = "ok"
    """ok, firing, no_data or disabled."""
    last_triggered_at: str | None = None
    last_resolved_at: str | None = None
    created_at: str = ""
    updated_at: str = ""
    actions: list[AlertAction] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Alert:
        result: Alert = _simple(cls, data)
        result.actions = [AlertAction.from_dict(a) for a in data.get("actions", [])]
        return result


@dataclass
class CreateAlertRequest:
    project_id: int
    name: str
    target_type: str
    """Kind of resource to watch: a ``type`` of the alert catalog (``AlertService.catalog()``)."""
    target_id: str
    """VPS id, or the uuid of the other resources: the catalog says which id each target takes."""
    metric_type: str
    """Signal to watch: a ``key`` of the alert catalog for the target type."""
    operator: str | None = None
    """gt, lt, gte, lte or eq. Required for a threshold signal; leave it out for a state signal."""
    threshold: float | None = None
    """Required for a threshold signal, within the range in the catalog; leave it out for a state signal."""
    actions: list[AlertActionRequest] = field(default_factory=list)
    """1 to 10 actions; the API refuses an empty list."""
    description: str | None = None
    duration_seconds: int = 300
    """How long the condition must hold before the alert fires."""
    cooldown_seconds: int = 600

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "project_id": self.project_id,
            "name": self.name,
            "target_type": self.target_type,
            "target_id": self.target_id,
            "metric_type": self.metric_type,
            "duration_seconds": self.duration_seconds,
            "cooldown_seconds": self.cooldown_seconds,
            "actions": [a.to_dict() for a in self.actions],
        }
        if self.operator is not None:
            d["operator"] = self.operator
        if self.threshold is not None:
            d["threshold"] = self.threshold
        if self.description is not None:
            d["description"] = self.description
        return d


@dataclass
class UpdateAlertRequest:
    name: str | None = None
    description: str | None = None
    target_type: str | None = None
    target_id: str | None = None
    metric_type: str | None = None
    operator: str | None = None
    threshold: float | None = None
    duration_seconds: int | None = None
    cooldown_seconds: int | None = None
    status: str | None = None
    """enabled or disabled."""
    actions: list[AlertActionRequest] | None = None
    """Replaces every action when set."""

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {}
        for k in self.__dataclass_fields__:
            v = getattr(self, k)
            if v is None:
                continue
            d[k] = [a.to_dict() for a in v] if k == "actions" else v
        return d


@dataclass
class AlertHistoryEntry:
    id: str = ""
    trigger_id: str = ""
    event_type: str = ""
    metric_value: float | None = None
    details: dict[str, Any] | None = None
    created_at: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AlertHistoryEntry:
        result: AlertHistoryEntry = _simple(cls, data)
        return result


# ── Alert catalog ────────────────────────────────────────────────


@dataclass
class AlertCatalogSignal:
    key: str = ""
    """Value of ``metric_type``."""
    kind: str = "threshold"
    """``threshold`` or ``state``."""
    unit: str = ""
    range: list[float] = field(default_factory=list)
    """Lowest and highest threshold accepted."""
    range_min_exclusive: bool = False
    operators: list[str] = field(default_factory=list)
    defaults: dict[str, Any] = field(default_factory=dict)
    """Values a form starts with; ``threshold`` is None when the customer has to choose one."""
    hysteresis: float = 0.0
    monthly: bool = False
    suggested: bool = False
    suggest_order: int | None = None
    fixed: dict[str, Any] | None = None
    """Only on a state signal: the condition it always has (``operator`` and ``threshold``)."""
    engines: list[str] | None = None
    """Only on a managed database signal that does not apply to every engine."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AlertCatalogSignal:
        result: AlertCatalogSignal = _simple(cls, data)
        return result


@dataclass
class AlertCatalogTarget:
    type: str = ""
    """Value of ``target_type``."""
    id_kind: str = ""
    """Which id ``target_id`` takes, for example ``vps_id`` or ``kubernetes_cluster_uuid``."""
    signals: list[AlertCatalogSignal] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AlertCatalogTarget:
        result: AlertCatalogTarget = _simple(cls, data)
        result.signals = [AlertCatalogSignal.from_dict(sg) for sg in data.get("signals", [])]
        return result


@dataclass
class AlertCatalog:
    version: int = 0
    targets: list[AlertCatalogTarget] = field(default_factory=list)
    limits: dict[str, list[int]] = field(default_factory=dict)
    """Lowest and highest value of duration_seconds, cooldown_seconds and renotify_seconds."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AlertCatalog:
        result: AlertCatalog = _simple(cls, data)
        result.targets = [AlertCatalogTarget.from_dict(t) for t in data.get("targets", [])]
        return result
