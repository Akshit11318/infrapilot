"""PortainerBackend: implements InfraBackend by mapping Portainer's proxied Docker and
Kubernetes JSON into the unified domain models.

The mapping functions are module-level and pure so they can be unit-tested offline.
"""

from __future__ import annotations

import re
import time
from typing import TYPE_CHECKING, Any

from .base import InfraBackend, WorkloadNotFound
from .models import (
    Environment,
    Image,
    InfraEvent,
    Workload,
    WorkloadDetail,
    WorkloadStats,
)
from .portainer_client import PortainerClient

# Portainer environment Type enum -> our kind
_K8S_TYPES = {5, 6, 7}

_EXIT_RE = re.compile(r"Exited \((-?\d+)\)")
_HEALTH_RE = re.compile(r"\((healthy|unhealthy|health: starting)\)")


# --------------------------------------------------------------------------- parsing
def parse_duration(value: str) -> int:
    """Parse a short duration like '15m', '2h', '30s' into seconds."""
    value = value.strip().lower()
    match = re.fullmatch(r"(\d+)([smh]?)", value)
    if not match:
        return 900
    amount = int(match.group(1))
    unit = match.group(2) or "s"
    return amount * {"s": 1, "m": 60, "h": 3600}[unit]


def parse_cpu_millicores(value: str) -> float:
    """Parse a Kubernetes CPU quantity into millicores (e.g. '10m' -> 10, '1' -> 1000)."""
    value = value.strip()
    if value.endswith("n"):
        return float(value[:-1]) / 1_000_000
    if value.endswith("u"):
        return float(value[:-1]) / 1_000
    if value.endswith("m"):
        return float(value[:-1])
    return float(value) * 1000


def parse_mem_bytes(value: str) -> int:
    """Parse a Kubernetes memory quantity into bytes (e.g. '52Mi', '512M', '1Gi')."""
    value = value.strip()
    units = {
        "Ki": 1024,
        "Mi": 1024**2,
        "Gi": 1024**3,
        "Ti": 1024**4,
        "K": 1000,
        "M": 1000**2,
        "G": 1000**3,
        "T": 1000**4,
    }
    for suffix, factor in units.items():
        if value.endswith(suffix):
            return int(float(value[: -len(suffix)]) * factor)
    try:
        return int(value)
    except ValueError:
        return 0


# --------------------------------------------------------------------------- mappers
def map_environment(ep: dict[str, Any]) -> Environment:
    type_ = int(ep.get("Type", 1))
    kind = "kubernetes" if type_ in _K8S_TYPES else "docker"
    status = "up" if int(ep.get("Status", 1)) == 1 else "down"
    return Environment(id=int(ep["Id"]), name=str(ep.get("Name", "")), kind=kind, status=status)


def _container_name(entry: dict[str, Any]) -> str:
    names = entry.get("Names") or []
    if names:
        return str(names[0]).lstrip("/")
    return str(entry.get("Id", ""))[:12]


def map_docker_container_summary(env_id: int, entry: dict[str, Any]) -> Workload:
    status = str(entry.get("Status", ""))
    state = str(entry.get("State", ""))
    exit_match = _EXIT_RE.search(status)
    exit_code = int(exit_match.group(1)) if exit_match else None
    health_match = _HEALTH_RE.search(status)
    health = health_match.group(1).replace("health: ", "") if health_match else None
    return Workload(
        env_id=env_id,
        kind="container",
        id=str(entry.get("Id", ""))[:12],
        name=_container_name(entry),
        namespace=None,
        image=str(entry.get("Image", "")),
        state=state,
        ready=state == "running",
        restart_count=0,
        exit_code=exit_code,
        reason=None,
        health=health,
        created_at=str(entry.get("Created", "")),
    )


