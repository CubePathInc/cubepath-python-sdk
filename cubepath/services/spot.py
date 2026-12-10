from __future__ import annotations

from typing import TYPE_CHECKING, Any

from cubepath.models.spot import (
    CreateSpotEventRuleRequest,
    SpotCapacity,
    SpotEventRule,
    SpotInterruptionPage,
    UpdateSpotEventRuleRequest,
)

if TYPE_CHECKING:
    from cubepath.client import CubePathClient


def _interruption_params(state: str | None, limit: int, before: str | None, since: str | None = None) -> dict[str, Any]:
    params: dict[str, Any] = {"limit": limit}
    if state:
        params["state"] = state
    if since:
        params["since"] = since
    if before:
        params["before"] = before
    return params


class SpotService:
    """Spot instances of the organization: interruption history, capacity and webhook rules.

    The webhook destinations are the ones of ``client.object_storage`` (``create_event_destination``
    and friends); a rule here sends spot events to one of them. Verify every delivery with
    ``verify_storage_event_signature``.
    """

    def __init__(self, client: CubePathClient) -> None:
        self._client = client

    def list_interruptions(
        self,
        *,
        state: str | None = None,
        project_id: int | None = None,
        vps_id: int | str | None = None,
        since: str | None = None,
        limit: int = 50,
        before: str | None = None,
    ) -> SpotInterruptionPage:
        """Interruptions of the organization, newest first. state: notified, completed,
        completed_by_customer or cancelled. since and before are ISO 8601 times on notice_at;
        follow ``next_before`` for the next page."""
        params = _interruption_params(state, limit, before, since)
        if project_id is not None:
            params["project_id"] = project_id
        if vps_id is not None:
            params["vps_id"] = vps_id
        data: dict[str, Any] = self._client.get("/spot/interruptions", params=params)
        return SpotInterruptionPage.from_dict(data)

    def capacity(self, location: str | None = None, plan_name: str | None = None) -> SpotCapacity:
        """Availability and 30-day interruption rate of each spot plan and location."""
        params: dict[str, Any] = {}
        if location:
            params["location"] = location
        if plan_name:
            params["plan_name"] = plan_name
        data: dict[str, Any] = self._client.get("/spot/capacity", params=params or None)
        return SpotCapacity.from_dict(data)

    def list_event_rules(self) -> list[SpotEventRule]:
        data: list[dict[str, Any]] = self._client.get("/spot/event-rules")
        return [SpotEventRule.from_dict(r) for r in data]

    def create_event_rule(self, req: CreateSpotEventRuleRequest) -> SpotEventRule:
        data: dict[str, Any] = self._client.post("/spot/event-rules", json=req.to_dict())
        return SpotEventRule.from_dict(data)

    def update_event_rule(self, rule_uuid: str, req: UpdateSpotEventRuleRequest) -> SpotEventRule:
        data: dict[str, Any] = self._client.put(f"/spot/event-rules/{rule_uuid}", json=req.to_dict())
        return SpotEventRule.from_dict(data)

    def delete_event_rule(self, rule_uuid: str) -> None:
        self._client.delete(f"/spot/event-rules/{rule_uuid}")
