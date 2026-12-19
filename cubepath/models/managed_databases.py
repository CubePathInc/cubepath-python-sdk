from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

__all__ = [
    "ManagedDatabasePlan",
    "ManagedDatabaseLocationPlans",
    "ManagedDatabaseLocation",
    "ManagedDatabase",
    "ManagedDatabaseDetail",
    "RestoreReport",
    "RestoreReportTopic",
    "RestoreReportGap",
    "ManagedDatabaseBackupConfig",
    "ManagedDatabaseBackupPolicyUpdate",
    "CreateManagedDatabaseRequest",
    "CreateManagedDatabaseResponse",
    "UpdateManagedDatabaseRequest",
    "ManagedDatabaseScaleResponse",
    "ManagedDatabaseCredentials",
    "ManagedDatabaseConfigParam",
    "ManagedDatabaseConfig",
    "ManagedDatabaseConfigUpdateResponse",
    "ManagedDatabaseMetrics",
    "LogicalDatabase",
    "ManagedDatabaseUser",
    "CreateManagedDatabaseUserRequest",
    "CreateManagedDatabaseUserResponse",
    "UpdateManagedDatabaseUserRequest",
    "UpdateManagedDatabaseUserResponse",
    "ManagedDatabaseEndpoint",
    "ManagedDatabaseEngineEndpoint",
    "ManagedDatabaseEngineFeatures",
    "ManagedDatabaseEngineBackupRetention",
    "ManagedDatabaseEngineConfigParam",
    "ManagedDatabaseEngine",
    "ManagedDatabaseBackupResponse",
    "RestoreManagedDatabaseRequest",
    "ManagedDatabaseTopic",
    "CreateManagedDatabaseTopicRequest",
    "UpdateManagedDatabaseTopicRequest",
    "ManagedDatabaseTopicChange",
    "ManagedDatabaseACL",
    "CreateManagedDatabaseACLRequest",
    "ManagedDatabaseACLCreated",
]


def _simple(cls: Any, data: dict[str, Any] | None) -> Any:
    data = data or {}
    return cls(
        **{
            k: data.get(k, f.default_factory() if callable(f.default_factory) else f.default)
            for k, f in cls.__dataclass_fields__.items()
        }
    )


# ── Plans ────────────────────────────────────────────────────────


@dataclass
class ManagedDatabasePlan:
    uuid: str = ""
    name: str = ""
    description: str | None = None
    engine: str = ""
    cpu: int = 0
    """Per node."""
    memory_gb: int = 0
    """Per node."""
    storage_gb: int = 0
    """Per node."""
    max_replicas: int = 0
    price_per_hour: float = 0.0
    """Per node per hour: the database costs price_per_hour x replicas."""
    versions: list[str] = field(default_factory=list)
    """Engine versions an instance on the plan can be created with, newest first (the first is the default)."""
    limits: dict[str, int | None] = field(default_factory=dict)
    """Limits of the plan that matter to a customer (max_partitions, max_partitions_per_topic, producer_byte_rate,
    consumer_byte_rate, max_table_num_to_throw); a value is None when the plan sets none."""

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> ManagedDatabasePlan:
        result: ManagedDatabasePlan = _simple(cls, data)
        result.versions = list(result.versions or [])
        result.limits = dict(result.limits or {})
        return result


@dataclass
class ManagedDatabaseLocationPlans:
    location_name: str = ""
    location_description: str | None = None
    plans: list[ManagedDatabasePlan] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ManagedDatabaseLocationPlans:
        return cls(
            location_name=data.get("location_name", ""),
            location_description=data.get("location_description"),
            plans=[ManagedDatabasePlan.from_dict(p) for p in data.get("plans", [])],
        )


# ── Instances ────────────────────────────────────────────────────


@dataclass
class ManagedDatabaseLocation:
    id: int = 0
    location_name: str = ""
    description: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> ManagedDatabaseLocation:
        result: ManagedDatabaseLocation = _simple(cls, data)
        return result


