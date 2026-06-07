"""Drive AgentLoop with a mocked Anthropic client (no network, no API key)."""

from __future__ import annotations

from types import SimpleNamespace

from infrapilot.agent.events import Done, TextDelta, ToolCallEnd, ToolCallStart
from infrapilot.agent.loop import AgentLoop
from infrapilot.config import Settings
from infrapilot.tools.registry import Tool, ToolRegistry


def _delta(text: str) -> SimpleNamespace:
    return SimpleNamespace(
        type="content_block_delta", delta=SimpleNamespace(type="text_delta", text=text)
    )


def _usage() -> SimpleNamespace:
    return SimpleNamespace(
        input_tokens=1, output_tokens=1, cache_read_input_tokens=0, cache_creation_input_tokens=0
    )


class FakeStream:
    def __init__(self, events: list[SimpleNamespace], final: SimpleNamespace) -> None:
        self._events = events
        self._final = final

    async def __aenter__(self) -> FakeStream:
        return self

    async def __aexit__(self, *_a: object) -> bool:
        return False

    async def __aiter__(self):  # type: ignore[no-untyped-def]
        for event in self._events:
            yield event

    async def get_final_message(self) -> SimpleNamespace:
        return self._final


class FakeMessages:
    def __init__(self, streams: list[FakeStream]) -> None:
        self._streams = streams
        self.calls = 0

    def stream(self, **_kwargs: object) -> FakeStream:
        stream = self._streams[self.calls]
        self.calls += 1
        return stream


class FakeClient:
    def __init__(self, streams: list[FakeStream]) -> None:
        self.messages = FakeMessages(streams)


def _registry() -> ToolRegistry:
    async def handler(_args: dict[str, object]) -> str:
        return "Environments: id=1 kind=docker"

    reg = ToolRegistry()
    reg.register(
        Tool(
            name="list_environments",
            description="list envs",
            input_schema={
                "type": "object",
                "properties": {},
                "required": [],
                "additionalProperties": False,
            },
            handler=handler,
        )
    )
    return reg


async def test_loop_dispatches_tool_then_finishes() -> None:
    tool_use = SimpleNamespace(type="tool_use", name="list_environments", input={}, id="toolu_1")
    final1 = SimpleNamespace(content=[tool_use], stop_reason="tool_use", usage=_usage())
    final2 = SimpleNamespace(
        content=[SimpleNamespace(type="text", text="Root cause: exits 1")],
        stop_reason="end_turn",
        usage=_usage(),
    )
    client = FakeClient(
        [
            FakeStream([_delta("Let me check. ")], final1),
            FakeStream([_delta("Root cause: exits 1")], final2),
        ]
    )

    events: list[object] = []

    async def on_event(ev: object) -> None:
        events.append(ev)

    loop = AgentLoop(client, _registry(), skills=[], settings=Settings())  # type: ignore[arg-type]
    history = await loop.run("why does it keep failing?", [], on_event)

    # the loop went through two model turns
    assert client.messages.calls == 2

    starts = [e for e in events if isinstance(e, ToolCallStart)]
    ends = [e for e in events if isinstance(e, ToolCallEnd)]
    texts = [e for e in events if isinstance(e, TextDelta)]
    dones = [e for e in events if isinstance(e, Done)]

    assert starts and starts[0].name == "list_environments"
    assert ends and "id=1 kind=docker" in ends[0].output and ends[0].is_error is False
    assert any("Root cause" in t.text for t in texts)
    assert dones and dones[0].stop_reason == "end_turn"

    # history: user, assistant(tool_use), user(tool_result), assistant(final)
    roles = [m["role"] for m in history]
    assert roles == ["user", "assistant", "user", "assistant"]
    tool_result_turn = history[2]["content"][0]
    assert tool_result_turn["type"] == "tool_result"
    assert tool_result_turn["tool_use_id"] == "toolu_1"