def map_docker_container_detail(env_id: int, info: dict[str, Any]) -> WorkloadDetail:
    state = info.get("State", {}) or {}
    config = info.get("Config", {}) or {}
    host = info.get("HostConfig", {}) or {}
    health = (state.get("Health", {}) or {}).get("Status")
    oom = bool(state.get("OOMKilled"))
    exit_code = state.get("ExitCode")
    status = str(state.get("Status", ""))
    if oom:
        reason: str | None = "OOMKilled"
    elif health == "unhealthy":
        reason = "Unhealthy"
    elif status == "exited" and exit_code not in (0, None):
        reason = "Error"
    else:
        reason = None
    env = config.get("Env") or []
    env_keys = tuple(str(e).split("=", 1)[0] for e in env)
    mounts = tuple(
        f"{m.get('Source', '?')}->{m.get('Destination', '?')}" for m in (info.get("Mounts") or [])
    )
    cmd = tuple(str(c) for c in (config.get("Cmd") or []))
    mem = host.get("Memory") or 0
    nano = host.get("NanoCpus") or 0
    return WorkloadDetail(
        env_id=env_id,
        kind="container",
        id=str(info.get("Id", ""))[:12],
        name=str(info.get("Name", "")).lstrip("/"),
        namespace=None,
        image=str(config.get("Image", "")),
        state=status,
        ready=status == "running",
        restart_count=int(info.get("RestartCount", 0) or 0),
        exit_code=int(exit_code) if isinstance(exit_code, int) else None,
        reason=reason,
        health=health,
        created_at=str(info.get("Created", "")),
        mem_limit_bytes=int(mem) if mem else None,
        cpu_limit=f"{nano / 1e9:g} cpus" if nano else None,
        env_keys=env_keys,
        mounts=mounts,
        command=cmd,
        last_state=(str(state.get("Error")) or None) if state.get("Error") else None,
        conditions=(),
    )


def _pod_reason_and_exit(statuses: list[dict[str, Any]]) -> tuple[str | None, int | None]:
    for cs in statuses:
        st = cs.get("state", {}) or {}
        waiting = st.get("waiting") or {}
        if waiting.get("reason"):
            return str(waiting["reason"]), None
        terminated = st.get("terminated") or {}
        if terminated.get("reason") and terminated.get("reason") != "Completed":
            return str(terminated["reason"]), terminated.get("exitCode")
        last_term = (cs.get("lastState", {}) or {}).get("terminated") or {}
        if last_term.get("reason"):
            return str(last_term["reason"]), last_term.get("exitCode")
    return None, None


def map_k8s_pod_summary(env_id: int, pod: dict[str, Any]) -> Workload:
    meta = pod.get("metadata", {}) or {}
    spec = pod.get("spec", {}) or {}
    status = pod.get("status", {}) or {}
    containers = spec.get("containers") or [{}]
    statuses = status.get("containerStatuses") or []
    restart = sum(int(cs.get("restartCount", 0) or 0) for cs in statuses)
    ready = bool(statuses) and all(cs.get("ready") for cs in statuses)
    reason, exit_code = _pod_reason_and_exit(statuses)
    return Workload(
        env_id=env_id,
        kind="pod",
        id=str(meta.get("name", "")),
        name=str(meta.get("name", "")),
        namespace=str(meta.get("namespace", "default")),
        image=str(containers[0].get("image", "")),
        state=str(status.get("phase", "")),
        ready=ready,
        restart_count=restart,
        exit_code=exit_code,
        reason=reason,
        health=None,
        created_at=str(meta.get("creationTimestamp", "")),
    )