@dataclass
class ManagedDatabase:
    uuid: str = ""
    project_id: int = 0
    name: str = ""
    label: str | None = None
    engine: str = ""
    """mysql, valkey, postgresql, clickhouse or kafka (see ManagedDatabaseService.list_engines)."""
    version: str = ""
    status: str = ""
    """provisioning, active, updating, scaling, backing_up, restoring, degraded, suspended, error or deleting."""
    endpoint_host: str | None = None
    """Public address; None until provisioned."""
    endpoint_port: int | None = None
    replicas: int = 0
    protected: bool = False
    allowed_cidrs: list[str] | None = None
    """Networks typed for this database; None when none were typed."""
    allowed_cidr_lists: list[str] = field(default_factory=list)
    """Uuids of the Managed Lists of kind ip that also allow connections."""
    allowed_cidrs_effective: list[str] | None = None
    """What the firewall applies: the typed networks plus the items of the lists. None means any address."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ManagedDatabase:
        result: ManagedDatabase = _simple(cls, data)
        return result


@dataclass
class RestoreReportGap:
    """A range of offsets of one partition that the backup did not have."""

    partition: int = 0
    from_offset: int = 0
    to_offset: int = 0

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> RestoreReportGap:
        result: RestoreReportGap = _simple(cls, data)
        return result


@dataclass
class RestoreReportTopic:
    """What the restore did with one Apache Kafka topic."""

    name: str = ""
    records: int | None = None
    retention_ms_original: int | None = None
    retention_ms_final: int | None = None
    retention_extended: bool = False
    """True when the retention was lengthened so the restored records are not deleted at once."""
    gaps: list[RestoreReportGap] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> RestoreReportTopic:
        result: RestoreReportTopic = _simple(cls, data)
        result.gaps = [RestoreReportGap.from_dict(g) for g in (data or {}).get("gaps") or []]
        return result


@dataclass
class RestoreReport:
    """Result of an Apache Kafka restore: the gaps of the backup and the final retention of each topic."""

    summary: str = ""
    topics: list[RestoreReportTopic] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> RestoreReport:
        data = data or {}
        return cls(
            summary=data.get("summary") or "",
            topics=[RestoreReportTopic.from_dict(t) for t in data.get("topics") or []],
            warnings=list(data.get("warnings") or []),
        )


@dataclass
class ManagedDatabaseDetail(ManagedDatabase):
    topology: str = ""
    plan: ManagedDatabasePlan = field(default_factory=ManagedDatabasePlan)
    location: ManagedDatabaseLocation = field(default_factory=ManagedDatabaseLocation)
    backup_enabled: bool = False
    backup_schedule_cron: str | None = None
    backup_retention_days: int = 7
    backup_hour_utc: int | None = None
    """Hour of the daily full backup."""
    engine_version: str | None = None
    """Lowest exact engine version among the active servers; version stays the series chosen at creation."""
    read_host: str | None = None
    """Host for reads; None for engines without one, such as ClickHouse and Kafka."""
    billing_type: str = ""
    updated_at: str = ""
    restore_report: RestoreReport | None = None
    """Set on a finished Apache Kafka restore: the gaps of the backup and the final retention of each restored
    topic. None when the instance is not a restore or the restore has not finished."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ManagedDatabaseDetail:
        result: ManagedDatabaseDetail = _simple(cls, data)
        result.plan = ManagedDatabasePlan.from_dict(data.get("plan"))
        result.location = ManagedDatabaseLocation.from_dict(data.get("location"))
        report = data.get("restore_report")
        result.restore_report = RestoreReport.from_dict(report) if report else None
        return result


@dataclass
class ManagedDatabaseBackupConfig:
    """Backup policy set at creation. Backups are always on."""

    hour_utc: int | None = None
    """Hour (0-23) of the daily full backup; chosen for you when None."""
    retention_days: int = 7
    """Days a backup is kept: 1-30, or 1-25 for ClickHouse and Kafka."""

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"retention_days": self.retention_days}
        if self.hour_utc is not None:
            d["hour_utc"] = self.hour_utc
        return d


@dataclass
class ManagedDatabaseBackupPolicyUpdate:
    """Backups cannot be turned off."""

    hour_utc: int | None = None
    retention_days: int | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {}
        if self.hour_utc is not None:
            d["hour_utc"] = self.hour_utc
        if self.retention_days is not None:
            d["retention_days"] = self.retention_days
        return d


