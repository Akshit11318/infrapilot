"""Deterministic skill routing + rendering (no LLM call).

A compact index of every skill is always shown to the model; the full body of the top
matching skills is injected for the conversation. Routing is a simple, reproducible score
over each skill's triggers and description — easy to unit-test and cache-stable.
"""

from __future__ import annotations

import re

from .model import Skill

_TOKEN_RE = re.compile(r"[a-z0-9]+")

# Common words carry no routing signal; ignore them so generic prose doesn't match.
_STOPWORDS = frozenset(
    """a an and or the is are was were be been being to of in on at for with from by it its
    this that these those my your our their why how what when where which who whom do does did
    have has had can could should would will shall may might i you we they he she them us me
    container containers pod pods workload workloads kubernetes docker please help about not""".split()
)

# A trigger match alone (2.0) clears this; weak description overlap alone does not.
_MIN_SCORE = 1.0


def _tokens(text: str) -> set[str]:
    return {t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOPWORDS and len(t) > 2}


def score_skill(message: str, skill: Skill) -> float:
    """Score how relevant a skill is to a message (higher = more relevant)."""
    msg = message.lower()
    score = 0.0
    for trigger in skill.triggers:
        if trigger.lower() in msg:
            score += 2.0
    overlap = _tokens(msg) & _tokens(f"{skill.description} {skill.when_to_use}")
    score += 0.3 * len(overlap)
    return score


def select_skills(message: str, skills: list[Skill], k: int = 2) -> list[Skill]:
    """Return up to ``k`` skills scoring above the routing threshold (ties broken by name)."""
    scored = [(score_skill(message, s), s) for s in skills]
    scored = [(score, s) for score, s in scored if score >= _MIN_SCORE]
    scored.sort(key=lambda pair: (-pair[0], pair[1].name))
    return [s for _, s in scored[:k]]


def render_skill_index(skills: list[Skill]) -> str:
    """A one-line-per-skill index for the system prompt."""
    if not skills:
        return ""
    lines = ["Available skills (the relevant ones are expanded below when applicable):"]
    for s in skills:
        lines.append(f"  - {s.name}: {s.when_to_use or s.description}")
    return "\n".join(lines)


def render_skills(selected: list[Skill]) -> str:
    """Full bodies of the selected skills, for injection as a cached system block."""
    blocks = []
    for s in selected:
        blocks.append(f"## Skill: {s.name}\n{s.body}")
    return "\n\n".join(blocks)
