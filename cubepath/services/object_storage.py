from __future__ import annotations

from typing import TYPE_CHECKING, Any

from cubepath.exceptions import APIError
from cubepath.models.object_storage import (
    CreateObjectStorageAccessKeyRequest,
    CreateObjectStorageAccessKeyResponse,
    CreateObjectStorageBucketRequest,
    CreateObjectStorageBucketResponse,
    CreateObjectStorageEventDestinationRequest,
    CreateObjectStorageEventRuleRequest,
    CreateObjectStorageReplicationGrantRequest,
    CreateObjectStorageReplicationGrantResponse,
    CreateObjectStorageReplicationRequest,
    CreateObjectStorageReplicationResponse,
    ObjectStorageAccessKey,
    ObjectStorageBucket,
    ObjectStorageBucketDetail,
    ObjectStorageEventDeliveries,
    ObjectStorageEventDestination,
    ObjectStorageEventDestinationSecret,
    ObjectStorageEventRule,
    ObjectStorageLifecycle,
    ObjectStorageLifecycleChange,
    ObjectStorageReplication,
    ObjectStorageReplicationDetail,
    ObjectStorageReplicationGrant,
    ObjectStorageTier,
    ObjectStorageUsage,
    SetObjectStorageObjectLockRequest,
    UpdateObjectStorageAccessKeyRequest,
    UpdateObjectStorageBucketRequest,
    UpdateObjectStorageEventDestinationRequest,
    UpdateObjectStorageEventRuleRequest,
    UpdateObjectStorageReplicationRequest,
)
from cubepath.services import _graphql as _gql

if TYPE_CHECKING:
    from cubepath.client import CubePathClient


def _filters(project_id: int | None, tier: str | None, period: str | None = None) -> dict[str, Any] | None:
    params: dict[str, Any] = {}
    if project_id is not None:
        params["project_id"] = project_id
    if tier:
        params["tier"] = tier
    if period:
        params["period"] = period
    return params or None


