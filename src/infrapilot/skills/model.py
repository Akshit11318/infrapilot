"""The Skill model parsed from a SKILL.md file."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Skill:
    """An operational playbook loaded from ``<name>/SKILL.md``."""

    name: str
    description: str
    when_to_use: str
    triggers: tuple[str, ...]
    body: str
    path: str