def map_k8s_pod_detail(env_id: int, pod: dict[str, Any]) -> WorkloadDetail:
    summary = map_k8s_pod_summary(env_id, pod)
    spec = pod.get("spec", {}) or {}
    status = pod.get("status", {}) or {}
    containers = spec.get("containers") or [{}]
    c0 = containers[0]
    limits = (c0.get("resources", {}) or {}).get("limits", {}) or {}
    mem_limit = parse_mem_bytes(str(limits["memory"])) if limits.get("memory") else None
    env_keys = tuple(str(e.get("name", "")) for e in (c0.get("env") or []))
    mounts = tuple(str(m.get("mountPath", "")) for m in (c0.get("volumeMounts") or []))
    command = tuple(str(x) for x in (c0.get("command") or []) + (c0.get("args") or []))
    statuses = status.get("containerStatuses") or []
    last_state = None
    if statuses:
        lt = (statuses[0].get("lastState", {}) or {}).get("terminated") or {}
        if lt:
            last_state = f"terminated: reason={lt.get('reason')} exit={lt.get('exitCode')}"
    conditions = tuple(
        f"{c.get('type')}={c.get('status')}" for c in (status.get("conditions") or [])
    )
    return WorkloadDetail(
        env_id=env_id,
        kind="pod",
        id=summary.id,
        name=summary.name,
        namespace=summary.namespace,
        image=summary.image,
        state=summary.state,
        ready=summary.ready,
        restart_count=summary.restart_count,
        exit_code=summary.exit_code,
        reason=summary.reason,
        health=None,
        created_at=summary.created_at,
        mem_limit_bytes=mem_limit,
        cpu_limit=str(limits.get("cpu")) if limits.get("cpu") else None,
        env_keys=env_keys,
        mounts=mounts,
        command=command,
        last_state=last_state,
        conditions=conditions,
    )


def map_docker_stats(env_id: int, cid: str, stats: dict[str, Any]) -> WorkloadStats:
    cpu = stats.get("cpu_stats", {}) or {}
    pre = stats.get("precpu_stats", {}) or {}
    cpu_total = (cpu.get("cpu_usage", {}) or {}).get("total_usage", 0) or 0
    pre_total = (pre.get("cpu_usage", {}) or {}).get("total_usage", 0) or 0
    system = cpu.get("system_cpu_usage", 0) or 0
    pre_system = pre.get("system_cpu_usage", 0) or 0
    online = cpu.get("online_cpus") or len(
        (cpu.get("cpu_usage", {}) or {}).get("percpu_usage") or [1]
    )
    cpu_delta = cpu_total - pre_total
    system_delta = system - pre_system
    percent = (
        (cpu_delta / system_delta) * online * 100.0 if system_delta > 0 and cpu_delta > 0 else 0.0
    )
    mem = stats.get("memory_stats", {}) or {}
    return WorkloadStats(
        env_id=env_id,
        workload_id=cid,
        cpu_value=round(percent, 2),
        cpu_unit="percent",
        mem_bytes=int(mem.get("usage", 0) or 0),
        mem_limit_bytes=int(mem["limit"]) if mem.get("limit") else None,
        source="docker",
    )