class ObjectStorageService:
    """S3 compatible Object Storage: tiers, buckets, access keys, replication and usage."""

    def __init__(self, client: CubePathClient) -> None:
        self._client = client

    # ── Tiers ────────────────────────────────────────────────────

    def list_tiers(self) -> list[ObjectStorageTier]:
        data: list[dict[str, Any]] = self._client.get("/object-storage/tiers")
        return [ObjectStorageTier.from_dict(t) for t in data]

    # ── Buckets ──────────────────────────────────────────────────

    def list_buckets(self, *, project_id: int | None = None, tier: str | None = None) -> list[ObjectStorageBucket]:
        data: list[dict[str, Any]] = self._client.get("/object-storage/buckets", params=_filters(project_id, tier))
        return [ObjectStorageBucket.from_dict(b) for b in data]

    def get_bucket(self, uuid: str) -> ObjectStorageBucketDetail:
        data: dict[str, Any] = self._client.get(f"/object-storage/buckets/{uuid}")
        return ObjectStorageBucketDetail.from_dict(data)

    def create_bucket(self, req: CreateObjectStorageBucketRequest) -> CreateObjectStorageBucketResponse:
        """Create a bucket asynchronously: it is usable once its status is "active"."""
        data: dict[str, Any] = self._client.post("/object-storage/buckets", json=req.to_dict())
        return CreateObjectStorageBucketResponse.from_dict(data)

    def update_bucket(self, uuid: str, req: UpdateObjectStorageBucketRequest) -> None:
        self._client.patch(f"/object-storage/buckets/{uuid}", json=req.to_dict())

    def set_bucket_object_lock(self, uuid: str, req: SetObjectStorageObjectLockRequest) -> None:
        """Change or remove (default_retention None) the default retention of a bucket created with
        Object Lock. Object Lock itself can only be enabled when the bucket is created."""
        self._client.put(f"/object-storage/buckets/{uuid}/object-lock", json=req.to_dict())

    def delete_bucket(self, uuid: str, *, force: bool = False, bypass_governance: bool = False) -> None:
        """Delete a bucket asynchronously. Without force only an empty bucket is deleted;
        with force every object and version is purged first. bypass_governance (only with force)
        also deletes versions under governance retention; versions under compliance or a legal
        hold are kept and the bucket comes back with locked_content_kept set."""
        params: dict[str, Any] = {}
        if force:
            params["force"] = "true"
        if bypass_governance:
            params["bypass_governance"] = "true"
        self._client.delete(f"/object-storage/buckets/{uuid}", params=params or None)

    # ── Lifecycle rules ──────────────────────────────────────────

    def get_bucket_lifecycle(self, uuid: str) -> ObjectStorageLifecycle:
        data: dict[str, Any] = self._client.get(f"/object-storage/buckets/{uuid}/lifecycle")
        return ObjectStorageLifecycle.from_dict(data)

    def put_bucket_lifecycle(self, uuid: str, rules: list[dict[str, Any]]) -> ObjectStorageLifecycleChange:
        """Replace every lifecycle rule of the bucket (1 to 100). Expiration rules delete objects
        permanently. Applied asynchronously: poll get_bucket_lifecycle until .applied."""
        data: dict[str, Any] = self._client.put(f"/object-storage/buckets/{uuid}/lifecycle", json={"rules": rules})
        return ObjectStorageLifecycleChange.from_dict(data)

    def delete_bucket_lifecycle(self, uuid: str) -> ObjectStorageLifecycleChange:
        """Remove every lifecycle rule of the bucket."""
        data: dict[str, Any] = self._client.delete(f"/object-storage/buckets/{uuid}/lifecycle")
        return ObjectStorageLifecycleChange.from_dict(data or {})

    # ── Event notifications ──────────────────────────────────────

    def list_event_destinations(self) -> list[ObjectStorageEventDestination]:
        data: list[dict[str, Any]] = self._client.get("/object-storage/event-destinations")
        return [ObjectStorageEventDestination.from_dict(d) for d in data]

    def create_event_destination(
        self, req: CreateObjectStorageEventDestinationRequest
    ) -> ObjectStorageEventDestinationSecret:
        """Create a destination. The signing secret is only returned here and by
        rotate_event_destination_secret: store it."""
        data: dict[str, Any] = self._client.post("/object-storage/event-destinations", json=req.to_dict())
        return ObjectStorageEventDestinationSecret.from_dict(data)

    def get_event_destination(self, uuid: str) -> ObjectStorageEventDestination:
        data: dict[str, Any] = self._client.get(f"/object-storage/event-destinations/{uuid}")
        return ObjectStorageEventDestination.from_dict(data)

    def update_event_destination(
        self, uuid: str, req: UpdateObjectStorageEventDestinationRequest
    ) -> ObjectStorageEventDestination:
        data: dict[str, Any] = self._client.patch(f"/object-storage/event-destinations/{uuid}", json=req.to_dict())
        return ObjectStorageEventDestination.from_dict(data)

    def delete_event_destination(self, uuid: str) -> None:
        """Delete a destination without rules."""
        self._client.delete(f"/object-storage/event-destinations/{uuid}")

    def rotate_event_destination_secret(self, uuid: str) -> ObjectStorageEventDestinationSecret:
        """Issue a new signing secret; the previous one keeps signing for 24 hours."""
        data: dict[str, Any] = self._client.post(f"/object-storage/event-destinations/{uuid}/rotate-secret")
        return ObjectStorageEventDestinationSecret.from_dict(data)

    def test_event_destination(self, uuid: str) -> None:
        """Deliver a cubepath.ping now (the destination must be active); the outcome shows up in
        the delivery history."""
        self._client.post(f"/object-storage/event-destinations/{uuid}/test")

    def list_event_deliveries(
        self, uuid: str, *, status: str | None = None, limit: int | None = None, before: int | None = None
    ) -> ObjectStorageEventDeliveries:
        """A page of the delivery history, newest first. status is success, failed or dead; limit 1
        to 200 (default 50); before is unix milliseconds: pass next_before of the previous page."""
        variables, count = _gql.deliveries_variables(uuid, status, limit, before)
        data = self._client.graphql(_gql.DELIVERIES_DOCUMENT, variables)
        page = _gql.shape_deliveries(data, count)
        # GraphQL gives the bucket uuid only: the names come from one more read, as REST joined them.
        uuids = list(dict.fromkeys(d["bucket_uuid"] for d in page["deliveries"] if d["bucket_uuid"]))
        if uuids:
            size = _gql.MAX_BUCKET_NAME_LOOKUPS
            names: dict[str, str | None] = {}
            for start in range(0, len(uuids), size):
                chunk = uuids[start : start + size]
                document, lookup = _gql.bucket_names_document(chunk)
                found = self._client.graphql(document, lookup, partial=True)
                names.update({u: (found.get(f"b{i}") or {}).get("name") for i, u in enumerate(chunk)})
            for d in page["deliveries"]:
                d["bucket_name"] = names.get(d["bucket_uuid"])
        return ObjectStorageEventDeliveries.from_dict(page)

    def list_event_rules(self, bucket_uuid: str) -> list[ObjectStorageEventRule]:
        data: list[dict[str, Any]] = self._client.get(f"/object-storage/buckets/{bucket_uuid}/event-rules")
        return [ObjectStorageEventRule.from_dict(r) for r in data]

    def create_event_rule(self, bucket_uuid: str, req: CreateObjectStorageEventRuleRequest) -> ObjectStorageEventRule:
        """Create a rule; it is applied asynchronously (status "pending", then "active")."""
        data: dict[str, Any] = self._client.post(
            f"/object-storage/buckets/{bucket_uuid}/event-rules", json=req.to_dict()
        )
        return ObjectStorageEventRule.from_dict(data)

    def update_event_rule(
        self, bucket_uuid: str, rule_uuid: str, req: UpdateObjectStorageEventRuleRequest
    ) -> ObjectStorageEventRule:
        data: dict[str, Any] = self._client.patch(
            f"/object-storage/buckets/{bucket_uuid}/event-rules/{rule_uuid}", json=req.to_dict()
        )
        return ObjectStorageEventRule.from_dict(data)

    def delete_event_rule(self, bucket_uuid: str, rule_uuid: str) -> None:
        self._client.delete(f"/object-storage/buckets/{bucket_uuid}/event-rules/{rule_uuid}")

    # ── Access keys ──────────────────────────────────────────────

    def list_keys(self, *, project_id: int | None = None, tier: str | None = None) -> list[ObjectStorageAccessKey]:
        data: list[dict[str, Any]] = self._client.get("/object-storage/keys", params=_filters(project_id, tier))
        return [ObjectStorageAccessKey.from_dict(k) for k in data]

    def create_key(self, req: CreateObjectStorageAccessKeyRequest) -> CreateObjectStorageAccessKeyResponse:
        """Create an access key. The secret is only returned here; the key works once its status is "active"."""
        data: dict[str, Any] = self._client.post("/object-storage/keys", json=req.to_dict())
        return CreateObjectStorageAccessKeyResponse.from_dict(data)

    def update_key(self, uuid: str, req: UpdateObjectStorageAccessKeyRequest) -> None:
        """Edit the name, permission, buckets or governance bypass of a key; the access key id and the
        secret stay. Changes to permission or buckets need an active key and apply within seconds."""
        self._client.patch(f"/object-storage/keys/{uuid}", json=req.to_dict())

    def delete_key(self, uuid: str) -> None:
        self._client.delete(f"/object-storage/keys/{uuid}")

    # ── Replication ──────────────────────────────────────────────

    def list_replications(
        self, *, direction: str | None = None, bucket_uuid: str | None = None
    ) -> list[ObjectStorageReplication]:
        """Replications of the organization. direction is "outgoing", "incoming" or "all" (default);
        bucket_uuid keeps the ones whose source (outgoing) or destination (incoming) is that bucket."""
        params: dict[str, Any] = {}
        if direction:
            params["direction"] = direction
        if bucket_uuid:
            params["bucket_uuid"] = bucket_uuid
        data: list[dict[str, Any]] = self._client.get("/object-storage/replications", params=params or None)
        return [ObjectStorageReplication.from_dict(r) for r in data]

    def get_replication(self, uuid: str) -> ObjectStorageReplicationDetail:
        """Detail of an outgoing replication, with health, backfill and metrics."""
        data: dict[str, Any] = self._client.get(f"/object-storage/replications/{uuid}")
        return ObjectStorageReplicationDetail.from_dict(data)

    def create_replication(self, req: CreateObjectStorageReplicationRequest) -> CreateObjectStorageReplicationResponse:
        """Replicate a bucket (versioning enabled, no Object Lock) to a CubePath bucket or an external
        S3 compatible bucket over HTTPS. Created asynchronously: poll until status is "active".
        A CubePath destination lives on the same cluster, so it is not a disaster recovery copy;
        replication to an external destination is billed as egress of the source bucket."""
        data: dict[str, Any] = self._client.post("/object-storage/replications", json=req.to_dict())
        return CreateObjectStorageReplicationResponse.from_dict(data)

    def update_replication(self, uuid: str, req: UpdateObjectStorageReplicationRequest) -> None:
        """Change the rules, pause or resume, or rotate the credentials of an external destination."""
        self._client.patch(f"/object-storage/replications/{uuid}", json=req.to_dict())

    def delete_replication(self, uuid: str) -> None:
        """Remove a replication asynchronously. Data already replicated stays in the destination."""
        self._client.delete(f"/object-storage/replications/{uuid}")

    def resync_replication(self, uuid: str, *, older_than_days: int | None = None) -> None:
        """Send the existing objects again (only objects older than older_than_days when given)."""
        self._client.post(f"/object-storage/replications/{uuid}/resync", json={"older_than_days": older_than_days})

    def revoke_replication(self, uuid: str) -> None:
        """As the owner of the destination bucket, stop an incoming replication of another
        organization. The source owner can only delete it afterwards."""
        self._client.post(f"/object-storage/replications/{uuid}/revoke")

    # ── Replication grants ───────────────────────────────────────

    def create_replication_grant(
        self, bucket_uuid: str, req: CreateObjectStorageReplicationGrantRequest | None = None
    ) -> CreateObjectStorageReplicationGrantResponse:
        """Let another organization replicate into this bucket. The token is one use, expires and is
        only returned here: hand it to the other organization for its create_replication call."""
        req = req or CreateObjectStorageReplicationGrantRequest()
        data: dict[str, Any] = self._client.post(
            f"/object-storage/buckets/{bucket_uuid}/replication-grants", json=req.to_dict()
        )
        return CreateObjectStorageReplicationGrantResponse.from_dict(data)

    def list_replication_grants(self, bucket_uuid: str) -> list[ObjectStorageReplicationGrant]:
        data: list[dict[str, Any]] = self._client.get(f"/object-storage/buckets/{bucket_uuid}/replication-grants")
        return [ObjectStorageReplicationGrant.from_dict(g) for g in data]

    def delete_replication_grant(self, uuid: str) -> None:
        """Revoke a grant that was not used yet."""
        self._client.delete(f"/object-storage/replication-grants/{uuid}")

    # ── Usage ────────────────────────────────────────────────────

    def get_usage(
        self, *, period: str | None = None, project_id: int | None = None, tier: str | None = None
    ) -> ObjectStorageUsage:
        """Month usage and cost per tier and bucket. period is YYYY-MM, default the current month."""
        data = self._client.graphql(_gql.USAGE_DOCUMENT, _gql.usage_variables(period, project_id, tier))
        return ObjectStorageUsage.from_dict(_gql.shape_usage(data))

    # ── Charts ───────────────────────────────────────────────────

    def get_bucket_metrics(self, uuid: str, time_range: str = "H24") -> dict[str, Any]:
        """Chart series of a bucket, served through GraphQL.

        ``time_range`` is H1, H3, H6, H12, H24, D3, D7 or D30. Returns ``{"uuid", "name",
        "storageMeasuredAt", "storage", "traffic", "responses"}``, each part a MetricsResult
        ``{"start", "end", "step", "series": [{"name", "unit", "points": [{"ts", "value"}]}]}``.
        storage: size_bytes, objects (hourly); traffic: egress_bytes, cdn_bytes, ingress_bytes,
        class_a_requests, class_b_requests, free_requests; responses: responses_2xx,
        responses_3xx, responses_4xx, responses_5xx, responses_429, responses_other. Traffic and
        responses are totals per step, not rates.
        """
        result = "start end step series { name unit points { ts value } }"
        data = self._client.graphql(
            "query($uuid: ID!, $range: TimeRange!) { objectStorageBucket(uuid: $uuid) { uuid name storageMeasuredAt "
            f"storage(range: $range) {{ {result} }} traffic(range: $range) {{ {result} }} "
            f"responses(range: $range) {{ {result} }} }} }}",
            {"uuid": uuid, "range": time_range},
        )
        if not data.get("objectStorageBucket"):
            raise APIError(404, "Not Found", f"Bucket {uuid} not found")
        bucket: dict[str, Any] = data["objectStorageBucket"]
        return bucket
