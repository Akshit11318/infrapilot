"""Tool registry: maps tool names to schemas + async handlers for the agent loop."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

ToolHandler = Callable[[dict[str, Any]], Awaitable[str]]


@dataclass
class Tool:
    """A single agent tool: an Anthropic schema plus an async handler returning text."""

    name: str
    description: str
    input_schema: dict[str, Any]
    handler: ToolHandler


class ToolRegistry:
    """Holds tools and renders them for the Anthropic Messages API in a stable order."""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def register_all(self, tools: list[Tool]) -> None:
        for tool in tools:
            self.register(tool)

    def names(self) -> list[str]:
        return sorted(self._tools)

    def to_anthropic_schema(self) -> list[dict[str, Any]]:
        """Return tool definitions sorted by name (deterministic -> cache-friendly)."""
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "input_schema": tool.input_schema,
            }
            for tool in sorted(self._tools.values(), key=lambda t: t.name)
        ]

    async def dispatch(self, name: str, arguments: dict[str, Any]) -> str:
        """Validate args and invoke the handler.

        Never raises: tool failures are returned as ``"Error: ..."`` strings so the model
        can recover. Callers treat an ``"Error:"`` prefix as a tool error.
        """
        tool = self._tools.get(name)
        if tool is None:
            return f"Error: unknown tool {name!r}."
        required = tool.input_schema.get("required", [])
        missing = [key for key in required if key not in arguments]
        if missing:
            return f"Error: missing required argument(s): {', '.join(missing)}."
        try:
            return await tool.handler(arguments)
        except Exception as exc:  # noqa: BLE001 - surfaced to the model as a tool error
            return f"Error: {type(exc).__name__}: {exc}"