# --------------------------------------------------------------------------- backend
class PortainerBackend:
    """Read-only InfraBackend backed by a PortainerClient (Docker + Kubernetes)."""

    def __init__(self, client: PortainerClient) -> None:
        self._client = client
        self._env_kind: dict[int, str] = {}

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _ensure_env_kinds(self) -> None:
        if not self._env_kind:
            for ep in await self._client.list_endpoints():
                env = map_environment(ep)
                self._env_kind[env.id] = env.kind

    async def _kind(self, env_id: int) -> str:
        await self._ensure_env_kinds()
        return self._env_kind.get(env_id, "docker")

    async def list_environments(self) -> list[Environment]:
        envs = [map_environment(ep) for ep in await self._client.list_endpoints()]
        self._env_kind = {e.id: e.kind for e in envs}
        return envs

    async def list_workloads(
        self, env_id: int, *, namespace: str | None = None, all: bool = False
    ) -> list[Workload]:
        if await self._kind(env_id) == "kubernetes":
            pods = await self._client.k8s_pods(env_id, namespace)
            return [map_k8s_pod_summary(env_id, p) for p in pods.get("items", [])]
        entries = await self._client.docker_containers(env_id, all=all)
        return [map_docker_container_summary(env_id, e) for e in entries]

    async def inspect_workload(
        self, env_id: int, ref: str, *, namespace: str | None = None
    ) -> WorkloadDetail:
        if await self._kind(env_id) == "kubernetes":
            pod = await self._client.k8s_pod(env_id, namespace or "default", ref)
            return map_k8s_pod_detail(env_id, pod)
        info = await self._client.docker_inspect(env_id, ref)
        return map_docker_container_detail(env_id, info)

    async def get_logs(
        self,
        env_id: int,
        ref: str,
        *,
        namespace: str | None = None,
        container: str | None = None,
        tail: int = 200,
        previous: bool = False,
    ) -> str:
        if await self._kind(env_id) == "kubernetes":
            return await self._client.k8s_pod_logs(
                env_id,
                namespace or "default",
                ref,
                container=container,
                tail=tail,
                previous=previous,
            )
        return await self._client.docker_logs(env_id, ref, tail=tail)

    async def get_stats(
        self, env_id: int, ref: str, *, namespace: str | None = None
    ) -> WorkloadStats:
        if await self._kind(env_id) == "kubernetes":
            metrics = await self._client.k8s_pod_metrics(env_id, namespace or "default")
            for item in metrics.get("items", []):
                if (item.get("metadata", {}) or {}).get("name") == ref:
                    cpu = sum(
                        parse_cpu_millicores(str((c.get("usage", {}) or {}).get("cpu", "0")))
                        for c in item.get("containers", [])
                    )
                    mem = sum(
                        parse_mem_bytes(str((c.get("usage", {}) or {}).get("memory", "0")))
                        for c in item.get("containers", [])
                    )
                    return WorkloadStats(
                        env_id=env_id,
                        workload_id=ref,
                        cpu_value=round(cpu, 2),
                        cpu_unit="millicores",
                        mem_bytes=int(mem),
                        mem_limit_bytes=None,
                        source="metrics-server",
                    )
            raise WorkloadNotFound(f"no metrics for pod {ref!r}")
        stats = await self._client.docker_stats(env_id, ref)
        return map_docker_stats(env_id, ref, stats)

    async def get_events(
        self,
        env_id: int,
        *,
        namespace: str | None = None,
        ref: str | None = None,
        since: str = "15m",
        limit: int = 50,
    ) -> list[InfraEvent]:
        if await self._kind(env_id) == "kubernetes":
            raw = await self._client.k8s_events(env_id, namespace or "default")
            events: list[InfraEvent] = []
            for item in raw.get("items", []):
                obj = item.get("involvedObject", {}) or {}
                if ref and obj.get("name") != ref:
                    continue
                events.append(
                    InfraEvent(
                        time=str(item.get("lastTimestamp") or item.get("eventTime") or ""),
                        kind=str(item.get("type", "")),
                        reason=str(item.get("reason", "")),
                        message=str(item.get("message", "")),
                        actor=str(obj.get("name", "")),
                    )
                )
            return events[-limit:]
        now = int(time.time())
        raw_events = await self._client.docker_events(
            env_id, since=now - parse_duration(since), until=now
        )
        out: list[InfraEvent] = []
        for ev in raw_events:
            attrs = (ev.get("Actor", {}) or {}).get("Attributes", {}) or {}
            name = attrs.get("name", "")
            if ref and ref not in (name, (ev.get("Actor", {}) or {}).get("ID", "")):
                continue
            out.append(
                InfraEvent(
                    time=str(ev.get("time", "")),
                    kind=str(ev.get("Type", "")),
                    reason=str(ev.get("Action", "")),
                    message=str(attrs.get("image", "")),
                    actor=str(name),
                )
            )
        return out[-limit:]

    async def list_images(self, env_id: int) -> list[Image]:
        if await self._kind(env_id) == "kubernetes":
            return []
        out: list[Image] = []
        for img in await self._client.docker_images(env_id):
            out.append(
                Image(
                    id=str(img.get("Id", ""))[:19],
                    tags=tuple(img.get("RepoTags") or []),
                    size_bytes=int(img.get("Size", 0) or 0),
                    created_at=str(img.get("Created", "")),
                )
            )
        return out


if TYPE_CHECKING:
    # Static guarantee that PortainerBackend satisfies the InfraBackend protocol.
    def _conformance(_c: PortainerClient) -> InfraBackend:
        return PortainerBackend(_c)
