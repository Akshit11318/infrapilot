"""LLM-as-judge: score an answer against the scenario's rubric + ground-truth label."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from anthropic import AsyncAnthropic

from ..config import Settings, get_settings
from .harness import ScenarioRun

_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "score": {"type": "number"},
        "root_cause_correct": {"type": "boolean"},
        "evidence_grounded": {"type": "boolean"},
        "rationale": {"type": "string"},
    },
    "required": ["score", "root_cause_correct", "evidence_grounded", "rationale"],
    "additionalProperties": False,
}


@dataclass
class Verdict:
    score: float
    root_cause_correct: bool
    evidence_grounded: bool
    rationale: str


def _prompt(run: ScenarioRun) -> str:
    sc = run.scenario
    tool_outputs = "\n---\n".join(run.tool_outputs)[:6000]
    return (
        "You are grading an infrastructure diagnosis produced by a read-only agent.\n\n"
        f"Ground-truth root-cause label: {sc.root_cause_label}\n\n"
        f"Rubric:\n{sc.rubric}\n\n"
        f"The agent's final answer:\n{run.final_text}\n\n"
        f"The tool outputs the agent actually observed:\n{tool_outputs}\n\n"
        "Judge strictly. Set root_cause_correct=true only if the answer's root cause matches "
        "the ground-truth label. Set evidence_grounded=true only if the answer's claims are "
        "supported by the tool outputs above (no fabrication). score is 0.0-1.0 overall "
        "quality against the rubric. Respond as JSON matching the required schema."
    )


async def judge_run(
    run: ScenarioRun, settings: Settings | None = None, client: AsyncAnthropic | None = None
) -> Verdict:
    settings = settings or get_settings()
    client = client or AsyncAnthropic(api_key=settings.anthropic_api_key)
    request: dict[str, Any] = {
        "model": settings.model,
        "max_tokens": 1500,
        "messages": [{"role": "user", "content": _prompt(run)}],
        "output_config": {"format": {"type": "json_schema", "schema": _SCHEMA}},
    }
    resp = await client.messages.create(**request)
    text = next((b.text for b in resp.content if getattr(b, "type", None) == "text"), "{}")
    data = json.loads(text)
    return Verdict(
        score=float(data.get("score", 0.0)),
        root_cause_correct=bool(data.get("root_cause_correct", False)),
        evidence_grounded=bool(data.get("evidence_grounded", False)),
        rationale=str(data.get("rationale", "")),
    )
