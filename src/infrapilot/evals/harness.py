"""Scenario loading + reproducible fault injection + a single agent run.

Bringing faults up/down and running the real agent requires a live Portainer + Docker (and,
for k8s scenarios, a cluster) and an API key. Those side effects only happen inside
``run_scenario`` — importing this module and ``load_scenarios`` is fully offline.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from anthropic import AsyncAnthropic

from ..agent.events import TextDelta, ToolCallEnd, ToolCallStart
from ..agent.loop import AgentLoop
from ..backends.portainer_backend import PortainerBackend
from ..config import Settings, get_settings
from ..portainer.session import ensure_session
from ..skills.loader import load_skills
from ..skills.selector import select_skills
from ..tools.diagnostics import build_registry

_HERE = Path(__file__).resolve().parent
SCENARIOS_DIR = _HERE / "scenarios"
LAB_FILE = _HERE / "lab" / "docker-compose.lab.yml"
K8S_DIR = _HERE / "lab" / "k8s"
LAB_PROJECT = "infrapilot-lab"


@dataclass(frozen=True)
class Scenario:
    id: str
    platform: str  # "docker" | "kubernetes"
    prompt: str
    warmup_seconds: int
    root_cause_label: str
    required_tools: tuple[str, ...]
    expected_skill: str
    must_mention: tuple[str, ...]
    rubric: str
    lab_service: str | None = None
    pod: str | None = None
    namespace: str | None = None
    manifest: str | None = None


@dataclass
class ScenarioRun:
    scenario: Scenario
    tools_called: list[str] = field(default_factory=list)
    skill_selected: str | None = None
    final_text: str = ""
    tool_outputs: list[str] = field(default_factory=list)


def load_scenarios(directory: str | Path | None = None) -> list[Scenario]:
    """Parse every scenario YAML (offline)."""
    root = Path(directory) if directory is not None else SCENARIOS_DIR
    scenarios: list[Scenario] = []
    for path in sorted(root.glob("*.yaml")):
        data = yaml.safe_load(path.read_text()) or {}
        expected = data.get("expected", {}) or {}
        scenarios.append(
            Scenario(
                id=str(data["id"]),
                platform=str(data["platform"]),
                prompt=str(data["prompt"]),
                warmup_seconds=int(data.get("warmup_seconds", 10)),
                root_cause_label=str(expected.get("root_cause_label", "")),
                required_tools=tuple(expected.get("required_tools", []) or []),
                expected_skill=str(expected.get("expected_skill", "")),
                must_mention=tuple(expected.get("must_mention", []) or []),
                rubric=str(data.get("rubric", "")),
                lab_service=data.get("lab_service"),
                pod=data.get("pod"),
                namespace=data.get("namespace"),
                manifest=data.get("manifest"),
            )
        )
    return scenarios


async def _run(*cmd: str) -> tuple[int, str]:
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT
    )
    out, _ = await proc.communicate()
    return proc.returncode or 0, out.decode("utf-8", "replace")


async def _bring_up(scenario: Scenario) -> None:
    if scenario.platform == "docker":
        await _run(
            "docker",
            "compose",
            "-p",
            LAB_PROJECT,
            "-f",
            str(LAB_FILE),
            "up",
            "-d",
            scenario.lab_service or "",
        )
    else:
        await _run("kubectl", "apply", "-f", str(K8S_DIR / "00-namespace.yaml"))
        if scenario.manifest:
            await _run("kubectl", "apply", "-f", str(K8S_DIR / scenario.manifest))


async def _tear_down(scenario: Scenario) -> None:
    if scenario.platform == "docker":
        await _run(
            "docker",
            "compose",
            "-p",
            LAB_PROJECT,
            "-f",
            str(LAB_FILE),
            "rm",
            "-fsv",
            scenario.lab_service or "",
        )
    elif scenario.manifest:
        await _run(
            "kubectl", "delete", "-f", str(K8S_DIR / scenario.manifest), "--ignore-not-found"
        )


class _Recorder:
    """Collects tool calls, tool outputs, and the streamed answer text."""

    def __init__(self) -> None:
        self.tools_called: list[str] = []
        self.tool_outputs: list[str] = []
        self.final_text: str = ""

    async def on_event(self, event: Any) -> None:
        if isinstance(event, ToolCallStart):
            self.tools_called.append(event.name)
        elif isinstance(event, ToolCallEnd):
            self.tool_outputs.append(event.output)
        elif isinstance(event, TextDelta):
            self.final_text += event.text


async def run_scenario(scenario: Scenario, settings: Settings | None = None) -> ScenarioRun:
    """Inject the fault, run the real agent once, capture the trace, tear down."""
    settings = settings or get_settings()
    if not settings.anthropic_api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is required to run scenarios")

    client = AsyncAnthropic(api_key=settings.anthropic_api_key)
    backend: PortainerBackend | None = None
    try:
        await _bring_up(scenario)
        await asyncio.sleep(scenario.warmup_seconds)

        portainer = await ensure_session(settings)
        backend = PortainerBackend(portainer)
        registry = build_registry(backend, settings)
        skills = load_skills()
        selected = select_skills(scenario.prompt, skills)

        recorder = _Recorder()
        loop = AgentLoop(client, registry, skills, settings)
        await loop.run(scenario.prompt, [], recorder.on_event)

        return ScenarioRun(
            scenario=scenario,
            tools_called=recorder.tools_called,
            skill_selected=selected[0].name if selected else None,
            final_text=recorder.final_text,
            tool_outputs=recorder.tool_outputs,
        )
    finally:
        if backend is not None:
            await backend.aclose()
        await _tear_down(scenario)
