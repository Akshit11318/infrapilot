"""Offline tests for the tool registry + diagnostic tool dispatch (fake backend)."""

from __future__ import annotations

from infrapilot.backends.models import (
    Environment,
    Image,
    InfraEvent,
    Workload,
    WorkloadDetail,
    WorkloadStats,
)
from infrapilot.config import Settings
from infrapilot.tools.diagnostics import build_registry
from infrapilot.tools.truncation import truncate_text


class FakeBackend:
    """In-memory InfraBackend implementation with canned data (no network)."""

    async def list_environments(self) -> list[Environment]:
        return [Environment(id=1, name="local", kind="docker", status="up")]

    async def list_workloads(self, env_id, *, namespace=None, all=False):  # type: ignore[no-untyped-def]
        return [
            Workload(
                env_id=1,
                kind="container",
                id="abc123",
                name="crashloop",
                namespace=None,
                image="ubuntu:22.04",
                state="exited",
                ready=False,
                restart_count=14,
                exit_code=1,
                reason=None,
                health=None,
                created_at="t",
            )
        ]

    async def inspect_workload(self, env_id, ref, *, namespace=None):  # type: ignore[no-untyped-def]
        return WorkloadDetail(
            env_id=1,
            kind="container",
            id="abc123",
            name="crashloop",
            namespace=None,
            image="ubuntu:22.04",
            state="exited",
            ready=False,
            restart_count=14,
            exit_code=1,
            reason="Error",
            health=None,
            created_at="t",
            mem_limit_bytes=None,
            cpu_limit=None,
            env_keys=("FOO",),
            mounts=(),
            command=("bash",),
            last_state=None,
            conditions=(),
        )

    async def get_logs(
        self, env_id, ref, *, namespace=None, container=None, tail=200, previous=False
    ):  # type: ignore[no-untyped-def]
        return "starting\nFATAL: config not found\n"

    async def get_stats(self, env_id, ref, *, namespace=None):  # type: ignore[no-untyped-def]
        return WorkloadStats(
            env_id=1,
            workload_id=ref,
            cpu_value=99.0,
            cpu_unit="percent",
            mem_bytes=1024,
            mem_limit_bytes=2048,
            source="docker",
        )

    async def get_events(self, env_id, *, namespace=None, ref=None, since="15m", limit=50):  # type: ignore[no-untyped-def]
        return [InfraEvent(time="t", kind="container", reason="die", message="", actor="crashloop")]

    async def list_images(self, env_id):  # type: ignore[no-untyped-def]
        return [Image(id="sha256:x", tags=("ubuntu:22.04",), size_bytes=1024, created_at="t")]

    async def aclose(self) -> None:
        return None


def _registry():  # type: ignore[no-untyped-def]
    return build_registry(FakeBackend(), Settings(tool_result_max_chars=12000))


def test_schema_is_sorted_and_strict() -> None:
    schemas = _registry().to_anthropic_schema()
    names = [s["name"] for s in schemas]
    assert names == sorted(names)
    assert len(names) == 7
    for s in schemas:
        assert s["input_schema"]["additionalProperties"] is False


async def test_dispatch_list_workloads() -> None:
    out = await _registry().dispatch("list_workloads", {"environment": 1})
    assert "crashloop" in out
    assert "restarts=14" in out


async def test_dispatch_missing_required_arg() -> None:
    out = await _registry().dispatch("inspect_workload", {"environment": 1})
    assert out.startswith("Error: missing required argument")


async def test_dispatch_unknown_tool() -> None:
    out = await _registry().dispatch("does_not_exist", {})
    assert out.startswith("Error: unknown tool")


def test_truncate_keeps_head_and_tail() -> None:
    text = "HEAD" + ("x" * 1000) + "TAIL"
    out = truncate_text(text, 100)
    assert out.startswith("HEAD")
    assert out.endswith("TAIL")
    assert "elided" in out
