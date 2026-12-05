from __future__ import annotations

import httpx
import pytest

from cubepath import CubePathClient
from cubepath.exceptions import APIError
from cubepath.models import KubernetesCluster


def make_client(handler, max_retries: int = 0) -> CubePathClient:
    return CubePathClient(
        "test-token",
        base_url="https://api.test",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        rate_limit_interval=0,
        max_retries=max_retries,
        retry_wait_min=0,
        retry_wait_max=0,
    )


def test_regenerate_kubeconfig():
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(
            202, json={"detail": "Kubeconfig regeneration started", "mode": "regenerate", "base_generation": 3}
        )

    out = make_client(handler).kubernetes.regenerate_kubeconfig("k1")
    assert calls[0].method == "POST" and calls[0].url.path == "/kubernetes/k1/kubeconfig/regenerate"
    assert calls[0].content == b""
    assert (out.detail, out.mode, out.base_generation) == ("Kubeconfig regeneration started", "regenerate", 3)


def test_regenerate_kubeconfig_cooldown_not_retried():
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(429, json={"detail": "cooldown"}, headers={"Retry-After": "540"})

    with pytest.raises(APIError) as exc:
        make_client(handler, max_retries=3).kubernetes.regenerate_kubeconfig("k1")
    assert exc.value.is_rate_limited() and exc.value.retry_after == 540
    assert len(calls) == 1


def test_retry_after_absent():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(409, json={"detail": "busy"})

    with pytest.raises(APIError) as exc:
        make_client(handler).kubernetes.regenerate_kubeconfig("k1")
    assert exc.value.is_conflict() and exc.value.retry_after is None


def test_cluster_credential():
    c = KubernetesCluster.from_dict(
        {
            "uuid": "k1",
            "credential": {
                "generation": 4,
                "issued_at": "2026-12-05T10:00:00Z",
                "expires_at": None,
                "regenerating": False,
                "revoke_pending": True,
                "legacy_valid_until": None,
            },
        }
    )
    assert c.credential is not None
    assert c.credential.generation == 4 and c.credential.issued_at == "2026-12-05T10:00:00Z"
    assert c.credential.expires_at is None and c.credential.revoke_pending and not c.credential.regenerating
    assert KubernetesCluster.from_dict({}).credential is None


def _poll_client(bodies: list[dict]) -> CubePathClient:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=bodies.pop(0) if len(bodies) > 1 else bodies[0])

    return make_client(handler)


def test_wait_done():
    client = _poll_client(
        [
            {"uuid": "k1", "credential": {"generation": 3, "regenerating": True}},
            {"uuid": "k1", "credential": {"generation": 4, "regenerating": False}},
        ]
    )
    cluster = client.kubernetes.wait_kubeconfig_regenerated("k1", 3, interval=0)
    assert cluster.credential is not None and cluster.credential.generation == 4


def test_wait_failed():
    client = _poll_client([{"uuid": "k1", "credential": {"generation": 3, "regenerating": False}}])
    with pytest.raises(RuntimeError):
        client.kubernetes.wait_kubeconfig_regenerated("k1", 3, interval=0)


def test_wait_timeout():
    client = _poll_client([{"uuid": "k1", "credential": {"generation": 3, "regenerating": True}}])
    with pytest.raises(TimeoutError):
        client.kubernetes.wait_kubeconfig_regenerated("k1", 3, timeout=0.05, interval=0.01)
