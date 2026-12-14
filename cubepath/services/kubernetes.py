from __future__ import annotations

import builtins
import time
from typing import TYPE_CHECKING, Any

from cubepath.models.kubernetes import (
    CreateKubernetesClusterRequest,
    CreateNodePoolRequest,
    InstallAddonRequest,
    InstalledAddon,
    KubeconfigRegenerateResult,
    KubernetesAddon,
    KubernetesCluster,
    KubernetesClusterResponse,
    KubernetesLB,
    KubernetesMetrics,
    KubernetesPlan,
    KubernetesVersion,
    NodePool,
    NodePoolResponse,
    UpdateKubernetesClusterRequest,
    UpdateNodePoolRequest,
)
from cubepath.services import _graphql as _gql

if TYPE_CHECKING:
    from cubepath.client import CubePathClient


class KubernetesService:
    def __init__(self, client: CubePathClient) -> None:
        self._client = client

    # ── Clusters ─────────────────────────────────────────────────

    def list_versions(self) -> list[KubernetesVersion]:
        data: list[dict[str, Any]] = self._client.get("/kubernetes/versions")
        return [KubernetesVersion.from_dict(v) for v in data]

    def list_plans(self, version: str) -> list[KubernetesPlan]:
        data: list[dict[str, Any]] = self._client.get("/kubernetes/plans", params={"version": version})
        return [KubernetesPlan.from_dict(p) for p in data]

    def list(self) -> list[KubernetesCluster]:
        data: list[dict[str, Any]] = self._client.get("/kubernetes/")
        return [KubernetesCluster.from_dict(c) for c in data]

    def get(self, cluster_uuid: str) -> KubernetesCluster:
        data: dict[str, Any] = self._client.get(f"/kubernetes/{cluster_uuid}")
        return KubernetesCluster.from_dict(data)

    def create(self, req: CreateKubernetesClusterRequest) -> KubernetesClusterResponse:
        data: dict[str, Any] = self._client.post("/kubernetes/", json=req.to_dict())
        return KubernetesClusterResponse.from_dict(data)

    def update(self, cluster_uuid: str, req: UpdateKubernetesClusterRequest) -> None:
        self._client.patch(f"/kubernetes/{cluster_uuid}", json=req.to_dict())

    def delete(self, cluster_uuid: str) -> None:
        self._client.delete(f"/kubernetes/{cluster_uuid}")

    def get_kubeconfig(self, cluster_uuid: str) -> str:
        data: bytes = self._client.get_raw(f"/kubernetes/{cluster_uuid}/kubeconfig")
        return data.decode()

    def regenerate_kubeconfig(self, cluster_uuid: str) -> KubeconfigRegenerateResult:
        """Issue a new client certificate (generation N+1) and revoke the previous one within seconds.

        WARNING: every tool still using the old kubeconfig stops working and a security email is sent.
        The request is accepted (202) and runs in the background; see :meth:`wait_kubeconfig_regenerated`.
        It is sent once and never retried. A 429 (10-minute cooldown) raises :class:`APIError` with
        ``retry_after`` set.
        """
        data: dict[str, Any] = self._client.request(
            "POST", f"/kubernetes/{cluster_uuid}/kubeconfig/regenerate", retry=False
        )
        return KubeconfigRegenerateResult.from_dict(data)

    def wait_kubeconfig_regenerated(
        self,
        cluster_uuid: str,
        base_generation: int,
        *,
        timeout: float = 300.0,
        interval: float = 5.0,
    ) -> KubernetesCluster:
        """Poll the cluster until the regeneration finished.

        Returns the cluster once ``credential.regenerating`` is false and ``credential.generation`` is greater
        than *base_generation*. Raises ``RuntimeError`` if it is false and the generation did not advance
        (the regeneration failed) and ``TimeoutError`` after *timeout* seconds.
        """
        deadline = time.monotonic() + timeout
        while True:
            cluster = self.get(cluster_uuid)
            cred = cluster.credential
            if cred is not None and not cred.regenerating:
                if cred.generation > base_generation:
                    return cluster
                raise RuntimeError("kubeconfig regeneration failed: generation did not advance")
            if time.monotonic() >= deadline:
                raise TimeoutError("kubeconfig regeneration did not finish in time")
            time.sleep(interval)

    def move(self, cluster_uuid: str, project_id: str) -> None:
        self._client.post(f"/kubernetes/{cluster_uuid}/move", json={"project_id": project_id})

    def configure_protection(self, cluster_uuid: str, enabled: bool) -> None:
        """A protected cluster cannot be deleted."""
        self._client.post(f"/kubernetes/{cluster_uuid}/protection", json={"enabled": enabled})

    def get_metrics(self, cluster_uuid: str, time_range: str = "1h") -> KubernetesMetrics:
        """Ready nodes, pending and failed pods and API latency. time_range: 1h, 3h, 6h, 12h, 24h, 3d, 7d or 30d."""
        variables = _gql.k8s_variables(cluster_uuid, time_range)
        data = self._client.graphql(_gql.K8S_METRICS_DOCUMENT, variables)
        return KubernetesMetrics.from_dict(_gql.shape_k8s_metrics(data, cluster_uuid))

    def get_node_metrics(self, cluster_uuid: str, node_name: str, time_range: str = "1h") -> KubernetesMetrics:
        """Readiness, kubelet CPU and memory and the usage of the node's server (vps_* series).

        It reads every node of the cluster in one request (the schema has no way to ask for one node):
        with more than 8 nodes, 3h to 30d is refused with a 400 (QUERY_TOO_COMPLEX) and 1h still answers;
        with more than 22 nodes every range is refused. A failed or suspended server of another node does
        not fail it.
        """
        variables = _gql.k8s_variables(cluster_uuid, time_range)
        data = self._client.graphql(
            _gql.K8S_NODE_METRICS_DOCUMENT,
            variables,
            ignore=lambda error, partial: _gql.other_node_vps_refusal(error, partial, node_name),
        )
        return KubernetesMetrics.from_dict(_gql.shape_k8s_node_metrics(data, cluster_uuid, node_name))

    def list_load_balancers(self, cluster_uuid: str) -> builtins.list[KubernetesLB]:
        data = self._client.get(f"/kubernetes/{cluster_uuid}/loadbalancers")
        return [KubernetesLB.from_dict(lb) for lb in data]

    # ── Node Pools ───────────────────────────────────────────────

    def list_node_pools(self, cluster_uuid: str) -> builtins.list[NodePool]:
        data = self._client.get(f"/kubernetes/{cluster_uuid}/node-pools/")
        return [NodePool.from_dict(np) for np in data]

    def create_node_pool(self, cluster_uuid: str, req: CreateNodePoolRequest) -> NodePoolResponse:
        data: dict[str, Any] = self._client.post(
            f"/kubernetes/{cluster_uuid}/node-pools/",
            json=req.to_dict(),
        )
        return NodePoolResponse.from_dict(data)

    def update_node_pool(self, cluster_uuid: str, pool_uuid: str, req: UpdateNodePoolRequest) -> None:
        self._client.patch(f"/kubernetes/{cluster_uuid}/node-pools/{pool_uuid}", json=req.to_dict())

    def delete_node_pool(self, cluster_uuid: str, pool_uuid: str) -> None:
        self._client.delete(f"/kubernetes/{cluster_uuid}/node-pools/{pool_uuid}")

    def add_nodes(self, cluster_uuid: str, pool_uuid: str, count: int) -> None:
        self._client.post(
            f"/kubernetes/{cluster_uuid}/node-pools/{pool_uuid}/nodes",
            json={"count": count},
        )

    def remove_node(self, cluster_uuid: str, pool_uuid: str, vps_id: str) -> None:
        self._client.delete(f"/kubernetes/{cluster_uuid}/node-pools/{pool_uuid}/nodes/{vps_id}")

    # ── Addons ───────────────────────────────────────────────────

    def list_available_addons(self) -> builtins.list[KubernetesAddon]:
        data = self._client.get("/kubernetes/addons")
        return [KubernetesAddon.from_dict(a) for a in data]

    def get_addon(self, slug: str) -> KubernetesAddon:
        data: dict[str, Any] = self._client.get(f"/kubernetes/addons/{slug}")
        return KubernetesAddon.from_dict(data)

    def list_installed_addons(self, cluster_uuid: str) -> builtins.list[InstalledAddon]:
        data = self._client.get(f"/kubernetes/{cluster_uuid}/addons")
        return [InstalledAddon.from_dict(a) for a in data]

    def install_addon(self, cluster_uuid: str, slug: str, req: InstallAddonRequest | None = None) -> None:
        self._client.post(
            f"/kubernetes/{cluster_uuid}/addons/{slug}/install",
            json=req.to_dict() if req else {},
        )

    def uninstall_addon(self, cluster_uuid: str, addon_uuid: str) -> None:
        self._client.delete(f"/kubernetes/{cluster_uuid}/addons/{addon_uuid}")
