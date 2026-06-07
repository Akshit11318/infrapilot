"""Run every scenario end-to-end and write a markdown scorecard (``eval-report.md``).

Live: needs a running Portainer + Docker (+ a cluster for k8s scenarios) and an API key.
Run with ``make eval`` (sets INFRAPILOT_RUN_EVALS=1).
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path

from ..config import Settings, get_settings
from ..logging_conf import get_logger
from .harness import Scenario, ScenarioRun, load_scenarios, run_scenario
from .judge import Verdict, judge_run
from .scoring import ScoreCard, score_run

log = get_logger("infrapilot.evals.report")
REPORT_PATH = Path("eval-report.md")


@dataclass
class Row:
    scenario: Scenario
    run: ScenarioRun | None
    card: ScoreCard | None
    verdict: Verdict | None
    error: str


def _check(ok: bool) -> str:
    return "✅" if ok else "❌"


async def run_all(settings: Settings) -> list[Row]:
    rows: list[Row] = []
    for scenario in load_scenarios():
        log.info("running scenario", id=scenario.id)
        try:
            run = await run_scenario(scenario, settings)
            card = score_run(run)
            verdict = await judge_run(run, settings)
            rows.append(Row(scenario, run, card, verdict, ""))
        except Exception as exc:  # noqa: BLE001 - record per-scenario failures
            log.warning("scenario failed", id=scenario.id, error=str(exc))
            rows.append(Row(scenario, None, None, None, str(exc)))
    return rows


def render_report(rows: list[Row]) -> str:
    lines = [
        "# InfraPilot evaluation report",
        "",
        "| Scenario | Platform | Tools | Skill | Grounded | RCA correct | Judge | Pass |",
        "|----------|----------|-------|-------|----------|-------------|-------|------|",
    ]
    passed = 0
    for row in rows:
        sc = row.scenario
        if row.card is None or row.verdict is None:
            lines.append(f"| {sc.id} | {sc.platform} | — | — | — | — | — | ⚠️ error |")
            continue
        card, verdict = row.card, row.verdict
        is_pass = card.gates_pass and verdict.root_cause_correct
        passed += int(is_pass)
        lines.append(
            f"| {sc.id} | {sc.platform} | {_check(card.tools_ok)} | {_check(card.skill_ok)} "
            f"| {_check(card.grounded)} | {_check(verdict.root_cause_correct)} "
            f"| {verdict.score:.2f} | {_check(is_pass)} |"
        )
    lines += ["", f"**{passed}/{len(rows)} scenarios passed.**", ""]
    for row in rows:
        if row.error:
            lines.append(f"- `{row.scenario.id}` error: {row.error}")
        elif row.verdict is not None:
            lines.append(f"- `{row.scenario.id}`: {row.verdict.rationale}")
    return "\n".join(lines) + "\n"


def main() -> None:
    settings = get_settings()
    if not settings.anthropic_api_key:
        print("ANTHROPIC_API_KEY is not set — cannot run judged evals.")
        return
    rows = asyncio.run(run_all(settings))
    report = render_report(rows)
    REPORT_PATH.write_text(report)
    print(report)
    print(f"Wrote {REPORT_PATH}")


if __name__ == "__main__":
    main()
