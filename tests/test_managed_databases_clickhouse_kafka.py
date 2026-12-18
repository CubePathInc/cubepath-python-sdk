from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from cubepath import CubePathClient
from cubepath.models import (
    CreateManagedDatabaseACLRequest,
    CreateManagedDatabaseRequest,
    CreateManagedDatabaseTopicRequest,
    CreateManagedDatabaseUserRequest,
    ManagedDatabaseBackupConfig,
    RestoreManagedDatabaseRequest,
    UpdateManagedDatabaseRequest,
    UpdateManagedDatabaseTopicRequest,
    UpdateManagedDatabaseUserRequest,
)


def make_client(responses: dict[str, Any]) -> tuple[CubePathClient, list[httpx.Request]]:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json=responses.get(f"{request.method} {request.url.path}", {}))

    client = CubePathClient(
        "test-token",
        base_url="https://api.test",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        rate_limit_interval=0,
        max_retries=0,
    )
    return client, calls


def body(request: httpx.Request) -> Any:
    return json.loads(request.content)


def test_engines_decode() -> None:
    client, calls = make_client(
        {
            "GET /managed-databases/engines": [
                {
                    "engine": "kafka",
                    "label": "Apache Kafka",
                    "versions": ["4.0"],
                    "default_version": "4.0",
                    "topology": "kraft",
                    "model": "leaderless",
                    "node_counts": [1, 3],
                    "default_port": 9093,
                    "endpoints": [
                        {"name": "broker-<ordinal>", "role": "broker", "protocol": "kafka", "port": 9093, "tls": True}
                    ],
                    "connection_options": {"security_protocol": "SASL_SSL"},
                    "features": {
                        "topics": True,
                        "acls": True,
                        "user_levels": None,
                        "point_in_time": True,
                        "point_in_time_precision": "5 minutes",
                        "restore_topics": True,
                        "allowed_cidrs": True,
                        "schema_registry": True,
                    },
                    "backup_retention": {"min": 1, "max": 25, "default": 7},
                    "config": {
                        "num_partitions": {"type": "int", "default": 3, "min": 1, "max": None, "max_from_plan": "vcpu"}
                    },
                    "object_types": ["user", "topic", "acl"],
                    "alert_metrics": ["lag_max"],
                }
            ]
        }
    )
    (engine,) = client.managed_databases.list_engines()
    assert calls[0].url.path == "/managed-databases/engines"
    assert engine.model == "leaderless" and engine.node_counts == [1, 3]
    assert engine.features.topics and engine.features.user_levels is None and engine.features.schema_registry
    assert engine.features.point_in_time_precision == "5 minutes"
    assert engine.backup_retention.max == 25
    assert engine.config["num_partitions"].max is None and engine.config["num_partitions"].max_from_plan == "vcpu"
    assert engine.endpoints[0].name == "broker-<ordinal>" and engine.object_types[2] == "acl"


def test_credentials_endpoints_and_detail_fields() -> None:
    client, _ = make_client(
        {
            "GET /managed-databases/m1/credentials": {
                "host": "k1.example",
                "read_host": None,
                "port": 9093,
                "username": "admin",
                "password": "x",
                "uri": "k1.example:9093",
                "endpoints": [
                    {
                        "name": "bootstrap",
                        "role": "bootstrap",
                        "protocol": "kafka",
                        "host": "k1.example",
                        "port": 9093,
                        "tls": True,
                    },
                    {
                        "name": "broker-1",
                        "role": "broker",
                        "protocol": "kafka",
                        "host": "b1.example",
                        "port": 9093,
                        "tls": True,
                    },
                ],
                "connection_options": {"security_protocol": "SASL_SSL", "sasl_mechanism": "SCRAM-SHA-512"},
            },
            "GET /managed-databases/m1": {
                "uuid": "m1",
                "engine": "kafka",
                "version": "4.0",
                "engine_version": "4.0.1",
                "backup_hour_utc": 3,
                "read_host": None,
                "allowed_cidrs": ["203.0.113.0/24"],
                "allowed_cidr_lists": ["l1"],
                "allowed_cidrs_effective": ["203.0.113.0/24", "198.51.100.7"],
                "restore_report": {
                    "summary": "1 topic restored, 1 gap",
                    "topics": [
                        {
                            "name": "orders",
                            "records": 1200,
                            "retention_ms_original": 3600000,
                            "retention_ms_final": 86400000,
                            "retention_extended": True,
                            "gaps": [{"partition": 0, "from_offset": 10, "to_offset": 20}],
                        },
                        {"name": "logs"},
                    ],
                    "warnings": ["a gap in orders"],
                },
                "plan": {
                    "uuid": "p1",
                    "versions": ["4.0"],
                    "limits": {"max_partitions": 300, "producer_byte_rate": None},
                },
            },
        }
    )
    creds = client.managed_databases.get_credentials("m1")
    assert creds.read_host is None and creds.endpoints[1].role == "broker" and creds.endpoints[1].tls
    assert creds.connection_options["sasl_mechanism"] == "SCRAM-SHA-512"
    db = client.managed_databases.get("m1")
    assert db.allowed_cidr_lists == ["l1"] and db.allowed_cidrs_effective == ["203.0.113.0/24", "198.51.100.7"]
    assert db.allowed_cidrs == ["203.0.113.0/24"] and db.engine_version == "4.0.1" and db.backup_hour_utc == 3
    report = db.restore_report
    assert report is not None and report.summary == "1 topic restored, 1 gap" and report.warnings == ["a gap in orders"]
    orders, logs = report.topics
    assert (orders.name, orders.records, orders.retention_ms_original, orders.retention_ms_final) == (
        "orders",
        1200,
        3600000,
        86400000,
    )
    assert orders.retention_extended and (orders.gaps[0].partition, orders.gaps[0].to_offset) == (0, 20)
    assert logs.records is None and logs.gaps == [] and not logs.retention_extended
    assert db.read_host is None
    assert db.plan.versions == ["4.0"] and db.plan.limits == {"max_partitions": 300, "producer_byte_rate": None}


