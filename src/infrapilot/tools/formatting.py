"""Render unified domain models into compact, evidence-citing text for the agent."""

from __future__ import annotations

from ..backends.models import (
    Environment,
    Image,
    InfraEvent,
    Workload,
    WorkloadDetail,
    WorkloadStats,
)


def human_bytes(num: int | None) -> str:
    if num is None:
        return "?"
    value = float(num)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{value:.1f}{unit}" if unit != "B" else f"{int(value)}B"
        value /= 1024
    return f"{value:.1f}TiB"


def format_environments(envs: list[Environment]) -> str:
    if not envs:
        return "No environments found."
    lines = ["Environments (use the numeric id with other tools):"]
    for e in envs:
        lines.append(f"  - id={e.id}  name={e.name}  kind={e.kind}  status={e.status}")
    return "\n".join(lines)


def _workload_line(w: Workload) -> str:
    parts = [
        f"[{w.kind}] {w.name}",
        f"id={w.id}",
    ]
    if w.namespace:
        parts.append(f"ns={w.namespace}")
    parts.append(f"image={w.image}")
    parts.append(f"state={w.state}")
    parts.append(f"ready={w.ready}")
    parts.append(f"restarts={w.restart_count}")
    if w.exit_code is not None:
        parts.append(f"exit_code={w.exit_code}")
    if w.reason:
        parts.append(f"reason={w.reason}")
    if w.health:
        parts.append(f"health={w.health}")
    return "  - " + "  ".join(parts)


def format_workloads(workloads: list[Workload]) -> str:
    if not workloads:
        return "No workloads found in this environment."
    return "Workloads:\n" + "\n".join(_workload_line(w) for w in workloads)


def format_workload_detail(d: WorkloadDetail) -> str:
    ns = f" ns={d.namespace}" if d.namespace else ""
    lines = [
        f"{d.kind} {d.name} (id={d.id}{ns})",
        f"  image:        {d.image}",
        f"  state:        {d.state}   ready={d.ready}   restart_count={d.restart_count}",
        f"  exit_code:    {d.exit_code}   reason={d.reason}   health={d.health}",
        f"  created:      {d.created_at}",
        f"  mem_limit:    {human_bytes(d.mem_limit_bytes)}   cpu_limit={d.cpu_limit}",
    ]
    if d.last_state:
        lines.append(f"  last_state:   {d.last_state}")
    if d.conditions:
        lines.append(f"  conditions:   {', '.join(d.conditions)}")
    if d.command:
        lines.append(f"  command:      {' '.join(d.command)}")
    if d.env_keys:
        lines.append(f"  env_keys:     {', '.join(d.env_keys)}  (values redacted)")
    if d.mounts:
        lines.append(f"  mounts:       {', '.join(d.mounts)}")
    return "\n".join(lines)


def format_stats(s: WorkloadStats) -> str:
    if s.cpu_unit == "percent":
        cpu = f"{s.cpu_value:.1f}%"
    else:
        cpu = f"{s.cpu_value:.0f}m"
    mem = human_bytes(s.mem_bytes)
    if s.mem_limit_bytes:
        mem += f" / {human_bytes(s.mem_limit_bytes)}"
    return f"stats for {s.workload_id}: cpu={cpu}  mem={mem}  (source={s.source})"


def format_events(events: list[InfraEvent]) -> str:
    if not events:
        return "No recent events."
    lines = ["Recent events (oldest first):"]
    for e in events:
        lines.append(f"  - {e.time} [{e.kind}] {e.reason}: {e.message} (actor={e.actor})")
    return "\n".join(lines)


def format_images(images: list[Image]) -> str:
    if not images:
        return "No images (or not a Docker environment)."
    lines = ["Images:"]
    for img in images:
        tag = ", ".join(img.tags) if img.tags else img.id
        lines.append(f"  - {tag}  size={human_bytes(img.size_bytes)}")
    return "\n".join(lines)