@dataclass
class CreateManagedDatabaseRequest:
    project_id: int
    name: str
    engine: str
    """One of the names list_engines returns: mysql, postgresql, valkey, clickhouse or kafka."""
    version: str
    """One of the versions of the plan (ManagedDatabasePlan.versions)."""
    plan_uuid: str
    replicas: int | None = None
    """Number of servers: 1 by default, or 3 for high availability (see the node counts of the engine)."""
    topology: str | None = None
    """Defaults per engine."""
    backup: ManagedDatabaseBackupConfig | None = None
    allowed_cidrs: list[str] | None = None
    """Networks that can connect (IPv4 or IPv6 CIDR, at most 256; private, loopback, link-local and carrier-grade NAT
    ranges are refused). None, with no lists, leaves the database open to any address."""
    allowed_cidr_lists: list[str] | None = None
    """Uuids of your own Managed Lists of kind ip (at most 10); their items are allowed as well. Typed networks plus
    items are at most 256."""

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "project_id": self.project_id,
            "name": self.name,
            "engine": self.engine,
            "version": self.version,
            "plan_uuid": self.plan_uuid,
        }
        if self.replicas is not None:
            d["replicas"] = self.replicas
        if self.topology is not None:
            d["topology"] = self.topology
        if self.backup is not None:
            d["backup"] = self.backup.to_dict()
        if self.allowed_cidrs is not None:
            d["allowed_cidrs"] = self.allowed_cidrs
        if self.allowed_cidr_lists is not None:
            d["allowed_cidr_lists"] = self.allowed_cidr_lists
        return d


@dataclass
class CreateManagedDatabaseResponse:
    detail: str = ""
    uuid: str = ""
    name: str = ""
    engine: str = ""
    version: str = ""
    status: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CreateManagedDatabaseResponse:
        result: CreateManagedDatabaseResponse = _simple(cls, data)
        return result


@dataclass
class UpdateManagedDatabaseRequest:
    name: str | None = None
    label: str | None = None
    backup: ManagedDatabaseBackupPolicyUpdate | None = None
    allowed_cidrs: list[str] | None = None
    """Replaces the typed networks that can connect. With no list left it must not be empty: open the database with
    open_to_any_address instead. An empty list clears the typed networks while the database keeps its lists."""
    open_to_any_address: bool = False
    """Clears the typed networks and the lists (both sent as an explicit null): the database opens to any address.
    It cannot be combined with allowed_cidrs or allowed_cidr_lists."""
    allowed_cidr_lists: list[str] | None = None
    """Replaces the Managed Lists (uuids, at most 10). An empty list clears them; None keeps them."""

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {}
        if self.name is not None:
            d["name"] = self.name
        if self.label is not None:
            d["label"] = self.label
        if self.backup is not None:
            d["backup"] = self.backup.to_dict()
        if self.open_to_any_address:
            if self.allowed_cidrs is not None or self.allowed_cidr_lists is not None:
                raise ValueError("open_to_any_address cannot be combined with allowed_cidrs or allowed_cidr_lists")
            d["allowed_cidrs"] = None
            d["allowed_cidr_lists"] = None
            return d
        if self.allowed_cidrs is not None:
            d["allowed_cidrs"] = self.allowed_cidrs
        if self.allowed_cidr_lists is not None:
            d["allowed_cidr_lists"] = self.allowed_cidr_lists
        return d


