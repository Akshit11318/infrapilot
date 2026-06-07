"""Backend-agnostic domain models.

These unify Docker containers and Kubernetes pods into a single ``Workload`` shape so the
tool/agent layers never depend on a specific platform.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Environment:
    """A monitored environment behind Portainer."""

    id: int
    name: str
    kind: str  # "docker" | "kubernetes"
    status: str


@dataclass(frozen=True)
class Workload:
    """A container (Docker) or pod (Kubernetes), summarised."""

    env_id: int
    kind: str  # "container" | "pod"
    id: str
    name: str
    namespace: str | None
    image: str
    state: str
    ready: bool
    restart_count: int
    exit_code: int | None
    reason: str | None  # e.g. "OOMKilled", "CrashLoopBackOff", "ImagePullBackOff", "Error"
    health: str | None  # e.g. "healthy" | "unhealthy" | "starting"
    created_at: str


@dataclass(frozen=True)
class WorkloadDetail:
    """Detailed inspection of a single workload (env values redacted to keys only)."""

    env_id: int
    kind: str
    id: str
    name: str
    namespace: str | None
    image: str
    state: str
    ready: bool
    restart_count: int
    exit_code: int | None
    reason: str | None
    health: str | None
    created_at: str
    mem_limit_bytes: int | None
    cpu_limit: str | None
    env_keys: tuple[str, ...]
    mounts: tuple[str, ...]
    command: tuple[str, ...]
    last_state: str | None
    conditions: tuple[str, ...]


@dataclass(frozen=True)
class WorkloadStats:
    """Resource usage snapshot for a workload."""

    env_id: int
    workload_id: str
    cpu_value: float
    cpu_unit: str  # "percent" (docker) | "millicores" (k8s metrics-server)
    mem_bytes: int
    mem_limit_bytes: int | None
    source: str  # "docker" | "metrics-server"


@dataclass(frozen=True)
class InfraEvent:
    """A lifecycle/diagnostic event."""

    time: str
    kind: str
    reason: str
    message: str
    actor: str


@dataclass(frozen=True)
class Image:
    """A container image present in a Docker environment."""

    id: str
    tags: tuple[str, ...]
    size_bytes: int
    created_at: str
