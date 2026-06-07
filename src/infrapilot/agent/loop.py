"""The hand-rolled, streaming, multi-turn Anthropic tool-use loop.

Implements the agentic loop directly on the ``anthropic`` SDK (no higher-level agent
framework): stream tokens, branch on ``stop_reason``, dispatch tools, feed results back,
repeat — with prompt caching and a hard iteration guard. Read-only by construction.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from anthropic import AsyncAnthropic

from ..config import Settings
from ..logging_conf import get_logger
from ..skills.model import Skill
from ..skills.selector import select_skills
from ..tools.registry import ToolRegistry
from .events import AgentEvent, Done, Notice, TextDelta, ToolCallEnd, ToolCallStart
from .prompts import build_system_blocks

log = get_logger("infrapilot.agent.loop")

OnEvent = Callable[[AgentEvent], Awaitable[None]]


class AgentLoop:
    """Drives one user turn to completion, emitting UI events along the way."""

    def __init__(
        self,
        client: AsyncAnthropic,
        registry: ToolRegistry,
        skills: list[Skill],
        settings: Settings,
    ) -> None:
        self.client = client
        self.registry = registry
        self.skills = skills
        self.settings = settings

    async def run(
        self,
        user_message: str,
        history: list[dict[str, Any]],
        on_event: OnEvent,
    ) -> list[dict[str, Any]]:
        """Run the loop for one user message; returns the updated message history."""
        selected = select_skills(user_message, self.skills)
        system_blocks = build_system_blocks(self.skills, selected)
        tools = self.registry.to_anthropic_schema()
        messages: list[dict[str, Any]] = [*history, {"role": "user", "content": user_message}]

        final_stop = "end_turn"
        usage_in = usage_out = usage_cache = 0
        for _ in range(self.settings.max_iterations):
            # Built as a dict so the SDK's typed-kwarg validation doesn't reject our
            # (runtime-valid) dict shapes for system/tools/messages.
            request: dict[str, Any] = {
                "model": self.settings.model,
                "max_tokens": self.settings.max_tokens,
                "thinking": {"type": "adaptive"},
                "output_config": {"effort": self.settings.effort},
                "system": system_blocks,
                "tools": tools,
                "messages": messages,
            }
            async with self.client.messages.stream(**request) as stream:
                async for event in stream:
                    if getattr(event, "type", None) != "content_block_delta":
                        continue
                    delta = getattr(event, "delta", None)
                    if getattr(delta, "type", None) == "text_delta":
                        await on_event(TextDelta(getattr(delta, "text", "")))
                resp = await stream.get_final_message()

            self._log_usage(resp)
            u = getattr(resp, "usage", None)
            if u is not None:
                usage_in += int(getattr(u, "input_tokens", 0) or 0)
                usage_out += int(getattr(u, "output_tokens", 0) or 0)
                usage_cache += int(getattr(u, "cache_read_input_tokens", 0) or 0)
            messages.append({"role": "assistant", "content": resp.content})
            stop = resp.stop_reason or "end_turn"

            if stop == "tool_use":
                tool_blocks = [b for b in resp.content if getattr(b, "type", None) == "tool_use"]
                # Sequential dispatch so the tool steps render one-by-one in a clean order.
                results = [await self._dispatch(block, on_event) for block in tool_blocks]
                messages.append({"role": "user", "content": results})
                continue

            if stop == "pause_turn":
                continue  # server paused mid server-tool; re-send to resume

            if stop == "max_tokens":
                await on_event(
                    Notice("The response hit the token limit and was cut off — ask me to continue.")
                )
            elif stop == "refusal":
                detail = getattr(resp, "stop_details", None)
                reason = (
                    getattr(detail, "explanation", None)
                    or "the request was refused for safety reasons"
                )
                await on_event(Notice(f"I can't help with that: {reason}"))

            final_stop = stop
            break
        else:
            await on_event(Notice("Reached the maximum number of reasoning steps for this turn."))
            final_stop = "max_iterations"

        await on_event(Done(final_stop, usage_in, usage_out, usage_cache))
        return messages

    async def _dispatch(self, block: Any, on_event: OnEvent) -> dict[str, Any]:
        name = getattr(block, "name", "")
        arguments = getattr(block, "input", None) or {}
        block_id = getattr(block, "id", "")
        await on_event(ToolCallStart(id=block_id, name=name, arguments=arguments))
        output = await self.registry.dispatch(name, arguments)
        is_error = output.startswith("Error:")
        await on_event(ToolCallEnd(id=block_id, name=name, output=output, is_error=is_error))
        result: dict[str, Any] = {
            "type": "tool_result",
            "tool_use_id": block_id,
            "content": output,
        }
        if is_error:
            result["is_error"] = True
        return result

    def _log_usage(self, resp: Any) -> None:
        usage = getattr(resp, "usage", None)
        if usage is None:
            return
        log.debug(
            "agent turn",
            stop_reason=getattr(resp, "stop_reason", None),
            input_tokens=getattr(usage, "input_tokens", None),
            output_tokens=getattr(usage, "output_tokens", None),
            cache_read=getattr(usage, "cache_read_input_tokens", None),
            cache_write=getattr(usage, "cache_creation_input_tokens", None),
        )
