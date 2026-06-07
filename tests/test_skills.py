"""Tests for skill loading and deterministic routing (offline)."""

from __future__ import annotations

from infrapilot.skills.loader import load_skills
from infrapilot.skills.selector import render_skill_index, select_skills

EXPECTED = {
    "diagnose-crashloop",
    "oom-analysis",
    "high-cpu-investigation",
    "image-pull-failure",
    "unhealthy-readiness",
}


def test_loads_all_five_skills() -> None:
    skills = load_skills()
    names = {s.name for s in skills}
    assert names == EXPECTED
    for s in skills:
        assert s.body  # non-empty playbook
        assert s.triggers  # has routing triggers


def test_routes_crashloop() -> None:
    skills = load_skills()
    top = select_skills("the crashloop container keeps restarting, why?", skills, k=1)
    assert top and top[0].name == "diagnose-crashloop"


def test_routes_oom() -> None:
    skills = load_skills()
    assert select_skills("the pod was OOMKilled", skills, k=1)[0].name == "oom-analysis"
    assert select_skills("container exited with exit 137", skills, k=1)[0].name == "oom-analysis"


def test_routes_image_pull() -> None:
    skills = load_skills()
    top = select_skills("pod stuck in ImagePullBackOff", skills, k=1)
    assert top and top[0].name == "image-pull-failure"


def test_no_match_returns_empty() -> None:
    skills = load_skills()
    assert select_skills("hello, what is the weather today?", skills, k=2) == []


def test_render_index_lists_skills() -> None:
    idx = render_skill_index(load_skills())
    for name in EXPECTED:
        assert name in idx