def test_create_update_scale_restore_bodies() -> None:
    client, calls = make_client(
        {
            "POST /managed-databases/m1/restore": {"uuid": "m2", "status": "provisioning"},
            "POST /managed-databases/m1/backups": {"detail": "ok", "uuid": "m1"},
        }
    )
    md = client.managed_databases
    md.create(
        CreateManagedDatabaseRequest(
            project_id=1,
            name="events",
            engine="kafka",
            version="4.0",
            plan_uuid="p1",
            replicas=1,
            backup=ManagedDatabaseBackupConfig(),
            allowed_cidrs=["203.0.113.0/24"],
            allowed_cidr_lists=["l1"],
        )
    )
    assert body(calls[0]) == {
        "project_id": 1,
        "name": "events",
        "engine": "kafka",
        "version": "4.0",
        "plan_uuid": "p1",
        "replicas": 1,
        "backup": {"retention_days": 7},
        "allowed_cidrs": ["203.0.113.0/24"],
        "allowed_cidr_lists": ["l1"],
    }

    md.update("m1", UpdateManagedDatabaseRequest(allowed_cidrs=["198.51.100.0/24"]))
    assert calls[1].method == "PATCH" and body(calls[1]) == {"allowed_cidrs": ["198.51.100.0/24"]}
    md.update("m1", UpdateManagedDatabaseRequest(open_to_any_address=True))
    assert body(calls[2]) == {"allowed_cidrs": None, "allowed_cidr_lists": None}
    md.update("m1", UpdateManagedDatabaseRequest(label="x"))
    assert "allowed_cidrs" not in body(calls[3]) and "allowed_cidr_lists" not in body(calls[3])
    md.update("m1", UpdateManagedDatabaseRequest(allowed_cidr_lists=[]))
    assert body(calls[4]) == {"allowed_cidr_lists": []}

    md.scale("m1", replicas=1, confirm_data_redundancy_loss=True)
    assert body(calls[5]) == {"replicas": 1, "confirm_data_redundancy_loss": True}
    md.scale("m1", replicas=3)
    assert body(calls[6]) == {"replicas": 3}

    assert md.backup("m1").uuid == "m1"
    assert calls[7].method == "POST" and calls[7].url.path == "/managed-databases/m1/backups"
    restored = md.restore(
        "m1",
        RestoreManagedDatabaseRequest(name="copy", restore_to_time="2026-12-01T10:00:00", restore_topics=["a", "b"]),
    )
    assert restored.uuid == "m2"
    assert calls[8].url.path == "/managed-databases/m1/restore"
    assert body(calls[8]) == {"name": "copy", "restore_to_time": "2026-12-01T10:00:00", "restore_topics": ["a", "b"]}
    md.restore("m1", RestoreManagedDatabaseRequest(name="copy"))
    assert body(calls[9]) == {"name": "copy"}


def test_users_access() -> None:
    client, calls = make_client(
        {
            "GET /managed-databases/m1/users": [
                {
                    "uuid": "u1",
                    "username": "app",
                    "status": "active",
                    "access_level": "read",
                    "database_scope": ["a", "b"],
                    "password_managed": False,
                }
            ],
            "PATCH /managed-databases/m1/users/u1": {
                "detail": "ok",
                "uuid": "u1",
                "username": "app",
                "status": "pending",
                "notice": None,
            },
        }
    )
    md = client.managed_databases
    user = md.list_users("m1")[0]
    assert user.access_level == "read" and user.database_scope == ["a", "b"] and user.password_managed is False
    md.create_user("m1", CreateManagedDatabaseUserRequest(username="ro", access_level="read", database_scope=["a"]))
    assert body(calls[1]) == {"username": "ro", "access_level": "read", "database_scope": ["a"]}
    changed = md.update_user("m1", "u1", UpdateManagedDatabaseUserRequest(access_level="admin", database_scope=["x"]))
    assert changed.status == "pending" and calls[2].method == "PATCH"
    assert body(calls[2]) == {"access_level": "admin", "database_scope": ["x"]}
    md.update_user("m1", "u1", UpdateManagedDatabaseUserRequest(all_databases=True))
    assert body(calls[3]) == {"database_scope": None}
    with pytest.raises(ValueError):
        md.update_user("m1", "u1", UpdateManagedDatabaseUserRequest())


