from __future__ import annotations

import builtins
from typing import TYPE_CHECKING, Any

from cubepath.models.managed_databases import (
    CreateManagedDatabaseACLRequest,
    CreateManagedDatabaseRequest,
    CreateManagedDatabaseResponse,
    CreateManagedDatabaseTopicRequest,
    CreateManagedDatabaseUserRequest,
    CreateManagedDatabaseUserResponse,
    LogicalDatabase,
    ManagedDatabase,
    ManagedDatabaseACL,
    ManagedDatabaseACLCreated,
    ManagedDatabaseBackupResponse,
    ManagedDatabaseConfig,
    ManagedDatabaseConfigUpdateResponse,
    ManagedDatabaseCredentials,
    ManagedDatabaseDetail,
    ManagedDatabaseEngine,
    ManagedDatabaseLocationPlans,
    ManagedDatabaseMetrics,
    ManagedDatabaseScaleResponse,
    ManagedDatabaseTopic,
    ManagedDatabaseTopicChange,
    ManagedDatabaseUser,
    RestoreManagedDatabaseRequest,
    UpdateManagedDatabaseRequest,
    UpdateManagedDatabaseTopicRequest,
    UpdateManagedDatabaseUserRequest,
    UpdateManagedDatabaseUserResponse,
)
from cubepath.services import _graphql as _gql

if TYPE_CHECKING:
    from cubepath.client import CubePathClient


