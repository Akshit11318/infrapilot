"""The ``InfraBackend`` protocol and error hierarchy.

Read-only by design: only observation methods are declared. State-changing operations are
intentionally NOT part of this interface for the MVP (approval-gated remediation is future
work). Any concrete backend (PortainerBackend today; a direct/Kubernetes adapter later)
satisfies this Protocol.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from .models import (
    Environment,
    Image,
    InfraEvent,
    Workload,
    WorkloadDetail,
    WorkloadStats,
)


class BackendError(Exception):
    """Base class for backend errors."""


class EnvUnavailable(BackendError):
    """The infrastructure backend or environment is unreachable."""


class WorkloadNotFound(BackendError):
    """The requested container/pod could not be found."""


class MetricsUnavailable(BackendError):
    """Resource metrics are not available (e.g. metrics-server not installed)."""


@runtime_checkable
class InfraBackend(Protocol):
    """Read-only interface over an infrastructure substrate."""

    async def list_environments(self) -> list[Environment]: ...

    async def list_workloads(
        self, env_id: int, *, namespace: str | None = None, all: bool = False
    ) -> list[Workload]: ...

    async def inspect_workload(
        self, env_id: int, ref: str, *, namespace: str | None = None
    ) -> WorkloadDetail: ...

    async def get_logs(
        self,
        env_id: int,
        ref: str,
        *,
        namespace: str | None = None,
        container: str | None = None,
        tail: int = 200,
        previous: bool = False,
    ) -> str: ...

    async def get_stats(
        self, env_id: int, ref: str, *, namespace: str | None = None
    ) -> WorkloadStats: ...

    async def get_events(
        self,
        env_id: int,
        *,
        namespace: str | None = None,
        ref: str | None = None,
        since: str = "15m",
        limit: int = 50,
    ) -> list[InfraEvent]: ...

    async def list_images(self, env_id: int) -> list[Image]: ...

    async def aclose(self) -> None: ...