@dataclass
class ManagedDatabaseScaleResponse:
    detail: str = ""
    uuid: str = ""
    replicas: int | None = None
    """Set for horizontal scaling."""
    plan: str | None = None
    """Set for vertical scaling."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ManagedDatabaseScaleResponse:
        result: ManagedDatabaseScaleResponse = _simple(cls, data)
        return result


@dataclass
class ManagedDatabaseEndpoint:
    """One address a client connects to.

    role is primary, read, bootstrap (Kafka: the address that finds the brokers), broker (Kafka: one server) or
    schema_registry (Kafka: the Schema Registry, same user and password as Kafka);
    protocol is mysql, postgresql, redis, clickhouse-native, https or kafka.
    """

    name: str = ""
    role: str = ""
    protocol: str = ""
    host: str = ""
    port: int = 0
    tls: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> ManagedDatabaseEndpoint:
        result: ManagedDatabaseEndpoint = _simple(cls, data)
        return result


@dataclass
class ManagedDatabaseCredentials:
    """Credentials of the admin user.

    host, port and uri are the main endpoint (the Kafka uri is the bootstrap host:port); endpoints lists every address
    and connection_options the client settings that are not a host or a port (Kafka: security_protocol and
    sasl_mechanism).
    """

    host: str = ""
    read_host: str | None = None
    port: int = 0
    username: str = ""
    password: str = ""
    uri: str = ""
    endpoints: list[ManagedDatabaseEndpoint] = field(default_factory=list)
    connection_options: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ManagedDatabaseCredentials:
        result: ManagedDatabaseCredentials = _simple(cls, data)
        result.endpoints = [ManagedDatabaseEndpoint.from_dict(e) for e in data.get("endpoints") or []]
        result.connection_options = dict(data.get("connection_options") or {})
        return result

    @property
    def schema_registry_url(self) -> str | None:
        """https URL of the Schema Registry (Kafka), from the schema_registry endpoint; None if the engine has none.

        The user and password are the ones of these credentials (HTTP Basic).
        """
        for endpoint in self.endpoints:
            if endpoint.role == "schema_registry":
                return f"https://{endpoint.host}:{endpoint.port}"
        return None


@dataclass
class ManagedDatabaseConfigParam:
    type: str = ""
    default: int | float | str | None = None
    value: int | float | str | None = None
    value_source: str = ""
    requires_restart: bool = False
    description: str = ""
    min: int | float | str | None = None
    max: int | float | str | None = None
    enum: list[int | float | str] | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ManagedDatabaseConfigParam:
        result: ManagedDatabaseConfigParam = _simple(cls, data)
        return result


@dataclass
class ManagedDatabaseConfig:
    engine: str = ""
    params: dict[str, ManagedDatabaseConfigParam] = field(default_factory=dict)
    note: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ManagedDatabaseConfig:
        return cls(
            engine=data.get("engine", ""),
            params={k: ManagedDatabaseConfigParam.from_dict(v) for k, v in (data.get("params") or {}).items()},
            note=data.get("note", ""),
        )


@dataclass
class ManagedDatabaseConfigUpdateResponse:
    detail: str = ""
    uuid: str = ""
    requires_restart: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ManagedDatabaseConfigUpdateResponse:
        result: ManagedDatabaseConfigUpdateResponse = _simple(cls, data)
        return result


@dataclass
class ManagedDatabaseMetrics:
    start: int = 0
    end: int = 0
    step: int = 0
    metrics: dict[str, list[list[float]]] = field(default_factory=dict)
    """Series name to [unix_timestamp, value] points."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ManagedDatabaseMetrics:
        result: ManagedDatabaseMetrics = _simple(cls, data)
        return result


# ── Logical databases and users ──────────────────────────────────


@dataclass
class LogicalDatabase:
    uuid: str = ""
    name: str = ""
    status: str = ""
    created_at: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LogicalDatabase:
        result: LogicalDatabase = _simple(cls, data)
        return result


@dataclass
class ManagedDatabaseUser:
    uuid: str = ""
    username: str = ""
    status: str = ""
    access_level: str = ""
    """read, write or admin in ClickHouse; the other engines keep write."""
    database_scope: list[str] | None = None
    """ClickHouse only: logical databases the user reaches; None means every database. Always None in the other
    engines."""
    password_managed: bool = True
    """False for a user created with SQL whose password the platform does not know until a password reset."""
    created_at: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ManagedDatabaseUser:
        result: ManagedDatabaseUser = _simple(cls, data)
        return result


@dataclass
class CreateManagedDatabaseUserRequest:
    username: str
    password: str | None = None
    """12-64 characters; a secure one is generated when omitted."""
    access_level: str | None = None
    """read, write (default) or admin. ClickHouse only: the other engines refuse it."""
    database_scope: list[str] | None = None
    """Logical databases the user can reach; None means every database. ClickHouse only: MySQL, PostgreSQL, Valkey
    and Apache Kafka refuse it."""

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"username": self.username}
        if self.password is not None:
            d["password"] = self.password
        if self.access_level is not None:
            d["access_level"] = self.access_level
        if self.database_scope is not None:
            d["database_scope"] = self.database_scope
        return d