def test_topics() -> None:
    client, calls = make_client(
        {
            "GET /managed-databases/m1/topics": [
                {
                    "uuid": "t1",
                    "name": "orders",
                    "partitions": 3,
                    "replication_factor": 1,
                    "retention_ms": None,
                    "retention_bytes": 1048576,
                    "cleanup_policy": "delete",
                    "max_message_bytes": None,
                    "source": "external",
                    "status": "active",
                    "created_at": "2026-12-01T10:00:00",
                    "updated_at": None,
                }
            ],
            "POST /managed-databases/m1/topics": {"detail": "ok", "uuid": "t2", "name": "logs", "status": "pending"},
            "DELETE /managed-databases/m1/topics/t2": {
                "detail": "ok",
                "uuid": "t2",
                "name": "logs",
                "status": "deleting",
            },
        }
    )
    md = client.managed_databases
    topic = md.list_topics("m1")[0]
    assert topic.retention_ms is None and topic.retention_bytes == 1048576 and topic.source == "external"
    created = md.create_topic("m1", CreateManagedDatabaseTopicRequest(name="logs", partitions=3, retention_ms=3600000))
    assert created.status == "pending" and body(calls[1]) == {"name": "logs", "partitions": 3, "retention_ms": 3600000}
    md.update_topic("m1", "t2", UpdateManagedDatabaseTopicRequest(partitions=6, reset_to_default=["retention_ms"]))
    assert calls[2].method == "PATCH" and calls[2].url.path == "/managed-databases/m1/topics/t2"
    assert body(calls[2]) == {"partitions": 6, "retention_ms": None}
    assert md.delete_topic("m1", "t2").status == "deleting"
    with pytest.raises(ValueError):
        md.update_topic("m1", "t2", UpdateManagedDatabaseTopicRequest(reset_to_default=["partitions"]))


def test_acls() -> None:
    client, calls = make_client(
        {
            "GET /managed-databases/m1/acls": [
                {
                    "uuid": "a1",
                    "user_uuid": "u1",
                    "role": "producer",
                    "topic_pattern_type": "literal",
                    "topic_pattern": "*",
                    "group_pattern_type": None,
                    "group_pattern": None,
                    "status": "pending",
                }
            ],
            "POST /managed-databases/m1/acls": {"detail": "ok", "uuid": "a2", "status": "pending"},
        }
    )
    md = client.managed_databases
    acl = md.list_acls("m1")[0]
    assert acl.topic_pattern == "*" and acl.group_pattern is None and acl.status == "pending"
    created = md.create_acl(
        "m1",
        CreateManagedDatabaseACLRequest(
            user_uuid="u1",
            role="consumer",
            topic_pattern_type="prefixed",
            topic_pattern="orders.",
            group_pattern_type="literal",
            group_pattern="g",
        ),
    )
    assert created.uuid == "a2"
    assert body(calls[1]) == {
        "user_uuid": "u1",
        "role": "consumer",
        "topic_pattern_type": "prefixed",
        "topic_pattern": "orders.",
        "group_pattern_type": "literal",
        "group_pattern": "g",
    }
    md.delete_acl("m1", "a2")
    assert calls[2].method == "DELETE" and calls[2].url.path == "/managed-databases/m1/acls/a2"


def test_restore_report_is_none_when_the_instance_is_not_a_restore() -> None:
    client, _ = make_client({"GET /managed-databases/m1": {"uuid": "m1", "engine": "kafka", "restore_report": None}})
    assert client.managed_databases.get("m1").restore_report is None


def test_credentials_schema_registry_url() -> None:
    client, _ = make_client(
        {
            "GET /managed-databases/m1/credentials": {
                "host": "k1.example",
                "port": 9092,
                "username": "admin",
                "password": "x",
                "uri": "k1.example:9092",
                "endpoints": [
                    {"name": "bootstrap", "role": "bootstrap", "protocol": "kafka", "host": "k1.example", "port": 9092},
                    {
                        "name": "schema-registry",
                        "role": "schema_registry",
                        "protocol": "https",
                        "host": "k1.example",
                        "port": 8081,
                        "tls": True,
                    },
                ],
                "connection_options": {},
            },
        }
    )
    creds = client.managed_databases.get_credentials("m1")
    assert creds.schema_registry_url == "https://k1.example:8081"
    creds.endpoints = creds.endpoints[:1]
    assert creds.schema_registry_url is None
