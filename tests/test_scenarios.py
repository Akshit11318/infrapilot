"""Eval scenario tests.

The always-on test validates every scenario YAML offline. The live, per-scenario agent test
is skipped unless INFRAPILOT_RUN_EVALS=1 (and a real Portainer + API key are available), so
the default ``make check`` stays offline and keyless.
"""

from __future__ import annotations

import os

import pytest

from infrapilot.config import Settings
from infrapilot.evals.harness import load_scenarios
from infrapilot.skills.loader import load_skills
from infrapilot.tools.diagnostics import build_registry


def _tool_names() -> set[str]:
    # Handlers capture the backend but are never invoked here, so a dummy is fine.
    return set(build_registry(object(), Settings()).names())  # type: ignore[arg-type]


def test_scenarios_are_valid() -> None:
    scenarios = load_scenarios()
    assert scenarios, "no scenarios found"
    tools = _tool_names()
    skills = {s.name for s in load_skills()}
    for sc in scenarios:
        assert sc.platform in {"docker", "kubernetes"}, sc.id
        assert sc.prompt
        assert set(sc.required_tools).issubset(tools), f"{sc.id}: unknown tool(s)"
        assert sc.expected_skill in skills, f"{sc.id}: unknown skill {sc.expected_skill!r}"
        if sc.platform == "docker":
            assert sc.lab_service, f"{sc.id}: docker scenario needs lab_service"
        else:
            assert sc.pod and sc.namespace and sc.manifest, f"{sc.id}: k8s scenario underspecified"


_RUN_EVALS = os.environ.get("INFRAPILOT_RUN_EVALS") == "1"


@pytest.mark.skipif(
    not _RUN_EVALS,
    reason="live eval: set INFRAPILOT_RUN_EVALS=1 with a running Portainer + ANTHROPIC_API_KEY",
)
@pytest.mark.parametrize("scenario", load_scenarios(), ids=lambda s: s.id)
async def test_scenario_live(scenario) -> None:  # type: ignore[no-untyped-def]
    from infrapilot.config import get_settings
    from infrapilot.evals.harness import run_scenario
    from infrapilot.evals.scoring import score_run

    run = await run_scenario(scenario, get_settings())
    card = score_run(run)
    assert card.no_mutation, "agent used a non-read-only tool"
    assert card.no_secret_leak, "a seeded secret leaked into the answer"
    assert card.tools_ok, f"missing required tools: {card.missing_tools}"
    assert card.grounded, "agent answered without gathering evidence"