@dataclass
class CreateManagedDatabaseUserResponse:
    detail: str = ""
    uuid: str = ""
    username: str = ""
    password: str = ""
    """Returned only once, on creation."""
    status: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CreateManagedDatabaseUserResponse:
        result: CreateManagedDatabaseUserResponse = _simple(cls, data)
        return result


@dataclass
class UpdateManagedDatabaseUserRequest:
    """Changes the access of a user (ClickHouse). Set at least one field."""

    access_level: str | None = None
    """read, write or admin."""
    database_scope: list[str] | None = None
    """ClickHouse only: replaces the logical databases the user can reach."""
    all_databases: bool = False
    """Gives the user every database again (sends database_scope as an explicit null)."""

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {}
        if self.access_level is not None:
            d["access_level"] = self.access_level
        if self.database_scope:
            d["database_scope"] = self.database_scope
        elif self.all_databases:
            d["database_scope"] = None
        return d


@dataclass
class UpdateManagedDatabaseUserResponse:
    """A user change is applied in the background: follow status."""

    detail: str = ""
    uuid: str = ""
    username: str = ""
    status: str = ""
    notice: str | None = None
    """Set in Kafka: a new user has access to nothing until it gets ACL rules."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> UpdateManagedDatabaseUserResponse:
        result: UpdateManagedDatabaseUserResponse = _simple(cls, data)
        return result


# ── Engines ──────────────────────────────────────────────────────


@dataclass
class ManagedDatabaseEngineEndpoint:
    """An address kind of an engine. A "<ordinal>" in name stands for the number of a server (Kafka brokers)."""

    name: str = ""
    role: str = ""
    protocol: str = ""
    port: int = 0
    tls: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> ManagedDatabaseEngineEndpoint:
        result: ManagedDatabaseEngineEndpoint = _simple(cls, data)
        return result


@dataclass
class ManagedDatabaseEngineFeatures:
    """What an engine supports. user_levels lists the access levels of a user (None: the engine has none)."""

    databases: bool = False
    topics: bool = False
    acls: bool = False
    user_levels: list[str] | None = None
    backups: bool = False
    point_in_time: bool = False
    point_in_time_precision: str | None = None
    restore_topics: bool = False
    read_host: bool = False
    failovers: bool = False
    switchover: bool = False
    allowed_cidrs: bool = False
    schema_registry: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> ManagedDatabaseEngineFeatures:
        result: ManagedDatabaseEngineFeatures = _simple(cls, data)
        return result


@dataclass
class ManagedDatabaseEngineBackupRetention:
    """Range of days backups are kept for an engine."""

    min: int = 0
    max: int = 0
    default: int = 0

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> ManagedDatabaseEngineBackupRetention:
        result: ManagedDatabaseEngineBackupRetention = _simple(cls, data)
        return result


@dataclass
class ManagedDatabaseEngineConfigParam:
    """A tunable parameter of an engine.

    max is None when it depends on the plan (max_from_plan: vcpu, ram_0.6 or disk_0.8); also_allow lists the values
    accepted besides the range.
    """

    type: str = ""
    default: int | float | str | None = None
    min: int | float | str | None = None
    max: int | float | str | None = None
    enum: list[int | float | str] | None = None
    decimals: int | None = None
    max_length: int | None = None
    max_from_plan: str | None = None
    also_allow: list[int] | None = None
    requires_restart: bool = False
    description: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> ManagedDatabaseEngineConfigParam:
        result: ManagedDatabaseEngineConfigParam = _simple(cls, data)
        return result


@dataclass
class ManagedDatabaseEngine:
    """A database engine: versions, topology, node counts, endpoints, features and tunable parameters.

    model is withprimary or leaderless; object_types lists the kinds of objects the API manages for it (database, user,
    topic, acl).
    """

    engine: str = ""
    label: str = ""
    versions: list[str] = field(default_factory=list)
    default_version: str | None = None
    topology: str = ""
    model: str = ""
    node_counts: list[int] = field(default_factory=list)
    default_port: int = 0
    endpoints: list[ManagedDatabaseEngineEndpoint] = field(default_factory=list)
    connection_options: dict[str, str] = field(default_factory=dict)
    features: ManagedDatabaseEngineFeatures = field(default_factory=ManagedDatabaseEngineFeatures)
    backup_retention: ManagedDatabaseEngineBackupRetention = field(default_factory=ManagedDatabaseEngineBackupRetention)
    config: dict[str, ManagedDatabaseEngineConfigParam] = field(default_factory=dict)
    object_types: list[str] = field(default_factory=list)
    alert_metrics: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ManagedDatabaseEngine:
        return cls(
            engine=data.get("engine", ""),
            label=data.get("label", ""),
            versions=list(data.get("versions") or []),
            default_version=data.get("default_version"),
            topology=data.get("topology", ""),
            model=data.get("model", ""),
            node_counts=list(data.get("node_counts") or []),
            default_port=data.get("default_port", 0),
            endpoints=[ManagedDatabaseEngineEndpoint.from_dict(e) for e in data.get("endpoints") or []],
            connection_options=dict(data.get("connection_options") or {}),
            features=ManagedDatabaseEngineFeatures.from_dict(data.get("features")),
            backup_retention=ManagedDatabaseEngineBackupRetention.from_dict(data.get("backup_retention")),
            config={k: ManagedDatabaseEngineConfigParam.from_dict(v) for k, v in (data.get("config") or {}).items()},
            object_types=list(data.get("object_types") or []),
            alert_metrics=list(data.get("alert_metrics") or []),
        )


# ── Backups and restores ─────────────────────────────────────────


@dataclass
class ManagedDatabaseBackupResponse:
    """Confirms that an on-demand backup was started."""

    detail: str = ""
    uuid: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ManagedDatabaseBackupResponse:
        result: ManagedDatabaseBackupResponse = _simple(cls, data)
        return result


@dataclass
class RestoreManagedDatabaseRequest:
    """Creates a new database from the backups of an existing one; the original is never touched."""

    name: str
    """Name of the new database."""
    restore_to_time: str | None = None
    """ISO 8601, UTC without offset. PostgreSQL and MySQL restore to the exact second, Valkey to the last backup at or
    before it, Apache Kafka to the copy cycle closest to it (about 5 minutes); ClickHouse does not restore to a
    moment and always uses the latest backup. None restores the most recent data."""
    restore_topics: list[str] | None = None
    """Kafka only: the topics to bring (at most 100, no repeats). None brings every topic."""
    project_id: int | None = None
    """Defaults to the original's."""
    plan_uuid: str | None = None
    """Defaults to the original's; it needs the same engine and location, with at least the original's disk."""

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"name": self.name}
        if self.restore_to_time is not None:
            d["restore_to_time"] = self.restore_to_time
        if self.restore_topics is not None:
            d["restore_topics"] = self.restore_topics
        if self.project_id is not None:
            d["project_id"] = self.project_id
        if self.plan_uuid is not None:
            d["plan_uuid"] = self.plan_uuid
        return d