class ManagedDatabaseService:
    """Managed MySQL, PostgreSQL, Valkey, ClickHouse and Apache Kafka: instances, scaling, backups, configuration,
    databases, users, topics and ACL rules."""

    def __init__(self, client: CubePathClient) -> None:
        self._client = client

    # ── Engines and plans ────────────────────────────────────────

    def list_engines(self) -> list[ManagedDatabaseEngine]:
        """The engines the platform offers with their versions, node counts, endpoints, features and parameters."""
        data: list[dict[str, Any]] = self._client.get("/managed-databases/engines")
        return [ManagedDatabaseEngine.from_dict(e) for e in data]

    def list_plans(self, engine: str | None = None) -> list[ManagedDatabaseLocationPlans]:
        """Plans grouped by location. The plan picks the location a database is deployed in.

        ``engine`` is one of the names list_engines returns, such as "mysql", "clickhouse" or "kafka".
        """
        data: list[dict[str, Any]] = self._client.get(
            "/managed-database-plans/", params={"engine": engine} if engine else None
        )
        return [ManagedDatabaseLocationPlans.from_dict(lp) for lp in data]

    # ── Instances ────────────────────────────────────────────────

    def list(self) -> list[ManagedDatabase]:
        data: list[dict[str, Any]] = self._client.get("/managed-databases/")
        return [ManagedDatabase.from_dict(md) for md in data]

    def get(self, md_uuid: str) -> ManagedDatabaseDetail:
        data: dict[str, Any] = self._client.get(f"/managed-databases/{md_uuid}")
        return ManagedDatabaseDetail.from_dict(data)

    def create(self, req: CreateManagedDatabaseRequest) -> CreateManagedDatabaseResponse:
        """Create a database asynchronously: it is usable once its status is "active".

        Only one creation per organization runs at a time; a 409 means retry shortly.
        """
        data: dict[str, Any] = self._client.post("/managed-databases/", json=req.to_dict())
        return CreateManagedDatabaseResponse.from_dict(data)

    def update(self, md_uuid: str, req: UpdateManagedDatabaseRequest) -> None:
        """Change the name, label, backup policy or allowed networks."""
        self._client.patch(f"/managed-databases/{md_uuid}", json=req.to_dict())

    def delete(self, md_uuid: str) -> None:
        """Delete a database and all its data, asynchronously. Not allowed while it is provisioning."""
        self._client.delete(f"/managed-databases/{md_uuid}")

    def configure_protection(self, md_uuid: str, enabled: bool) -> None:
        """A protected database cannot be deleted."""
        self._client.post(f"/managed-databases/{md_uuid}/protection", json={"enabled": enabled})

    # ── Operations ───────────────────────────────────────────────

    def backup(self, md_uuid: str) -> ManagedDatabaseBackupResponse:
        """Start a full backup now, in addition to the daily one. The database stays available while it runs."""
        data: dict[str, Any] = self._client.post(f"/managed-databases/{md_uuid}/backups")
        return ManagedDatabaseBackupResponse.from_dict(data)

    def restore(self, md_uuid: str, req: RestoreManagedDatabaseRequest) -> CreateManagedDatabaseResponse:
        """Create a new database from the backups of an existing one; the original is never touched.

        Provisioning continues in the background: poll get until the new database is "active".
        """
        data: dict[str, Any] = self._client.post(f"/managed-databases/{md_uuid}/restore", json=req.to_dict())
        return CreateManagedDatabaseResponse.from_dict(data)

    def scale(
        self,
        md_uuid: str,
        *,
        replicas: int | None = None,
        plan_uuid: str | None = None,
        confirm_data_redundancy_loss: bool = False,
    ) -> ManagedDatabaseScaleResponse:
        """Change the number of replicas or move to another plan (exactly one of the two).

        ``confirm_data_redundancy_loss`` must be True to go from 3 servers to 1 in Apache Kafka, because every topic
        then keeps a single copy of its data.
        """
        if (replicas is None) == (plan_uuid is None):
            raise ValueError("provide exactly one of replicas or plan_uuid")
        body: dict[str, Any] = {"replicas": replicas} if replicas is not None else {"plan_uuid": plan_uuid}
        if confirm_data_redundancy_loss:
            body["confirm_data_redundancy_loss"] = True
        data: dict[str, Any] = self._client.post(f"/managed-databases/{md_uuid}/scale", json=body)
        return ManagedDatabaseScaleResponse.from_dict(data)

    def get_credentials(self, md_uuid: str) -> ManagedDatabaseCredentials:
        """Connection credentials of the admin user, with every endpoint and the client connection options."""
        data: dict[str, Any] = self._client.get(f"/managed-databases/{md_uuid}/credentials")
        return ManagedDatabaseCredentials.from_dict(data)

    def rotate_credentials(self, md_uuid: str) -> None:
        """Generate a new admin password in the background; read it with get_credentials."""
        self._client.post(f"/managed-databases/{md_uuid}/credentials/rotate")

    def get_config(self, md_uuid: str) -> ManagedDatabaseConfig:
        data: dict[str, Any] = self._client.get(f"/managed-databases/{md_uuid}/config")
        return ManagedDatabaseConfig.from_dict(data)

    def update_config(
        self, md_uuid: str, params: dict[str, int | float | str | bool]
    ) -> ManagedDatabaseConfigUpdateResponse:
        """Change tunable parameters; the response lists those that need a rolling restart."""
        data: dict[str, Any] = self._client.patch(f"/managed-databases/{md_uuid}/config", json={"params": params})
        return ManagedDatabaseConfigUpdateResponse.from_dict(data)

    def get_metrics(
        self, md_uuid: str, *, metrics: builtins.list[str] | None = None, time_range: str | None = None
    ) -> ManagedDatabaseMetrics:
        """Series of the instance, read over GraphQL (ManagedDatabase.metrics).

        metrics are series names of the engine (connections, cpu, memory, replication_lag_seconds...; default the list
        of the engine, an unknown name is a 400). time_range: 1h (default), 3h, 6h, 12h, 24h, 3d, 7d or 30d.
        """
        variables = _gql.mdb_variables(md_uuid, time_range, metrics)
        data = self._client.graphql(_gql.MDB_METRICS_DOCUMENT, variables)
        return ManagedDatabaseMetrics.from_dict(_gql.shape_mdb_metrics(data, md_uuid))

    # ── Logical databases ────────────────────────────────────────

    def list_databases(self, md_uuid: str) -> builtins.list[LogicalDatabase]:
        data: list[dict[str, Any]] = self._client.get(f"/managed-databases/{md_uuid}/databases")
        return [LogicalDatabase.from_dict(d) for d in data]

    def create_database(self, md_uuid: str, name: str) -> LogicalDatabase:
        """Create a logical database in the background. Not available for Valkey or Kafka."""
        data: dict[str, Any] = self._client.post(f"/managed-databases/{md_uuid}/databases", json={"name": name})
        return LogicalDatabase.from_dict(data)

    def delete_database(self, md_uuid: str, db_uuid: str) -> None:
        self._client.delete(f"/managed-databases/{md_uuid}/databases/{db_uuid}")

    # ── Users ────────────────────────────────────────────────────

    def list_users(self, md_uuid: str) -> builtins.list[ManagedDatabaseUser]:
        data: list[dict[str, Any]] = self._client.get(f"/managed-databases/{md_uuid}/users")
        return [ManagedDatabaseUser.from_dict(u) for u in data]

    def create_user(self, md_uuid: str, req: CreateManagedDatabaseUserRequest) -> CreateManagedDatabaseUserResponse:
        """Create a user in the background. The password is only returned here."""
        data: dict[str, Any] = self._client.post(f"/managed-databases/{md_uuid}/users", json=req.to_dict())
        return CreateManagedDatabaseUserResponse.from_dict(data)

    def update_user(
        self, md_uuid: str, user_uuid: str, req: UpdateManagedDatabaseUserRequest
    ) -> UpdateManagedDatabaseUserResponse:
        """Change the access level and the logical databases of a user, applied in the background."""
        body = req.to_dict()
        if not body:
            raise ValueError("provide access_level, database_scope or all_databases")
        data: dict[str, Any] = self._client.patch(f"/managed-databases/{md_uuid}/users/{user_uuid}", json=body)
        return UpdateManagedDatabaseUserResponse.from_dict(data)

    def delete_user(self, md_uuid: str, user_uuid: str) -> None:
        self._client.delete(f"/managed-databases/{md_uuid}/users/{user_uuid}")

    # ── Apache Kafka topics ──────────────────────────────────────

    def list_topics(self, md_uuid: str) -> builtins.list[ManagedDatabaseTopic]:
        data: list[dict[str, Any]] = self._client.get(f"/managed-databases/{md_uuid}/topics")
        return [ManagedDatabaseTopic.from_dict(t) for t in data]

    def create_topic(self, md_uuid: str, req: CreateManagedDatabaseTopicRequest) -> ManagedDatabaseTopicChange:
        """Create a topic in the background: follow its status with list_topics."""
        data: dict[str, Any] = self._client.post(f"/managed-databases/{md_uuid}/topics", json=req.to_dict())
        return ManagedDatabaseTopicChange.from_dict(data)

    def update_topic(
        self, md_uuid: str, topic_uuid: str, req: UpdateManagedDatabaseTopicRequest
    ) -> ManagedDatabaseTopicChange:
        """Change a topic in the background. Partitions can only grow."""
        data: dict[str, Any] = self._client.patch(
            f"/managed-databases/{md_uuid}/topics/{topic_uuid}", json=req.to_dict()
        )
        return ManagedDatabaseTopicChange.from_dict(data)

    def delete_topic(self, md_uuid: str, topic_uuid: str) -> ManagedDatabaseTopicChange:
        """Delete a topic and its data in the background."""
        data: dict[str, Any] = self._client.delete(f"/managed-databases/{md_uuid}/topics/{topic_uuid}")
        return ManagedDatabaseTopicChange.from_dict(data)

    # ── Apache Kafka ACL rules ───────────────────────────────────

    def list_acls(self, md_uuid: str) -> builtins.list[ManagedDatabaseACL]:
        """What each user can do on which topics and consumer groups (a new user has access to nothing until a rule)."""
        data: list[dict[str, Any]] = self._client.get(f"/managed-databases/{md_uuid}/acls")
        return [ManagedDatabaseACL.from_dict(a) for a in data]

    def create_acl(self, md_uuid: str, req: CreateManagedDatabaseACLRequest) -> ManagedDatabaseACLCreated:
        """Create an access rule in the background."""
        data: dict[str, Any] = self._client.post(f"/managed-databases/{md_uuid}/acls", json=req.to_dict())
        return ManagedDatabaseACLCreated.from_dict(data)

    def delete_acl(self, md_uuid: str, acl_uuid: str) -> None:
        self._client.delete(f"/managed-databases/{md_uuid}/acls/{acl_uuid}")
