from __future__ import annotations

import builtins
from typing import TYPE_CHECKING, Any

from cubepath.baremetal_ref import baremetal_target
from cubepath.models.alerts import (
    Alert,
    AlertCatalog,
    AlertHistoryEntry,
    AlertSummary,
    CreateAlertRequest,
    CreateNotificatorRequest,
    Notificator,
    NotificatorSecretRotation,
    NotificatorTypeInfo,
    UpdateAlertRequest,
    UpdateNotificatorRequest,
)

if TYPE_CHECKING:
    from cubepath.client import CubePathClient


class AlertService:
    """Cloud Alerts: alerts on a signal of a resource and the notification channels they notify."""

    def __init__(self, client: CubePathClient) -> None:
        self._client = client

    # ── Notification channels ────────────────────────────────────

    def list_notificators(self) -> list[Notificator]:
        data: list[dict[str, Any]] = self._client.get("/triggers/notificators/")
        return [Notificator.from_dict(n) for n in data]

    def get_notificator(self, notificator_id: str) -> Notificator:
        data: dict[str, Any] = self._client.get(f"/triggers/notificators/{notificator_id}")
        return Notificator.from_dict(data)

    def create_notificator(self, req: CreateNotificatorRequest) -> Notificator:
        data: dict[str, Any] = self._client.post("/triggers/notificators/", json=req.to_dict())
        return Notificator.from_dict(data)

    def update_notificator(self, notificator_id: str, req: UpdateNotificatorRequest) -> Notificator:
        data: dict[str, Any] = self._client.put(f"/triggers/notificators/{notificator_id}", json=req.to_dict())
        return Notificator.from_dict(data)

    def delete_notificator(self, notificator_id: str) -> None:
        """Fails while an alert still uses the channel, or while a channel of an on-call tool has an open incident."""
        self._client.delete(f"/triggers/notificators/{notificator_id}")

    def list_notificator_types(self) -> list[NotificatorTypeInfo]:
        """The channel types and the settings of each one."""
        data: dict[str, Any] = self._client.get("/triggers/notificators/types")
        return [NotificatorTypeInfo.from_dict(t) for t in data.get("types", [])]

    def rotate_notificator_secret(self, notificator_id: str) -> NotificatorSecretRotation:
        """New signing secret of a signed_webhook channel. It is returned once; the previous one works for 24 hours."""
        data: dict[str, Any] = self._client.post(f"/triggers/notificators/{notificator_id}/rotate-secret")
        return NotificatorSecretRotation.from_dict(data)

    # ── Alerts ───────────────────────────────────────────────────

    def catalog(self) -> AlertCatalog:
        """What can be watched: target types, their signals, units, ranges and defaults (same for every account)."""
        data: dict[str, Any] = self._client.get("/triggers/catalog")
        return AlertCatalog.from_dict(data)

    def list(self, *, project_id: int | None = None, status: str | None = None) -> list[AlertSummary]:
        params: dict[str, Any] = {}
        if project_id is not None:
            params["project_id"] = project_id
        if status:
            params["status"] = status
        data: list[dict[str, Any]] = self._client.get("/triggers/", params=params or None)
        return [AlertSummary.from_dict(a) for a in data]

    def get(self, alert_id: str) -> Alert:
        data: dict[str, Any] = self._client.get(f"/triggers/{alert_id}")
        return Alert.from_dict(data)

    def create(self, req: CreateAlertRequest) -> Alert:
        body = req.to_dict()
        body["target_id"] = baremetal_target(req.target_type, req.target_id)
        data: dict[str, Any] = self._client.post("/triggers/", json=body)
        return Alert.from_dict(data)

    def update(self, alert_id: str, req: UpdateAlertRequest) -> Alert:
        body = req.to_dict()
        if req.target_id is not None:
            body["target_id"] = baremetal_target(req.target_type, req.target_id)
        data: dict[str, Any] = self._client.put(f"/triggers/{alert_id}", json=body)
        return Alert.from_dict(data)

    def delete(self, alert_id: str) -> None:
        self._client.delete(f"/triggers/{alert_id}")

    def history(self, alert_id: str, limit: int = 50) -> builtins.list[AlertHistoryEntry]:
        """Latest events of an alert (fired, resolved...), at most 200."""
        data: list[dict[str, Any]] = self._client.get(f"/triggers/{alert_id}/history", params={"limit": limit})
        return [AlertHistoryEntry.from_dict(h) for h in data]