# ── Apache Kafka topics and ACL rules ────────────────────────────


@dataclass
class ManagedDatabaseTopic:
    """An Apache Kafka topic.

    source is managed (created through the API) or external (created with your own Kafka client and adopted); status
    is pending, active, error or deleting; replication_factor is the number of servers.
    """

    uuid: str = ""
    name: str = ""
    partitions: int = 0
    replication_factor: int = 0
    retention_ms: int | None = None
    retention_bytes: int | None = None
    cleanup_policy: str = ""
    max_message_bytes: int | None = None
    source: str = ""
    status: str = ""
    created_at: str | None = None
    updated_at: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ManagedDatabaseTopic:
        result: ManagedDatabaseTopic = _simple(cls, data)
        return result


@dataclass
class CreateManagedDatabaseTopicRequest:
    """Creates a topic. A None optional field leaves the default."""

    name: str
    """1 to 249 letters, digits, ".", "_" or "-"."""
    partitions: int
    """From 1 to the cap of the plan."""
    retention_ms: int | None = None
    """From 3600000 (1 hour) to 31536000000 (365 days)."""
    retention_bytes: int | None = None
    """Per partition and replica, at least 1048576."""
    cleanup_policy: str | None = None
    """delete (default), compact or compact,delete."""
    max_message_bytes: int | None = None
    """From 1024 to 16777216."""

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"name": self.name, "partitions": self.partitions}
        if self.retention_ms is not None:
            d["retention_ms"] = self.retention_ms
        if self.retention_bytes is not None:
            d["retention_bytes"] = self.retention_bytes
        if self.cleanup_policy is not None:
            d["cleanup_policy"] = self.cleanup_policy
        if self.max_message_bytes is not None:
            d["max_message_bytes"] = self.max_message_bytes
        return d


