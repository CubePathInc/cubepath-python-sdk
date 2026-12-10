from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

__all__ = [
    "SPOT_EVENT_INTERRUPTION_NOTICE",
    "SPOT_EVENT_INTERRUPTED",
    "SPOT_EVENT_INTERRUPTION_RISK",
    "SPOT_EVENT_INTERRUPTION_CANCELLED",
    "SpotKubernetes",
    "SpotInterruptionNotice",
    "VPSSpot",
    "SpotInterruption",
    "SpotInterruptionPage",
    "SpotCapacityPlan",
    "SpotCapacity",
    "SpotEventRule",
    "CreateSpotEventRuleRequest",
    "UpdateSpotEventRuleRequest",
    "SpotEvent",
]

SPOT_EVENT_INTERRUPTION_NOTICE = "vps.spot.interruption_notice"
"""The server will be deleted at action_at."""
SPOT_EVENT_INTERRUPTED = "vps.spot.interrupted"
"""The server is gone."""
SPOT_EVENT_INTERRUPTION_RISK = "vps.spot.interruption_risk"
"""The server runs on a host under memory pressure; a notice may follow."""
SPOT_EVENT_INTERRUPTION_CANCELLED = "vps.spot.interruption_cancelled"
"""A notice that will not be carried out."""


@dataclass
class SpotKubernetes:
    """Set when the server is a worker of a managed Kubernetes cluster."""

    cluster_uuid: str = ""
    pool_uuid: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SpotKubernetes:
        return cls(cluster_uuid=data.get("cluster_uuid", ""), pool_uuid=data.get("pool_uuid", ""))


@dataclass
class SpotInterruptionNotice:
    """An open interruption of a spot server: it is deleted at action_at, and powered off at
    hard_stop_at at the latest. Times are ISO 8601 UTC."""

    id: str = ""
    action: str = ""
    """Always "delete"."""
    notice_at: str = ""
    action_at: str = ""
    hard_stop_at: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SpotInterruptionNotice:
        return cls(**{k: data.get(k, f.default) for k, f in cls.__dataclass_fields__.items()})


@dataclass
class VPSSpot:
    """The spot block of a server; the server's `spot` is None when its plan is not a spot plan."""

    interruption: SpotInterruptionNotice | None = None
    """The open notice, None when there is none."""
    interruption_risk: str = "normal"
    """"normal" or "elevated" (the host is under pressure and a notice may follow)."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> VPSSpot:
        return cls(
            interruption=SpotInterruptionNotice.from_dict(data["interruption"]) if data.get("interruption") else None,
            interruption_risk=data.get("interruption_risk") or "normal",
        )


@dataclass
class SpotInterruption:
    id: str = ""
    vps_id: int = 0
    vps_name: str = ""
    plan_name: str = ""
    location: str = ""
    project_id: int = 0
    kubernetes: SpotKubernetes | None = None
    action: str = ""
    state: str = ""
    """notified, completed, completed_by_customer or cancelled."""
    notice_at: str = ""
    action_at: str = ""
    hard_stop_at: str = ""
    completed_at: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SpotInterruption:
        return cls(
            id=data.get("id", ""),
            vps_id=data.get("vps_id", 0),
            vps_name=data.get("vps_name", ""),
            plan_name=data.get("plan_name", ""),
            location=data.get("location", ""),
            project_id=data.get("project_id") or 0,
            kubernetes=SpotKubernetes.from_dict(data["kubernetes"]) if data.get("kubernetes") else None,
            action=data.get("action", ""),
            state=data.get("state", ""),
            notice_at=data.get("notice_at", ""),
            action_at=data.get("action_at", ""),
            hard_stop_at=data.get("hard_stop_at", ""),
            completed_at=data.get("completed_at"),
        )


@dataclass
class SpotInterruptionPage:
    interruptions: list[SpotInterruption] = field(default_factory=list)
    next_before: str | None = None
    """Pass as `before` to get the next, older page; None on the last one."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SpotInterruptionPage:
        return cls(
            interruptions=[SpotInterruption.from_dict(i) for i in data.get("interruptions") or []],
            next_before=data.get("next_before"),
        )


