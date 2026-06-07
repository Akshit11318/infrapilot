"""Typed events emitted by the agent loop, consumed by any UI (e.g. Chainlit)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class TextDelta:
    """A streamed chunk of the assistant's answer text."""

    text: str


@dataclass
class ToolCallStart:
    """The agent is about to invoke a tool."""

    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class ToolCallEnd:
    """A tool call finished (output is already truncated/formatted text)."""

    id: str
    name: str
    output: str
    is_error: bool


@dataclass
class Notice:
    """An out-of-band note for the user (truncation, refusal, errors)."""

    message: str


@dataclass
class Done:
    """The run finished (carries cumulative token usage for the turn)."""

    stop_reason: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0


AgentEvent = TextDelta | ToolCallStart | ToolCallEnd | Notice | Done
