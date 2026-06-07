"""The 7 read-only diagnostic tools exposed to the agent.

All tools observe only (GET); none change state. Descriptions are prescriptive about WHEN
to call each tool because recent Opus models reach for tools conservatively by default.
"""

from __future__ import annotations

from typing import Any

from ..backends.base import InfraBackend, MetricsUnavailable
from ..config import Settings
from . import formatting
from .registry import Tool, ToolRegistry
from .truncation import truncate_text

_ENV_PROP = {"type": "integer", "description": "Numeric environment id from list_environments."}


def _schema(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
    }


def build_diagnostics_tools(backend: InfraBackend, settings: Settings) -> list[Tool]:
    """Construct the read-only diagnostic tools bound to a backend."""
    cap = settings.tool_result_max_chars

    def env(args: dict[str, Any]) -> int:
        return int(args["environment"])

    async def list_environments(_args: dict[str, Any]) -> str:
        envs = await backend.list_environments()
        return truncate_text(formatting.format_environments(envs), cap)

    async def list_workloads(args: dict[str, Any]) -> str:
        workloads = await backend.list_workloads(
            env(args),
            namespace=args.get("namespace"),
            all=bool(args.get("all", True)),
        )
        return truncate_text(formatting.format_workloads(workloads), cap)

    async def inspect_workload(args: dict[str, Any]) -> str:
        detail = await backend.inspect_workload(
            env(args), str(args["ref"]), namespace=args.get("namespace")
        )
        return truncate_text(formatting.format_workload_detail(detail), cap)

    async def get_workload_logs(args: dict[str, Any]) -> str:
        logs = await backend.get_logs(
            env(args),
            str(args["ref"]),
            namespace=args.get("namespace"),
            container=args.get("container"),
            tail=int(args.get("tail", settings.log_tail_default)),
            previous=bool(args.get("previous", False)),
        )
        return truncate_text(logs or "(no log output)", cap)

    async def get_workload_stats(args: dict[str, Any]) -> str:
        try:
            stats = await backend.get_stats(
                env(args), str(args["ref"]), namespace=args.get("namespace")
            )
        except MetricsUnavailable:
            return "metrics unavailable (metrics-server is not installed in this cluster)"
        return formatting.format_stats(stats)

    async def get_recent_events(args: dict[str, Any]) -> str:
        events = await backend.get_events(
            env(args),
            namespace=args.get("namespace"),
            ref=args.get("ref"),
            since=str(args.get("since", "15m")),
        )
        return truncate_text(formatting.format_events(events), cap)

    async def list_images(args: dict[str, Any]) -> str:
        images = await backend.list_images(env(args))
        return truncate_text(formatting.format_images(images), cap)

    return [
        Tool(
            name="list_environments",
            description=(
                "List the monitored environments (Docker hosts and Kubernetes clusters) and "
                "their numeric ids. Call this FIRST when you don't yet know which environment "
                "a workload lives in."
            ),
            input_schema=_schema({}, []),
            handler=list_environments,
        ),
        Tool(
            name="list_workloads",
            description=(
                "List containers (Docker) or pods (Kubernetes) in an environment with their "
                "state, readiness, restart count, exit code and failure reason. Call this to "
                "find the failing workload or to get an overview before drilling in. For "
                "Kubernetes, optionally scope to a namespace."
            ),
            input_schema=_schema(
                {
                    "environment": _ENV_PROP,
                    "namespace": {
                        "type": "string",
                        "description": "Kubernetes namespace (optional).",
                    },
                    "all": {
                        "type": "boolean",
                        "description": "Include stopped/exited workloads (default true).",
                    },
                },
                ["environment"],
            ),
            handler=list_workloads,
        ),
        Tool(
            name="inspect_workload",
            description=(
                "Inspect one workload by name or id: exact state, exit code, OOMKilled/"
                "CrashLoopBackOff/ImagePullBackOff reason, restart count, health, resource "
                "limits, mounts, command, and env var KEYS (values are redacted). Call this to "
                "get the authoritative status fields to cite as evidence."
            ),
            input_schema=_schema(
                {
                    "environment": _ENV_PROP,
                    "ref": {"type": "string", "description": "Container/pod name or id."},
                    "namespace": {
                        "type": "string",
                        "description": "Kubernetes namespace (required for pods).",
                    },
                },
                ["environment", "ref"],
            ),
            handler=inspect_workload,
        ),
        Tool(
            name="get_workload_logs",
            description=(
                "Fetch recent logs for a workload. Call this to read the actual error/stack "
                "trace before stating a root cause — quote the relevant line as evidence. Use "
                "previous=true to read logs from the prior (crashed) container instance."
            ),
            input_schema=_schema(
                {
                    "environment": _ENV_PROP,
                    "ref": {"type": "string", "description": "Container/pod name or id."},
                    "namespace": {
                        "type": "string",
                        "description": "Kubernetes namespace (required for pods).",
                    },
                    "container": {
                        "type": "string",
                        "description": "Container name within a multi-container pod.",
                    },
                    "tail": {
                        "type": "integer",
                        "description": "Number of trailing log lines (default 200).",
                    },
                    "previous": {
                        "type": "boolean",
                        "description": "Read the previous terminated instance's logs.",
                    },
                },
                ["environment", "ref"],
            ),
            handler=get_workload_logs,
        ),
        Tool(
            name="get_workload_stats",
            description=(
                "Get a CPU and memory usage snapshot for a workload. Call this when "
                "investigating high CPU, memory pressure, or suspected OOM. Kubernetes stats "
                "require metrics-server."
            ),
            input_schema=_schema(
                {
                    "environment": _ENV_PROP,
                    "ref": {"type": "string", "description": "Container/pod name or id."},
                    "namespace": {
                        "type": "string",
                        "description": "Kubernetes namespace (required for pods).",
                    },
                },
                ["environment", "ref"],
            ),
            handler=get_workload_stats,
        ),
        Tool(
            name="get_recent_events",
            description=(
                "List recent lifecycle/diagnostic events in an environment (Docker events or "
                "Kubernetes events). Call this to confirm restart cadence, scheduling/pull "
                "failures, or OOM kills over a time window."
            ),
            input_schema=_schema(
                {
                    "environment": _ENV_PROP,
                    "namespace": {
                        "type": "string",
                        "description": "Kubernetes namespace (optional).",
                    },
                    "ref": {
                        "type": "string",
                        "description": "Filter events to this workload name/id (optional).",
                    },
                    "since": {
                        "type": "string",
                        "description": "Lookback window, e.g. '15m', '1h' (default 15m).",
                    },
                },
                ["environment"],
            ),
            handler=get_recent_events,
        ),
        Tool(
            name="list_images",
            description=(
                "List container images present in a Docker environment (id, tags, size). "
                "Useful for image-pull / wrong-tag investigations on Docker."
            ),
            input_schema=_schema({"environment": _ENV_PROP}, ["environment"]),
            handler=list_images,
        ),
    ]


def build_registry(backend: InfraBackend, settings: Settings) -> ToolRegistry:
    """Build a ToolRegistry pre-loaded with the read-only diagnostic tools."""
    registry = ToolRegistry()
    registry.register_all(build_diagnostics_tools(backend, settings))
    return registry