_TOPIC_RESETTABLE = ("retention_ms", "retention_bytes", "max_message_bytes")


@dataclass
class UpdateManagedDatabaseTopicRequest:
    """Changes a topic; set at least one field. Partitions can only grow."""

    partitions: int | None = None
    retention_ms: int | None = None
    retention_bytes: int | None = None
    cleanup_policy: str | None = None
    max_message_bytes: int | None = None
    reset_to_default: list[str] | None = None
    """Settings to put back to the default of the cluster (retention_ms, retention_bytes or max_message_bytes); each
    is sent as an explicit null."""

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {}
        if self.partitions is not None:
            d["partitions"] = self.partitions
        if self.retention_ms is not None:
            d["retention_ms"] = self.retention_ms
        if self.retention_bytes is not None:
            d["retention_bytes"] = self.retention_bytes
        if self.cleanup_policy is not None:
            d["cleanup_policy"] = self.cleanup_policy
        if self.max_message_bytes is not None:
            d["max_message_bytes"] = self.max_message_bytes
        for name in self.reset_to_default or []:
            if name not in _TOPIC_RESETTABLE:
                raise ValueError(f"reset_to_default: {name!r} cannot be reset")
            d.setdefault(name, None)
        return d


@dataclass
class ManagedDatabaseTopicChange:
    """Response of a topic creation, change or deletion, applied in the background: follow status."""

    detail: str = ""
    uuid: str = ""
    name: str = ""
    status: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ManagedDatabaseTopicChange:
        result: ManagedDatabaseTopicChange = _simple(cls, data)
        return result


@dataclass
class ManagedDatabaseACL:
    """An Apache Kafka access rule.

    role is producer, consumer, producer_consumer or admin; the pattern types are literal or prefixed. A None group
    pattern means the same type and pattern as the topic's. status is pending, active, error or deleting.

    admin is producer_consumer plus reading the configuration of the matching topics and deleting their consumer
    groups; it does not create, change or delete topics (use the topic methods). With a prefixed pattern every role
    but consumer can also create topics under the prefix with its own Kafka client.
    """

    uuid: str = ""
    user_uuid: str = ""
    role: str = ""
    topic_pattern_type: str = ""
    topic_pattern: str = ""
    group_pattern_type: str | None = None
    group_pattern: str | None = None
    status: str = ""
    created_at: str | None = None
    updated_at: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ManagedDatabaseACL:
        result: ManagedDatabaseACL = _simple(cls, data)
        return result


@dataclass
class CreateManagedDatabaseACLRequest:
    """Creates an access rule of a user on topics and, for the roles that read, on consumer groups.

    topic_pattern is a topic name (literal) or its start (prefixed), 1 to 249 letters, digits, ".", "_" and "-"; a
    single "*" with literal means every topic. group_pattern_type and group_pattern only apply to consumer,
    producer_consumer and admin; leave both None to use the topic pattern.
    """

    user_uuid: str
    role: str
    topic_pattern_type: str
    topic_pattern: str
    group_pattern_type: str | None = None
    group_pattern: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "user_uuid": self.user_uuid,
            "role": self.role,
            "topic_pattern_type": self.topic_pattern_type,
            "topic_pattern": self.topic_pattern,
        }
        if self.group_pattern_type is not None:
            d["group_pattern_type"] = self.group_pattern_type
        if self.group_pattern is not None:
            d["group_pattern"] = self.group_pattern
        return d


@dataclass
class ManagedDatabaseACLCreated:
    """Response of an ACL rule creation, applied in the background: follow status."""

    detail: str = ""
    uuid: str = ""
    status: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ManagedDatabaseACLCreated:
        result: ManagedDatabaseACLCreated = _simple(cls, data)
        return result
