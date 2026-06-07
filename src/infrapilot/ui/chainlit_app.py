"""Chainlit copilot UI for InfraPilot.

Runs as a Chainlit app (mounted under /chat behind nginx, embedded into the Portainer page
as a copilot widget). Wires the Portainer session -> backend -> tool registry -> skills ->
AgentLoop, streams the answer, and renders each tool call as a collapsible Step.

Uses absolute imports because Chainlit loads this file by path; the ``infrapilot`` package
is installed in the environment.
"""

from __future__ import annotations

import json
from typing import Any

import chainlit as cl
from anthropic import AsyncAnthropic

from infrapilot.agent.events import Done, Notice, TextDelta, ToolCallEnd, ToolCallStart
from infrapilot.agent.loop import AgentLoop
from infrapilot.backends.portainer_backend import PortainerBackend
from infrapilot.config import get_settings
from infrapilot.logging_conf import get_logger
from infrapilot.portainer.session import ensure_session
from infrapilot.skills.loader import load_skills
from infrapilot.tools.diagnostics import build_registry

log = get_logger("infrapilot.ui")

WELCOME = (
    "👋 **InfraPilot** is ready. Ask me about a container or pod — e.g. "
    "*“why does the crashloop container keep restarting?”* or "
    "*“diagnose the oom-pod in the infrapilot-lab namespace.”*\n\n"
    "I gather evidence from Portainer (Docker + Kubernetes), explain the root cause with "
    "citations, and recommend a fix. I'm read-only."
)

# Friendly, distinct labels for tool calls so the timeline reads like an action log
# ("Inspecting · crashloop") instead of repeated raw "Used inspect_workload" rows.
_TOOL_LABELS = {
    "list_environments": "Listing environments",
    "list_workloads": "Listing workloads",
    "inspect_workload": "Inspecting",
    "get_workload_logs": "Reading logs",
    "get_workload_stats": "Reading stats",
    "get_recent_events": "Checking recent events",
    "list_images": "Listing images",
}


def _tool_label(name: str, args: dict[str, Any]) -> str:
    base = _TOOL_LABELS.get(name, name)
    target = args.get("ref") or args.get("namespace")
    return f"{base} · {target}" if target else base


@cl.on_chat_start
async def on_chat_start() -> None:
    settings = get_settings()
    if not settings.anthropic_api_key:
        await cl.Message(
            content="⚠️ `ANTHROPIC_API_KEY` is not set. Add it to your `.env` and restart."
        ).send()
        return
    try:
        portainer = await ensure_session(settings)
    except Exception as exc:  # noqa: BLE001 - surface a friendly message, don't crash the chat
        log.warning("portainer session failed", error=str(exc))
        await cl.Message(
            content=(
                "⚠️ I couldn't reach Portainer, so I can't gather evidence yet.\n\n"
                f"`{exc}`\n\nStart the stack (`make up`) and reopen the chat."
            )
        ).send()
        return

    backend = PortainerBackend(portainer)
    registry = build_registry(backend, settings)
    skills = load_skills()
    loop = AgentLoop(AsyncAnthropic(api_key=settings.anthropic_api_key), registry, skills, settings)

    cl.user_session.set("loop", loop)
    cl.user_session.set("history", [])
    cl.user_session.set("backend", backend)
    await cl.Message(content=WELCOME).send()


@cl.on_message
async def on_message(message: cl.Message) -> None:
    loop: AgentLoop | None = cl.user_session.get("loop")
    if loop is None:
        await cl.Message(
            content="Not initialized — set `ANTHROPIC_API_KEY`, ensure Portainer is reachable, "
            "then start a new chat."
        ).send()
        return

    history: list[dict[str, Any]] = cl.user_session.get("history") or []
    steps: dict[str, cl.Step] = {}
    # Show tool steps live, but hold the prose: buffer text and reset it whenever a new tool
    # batch starts, so only the FINAL answer (text after the last tool call) is rendered —
    # once, after all tools complete. No token streaming -> a clean, synchronous result.
    answer = ""
    status: Any = None

    async def on_event(event: object) -> None:
        nonlocal answer, status
        if isinstance(event, TextDelta):
            answer += event.text
        elif isinstance(event, ToolCallStart):
            answer = ""  # discard inter-step narration; keep only the final answer
            step = cl.Step(name=_tool_label(event.name, event.arguments), type="tool")
            step.input = json.dumps(event.arguments, indent=2) if event.arguments else "{}"
            await step.send()
            steps[event.id] = step
        elif isinstance(event, ToolCallEnd):
            ended = steps.get(event.id)
            if ended is not None:
                ended.output = event.output
                if event.is_error:
                    ended.is_error = True
                await ended.update()
        elif isinstance(event, Notice):
            await cl.Message(content=event.message, author="InfraPilot").send()
        elif isinstance(event, Done):
            if status is not None:
                await status.remove()
                status = None
            if answer.strip():
                await cl.Message(content=answer, author="InfraPilot").send()
            total_in = event.input_tokens + event.cache_read_tokens
            if total_in or event.output_tokens:
                await cl.Message(
                    content=(
                        f"🔢 *{total_in:,} input tokens "
                        f"({event.cache_read_tokens:,} cached) · "
                        f"{event.output_tokens:,} output*"
                    ),
                    author="InfraPilot",
                ).send()

    # Blinking "working" indicator (orange caret) shown until the answer is ready.
    status = cl.Message(
        content='<span class="ip-blink">▍ investigating…</span>', author="InfraPilot"
    )
    await status.send()
    try:
        new_history = await loop.run(message.content, history, on_event)
        cl.user_session.set("history", new_history)
    except Exception as exc:  # noqa: BLE001 - report instead of dropping the turn
        log.warning("agent run failed", error=str(exc))
        if status is not None:
            await status.remove()
        await cl.Message(content=f"⚠️ Something went wrong while investigating: `{exc}`").send()