@dataclass
class SpotCapacityPlan:
    plan_name: str = ""
    location: str = ""
    available: bool = False
    interruptions_30d: int = 0
    instance_months_30d: float = 0.0
    interruption_rate_30d: float = 0.0
    interruption_band: str = ""
    """<5%, 5-10%, 10-15%, 15-20% or >20%."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SpotCapacityPlan:
        return cls(**{k: data.get(k, f.default) for k, f in cls.__dataclass_fields__.items()})


@dataclass
class SpotCapacity:
    """Availability and recent interruption rate of the spot plans (platform-wide, cached 5 minutes)."""

    generated_at: str = ""
    window_days: int = 30
    plans: list[SpotCapacityPlan] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SpotCapacity:
        return cls(
            generated_at=data.get("generated_at", ""),
            window_days=data.get("window_days", 30),
            plans=[SpotCapacityPlan.from_dict(p) for p in data.get("plans") or []],
        )


@dataclass
class SpotEventRule:
    """Sends spot events to a webhook destination (the same destinations as Object Storage events)."""

    uuid: str = ""
    name: str = ""
    destination_uuid: str = ""
    destination_name: str = ""
    events: list[str] = field(default_factory=list)
    project_id: int | None = None
    """None: every project of the organization."""
    enabled: bool = True
    created_at: str | None = None
    updated_at: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SpotEventRule:
        return cls(
            uuid=data.get("uuid", ""),
            name=data.get("name", ""),
            destination_uuid=data.get("destination_uuid", ""),
            destination_name=data.get("destination_name", ""),
            events=list(data.get("events") or []),
            project_id=data.get("project_id"),
            enabled=data.get("enabled", True),
            created_at=data.get("created_at"),
            updated_at=data.get("updated_at"),
        )


@dataclass
class CreateSpotEventRuleRequest:
    name: str
    destination_uuid: str
    events: list[str]
    """One or more of the SPOT_EVENT_* types."""
    project_id: int | None = None
    """None: every project of the organization."""
    enabled: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "destination_uuid": self.destination_uuid,
            "events": list(self.events),
            "project_id": self.project_id,
            "enabled": self.enabled,
        }


@dataclass
class UpdateSpotEventRuleRequest:
    """The destination and the project cannot change: delete the rule and create another."""

    name: str | None = None
    events: list[str] | None = None
    enabled: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        return {k: v for k, v in self.__dict__.items() if v is not None}


@dataclass
class SpotEvent:
    """Body of a spot webhook delivery. Verify the signature first with
    verify_storage_event_signature (same headers and secret as Object Storage events), then parse.

    `interruption` is set for every type but vps.spot.interruption_risk, which carries `risk`
    ({"level": "elevated", "since": "<iso>"}) instead."""

    id: str = ""
    type: str = ""
    created_at: str = ""
    vps_id: int = 0
    vps_name: str = ""
    project_id: int = 0
    plan_name: str = ""
    location: str = ""
    kubernetes: SpotKubernetes | None = None
    interruption: SpotInterruption | None = None
    risk: dict[str, Any] | None = None
    delivery: dict[str, Any] | None = None
    """The delivery block ({"id": "dlv_...", "attempt": N}); redeliveries repeat `id` and raise `attempt`."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SpotEvent:
        d = data.get("data") or {}
        return cls(
            id=data.get("id", ""),
            type=data.get("type", ""),
            created_at=data.get("created_at", ""),
            vps_id=d.get("vps_id", 0),
            vps_name=d.get("vps_name", ""),
            project_id=d.get("project_id") or 0,
            plan_name=d.get("plan_name", ""),
            location=d.get("location", ""),
            kubernetes=SpotKubernetes.from_dict(d["kubernetes"]) if d.get("kubernetes") else None,
            interruption=_event_interruption(d),
            risk=d.get("risk"),
            delivery=data.get("delivery"),
        )


def _event_interruption(d: dict[str, Any]) -> SpotInterruption | None:
    inter = d.get("interruption")
    if not inter:
        return None
    return SpotInterruption.from_dict(
        {
            **inter,
            "vps_id": d.get("vps_id", 0),
            "vps_name": d.get("vps_name", ""),
            "plan_name": d.get("plan_name", ""),
            "location": d.get("location", ""),
            "project_id": d.get("project_id") or 0,
            "kubernetes": d.get("kubernetes"),
        }
    )
