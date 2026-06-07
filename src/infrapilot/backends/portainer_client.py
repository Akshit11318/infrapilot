"""Thin async HTTP client over the Portainer REST API.

Portainer proxies BOTH the Docker Engine API and the raw Kubernetes API under one auth,
so this single client covers Docker containers and K8s pods. Read-only: only GET calls.
"""

from __future__ import annotations

from typing import Any

import httpx

from .base import EnvUnavailable, MetricsUnavailable, WorkloadNotFound


def demux_docker_logs(data: bytes) -> str:
    """De-multiplex a Docker log stream.

    Non-TTY container logs are framed: ``[stream(1)][000][size(4, big-endian)][payload]``.
    TTY logs are raw. We parse frames if the whole buffer parses cleanly, else decode raw.
    """
    out: list[bytes] = []
    i = 0
    n = len(data)
    while i + 8 <= n:
        stream_type = data[i]
        if stream_type not in (0, 1, 2):
            break
        size = int.from_bytes(data[i + 4 : i + 8], "big")
        if i + 8 + size > n:
            break
        out.append(data[i + 8 : i + 8 + size])
        i += 8 + size
    if out and i == n:
        return b"".join(out).decode("utf-8", errors="replace")
    return data.decode("utf-8", errors="replace")


class PortainerClient:
    """Async wrapper around the Portainer API. One method per endpoint we need."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        verify: bool = False,
        timeout: float = 20.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            verify=verify,
            timeout=timeout,
            headers={"X-API-Key": api_key},
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    # --- low-level helpers ---
    async def _get(self, path: str, params: dict[str, Any] | None = None) -> httpx.Response:
        try:
            resp = await self._client.get(path, params=params)
        except httpx.HTTPError as exc:  # connect/timeout/etc.
            raise EnvUnavailable(f"cannot reach Portainer at {self.base_url}: {exc}") from exc
        if resp.status_code == 404:
            raise WorkloadNotFound(f"not found: {path}")
        if resp.status_code >= 400:
            raise EnvUnavailable(
                f"Portainer returned {resp.status_code} for {path}: {resp.text[:200]}"
            )
        return resp

    async def _get_json(self, path: str, params: dict[str, Any] | None = None) -> Any:
        return (await self._get(path, params)).json()

    def _docker(self, env_id: int, suffix: str) -> str:
        return f"/api/endpoints/{env_id}/docker{suffix}"

    def _k8s(self, env_id: int, suffix: str) -> str:
        return f"/api/endpoints/{env_id}/kubernetes{suffix}"

    # --- environments ---
    async def list_endpoints(self) -> list[dict[str, Any]]:
        data = await self._get_json("/api/endpoints")
        return list(data) if isinstance(data, list) else []

    # --- Docker proxy ---
    async def docker_containers(self, env_id: int, *, all: bool = True) -> list[dict[str, Any]]:
        data = await self._get_json(
            self._docker(env_id, "/containers/json"), {"all": 1 if all else 0}
        )
        return list(data) if isinstance(data, list) else []

    async def docker_inspect(self, env_id: int, cid: str) -> dict[str, Any]:
        return dict(await self._get_json(self._docker(env_id, f"/containers/{cid}/json")))

    async def docker_logs(self, env_id: int, cid: str, *, tail: int = 200) -> str:
        resp = await self._get(
            self._docker(env_id, f"/containers/{cid}/logs"),
            {"stdout": 1, "stderr": 1, "tail": tail, "timestamps": 0},
        )
        return demux_docker_logs(resp.content)

    async def docker_stats(self, env_id: int, cid: str) -> dict[str, Any]:
        return dict(
            await self._get_json(
                self._docker(env_id, f"/containers/{cid}/stats"), {"stream": "false"}
            )
        )

    async def docker_events(self, env_id: int, *, since: int, until: int) -> list[dict[str, Any]]:
        resp = await self._get(self._docker(env_id, "/events"), {"since": since, "until": until})
        events: list[dict[str, Any]] = []
        for line in resp.text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                import json

                events.append(json.loads(line))
            except ValueError:
                continue
        return events

    async def docker_images(self, env_id: int) -> list[dict[str, Any]]:
        data = await self._get_json(self._docker(env_id, "/images/json"))
        return list(data) if isinstance(data, list) else []

    # --- Kubernetes proxy (raw kube-apiserver) ---
    async def k8s_pods(self, env_id: int, namespace: str | None = None) -> dict[str, Any]:
        if namespace:
            path = self._k8s(env_id, f"/api/v1/namespaces/{namespace}/pods")
        else:
            path = self._k8s(env_id, "/api/v1/pods")
        return dict(await self._get_json(path))

    async def k8s_pod(self, env_id: int, namespace: str, name: str) -> dict[str, Any]:
        return dict(
            await self._get_json(self._k8s(env_id, f"/api/v1/namespaces/{namespace}/pods/{name}"))
        )

    async def k8s_pod_logs(
        self,
        env_id: int,
        namespace: str,
        name: str,
        *,
        container: str | None = None,
        tail: int = 200,
        previous: bool = False,
    ) -> str:
        params: dict[str, Any] = {"tailLines": tail, "previous": str(previous).lower()}
        if container:
            params["container"] = container
        resp = await self._get(
            self._k8s(env_id, f"/api/v1/namespaces/{namespace}/pods/{name}/log"), params
        )
        return resp.text

    async def k8s_events(self, env_id: int, namespace: str) -> dict[str, Any]:
        return dict(
            await self._get_json(self._k8s(env_id, f"/api/v1/namespaces/{namespace}/events"))
        )

    async def k8s_pod_metrics(self, env_id: int, namespace: str) -> dict[str, Any]:
        path = self._k8s(env_id, f"/apis/metrics.k8s.io/v1beta1/namespaces/{namespace}/pods")
        try:
            resp = await self._client.get(path)
        except httpx.HTTPError as exc:
            raise EnvUnavailable(f"cannot reach Portainer: {exc}") from exc
        if resp.status_code in (404, 503):
            raise MetricsUnavailable("metrics-server not installed / metrics API unavailable")
        if resp.status_code >= 400:
            raise EnvUnavailable(
                f"Portainer returned {resp.status_code} for metrics: {resp.text[:200]}"
            )
        return dict(resp.json())
