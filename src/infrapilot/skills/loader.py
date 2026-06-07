"""Load operational skills from ``<name>/SKILL.md`` files (frontmatter + markdown body)."""

from __future__ import annotations

from pathlib import Path

import frontmatter

from .model import Skill

DEFAULT_LIBRARY = Path(__file__).resolve().parent / "library"


def _coerce_triggers(value: object) -> tuple[str, ...]:
    if isinstance(value, (list, tuple)):
        return tuple(str(v) for v in value)
    if isinstance(value, str):
        return (value,)
    return ()


def load_skills(library_dir: str | Path | None = None) -> list[Skill]:
    """Discover and parse every ``SKILL.md`` under ``library_dir`` (sorted by name)."""
    root = Path(library_dir) if library_dir is not None else DEFAULT_LIBRARY
    skills: list[Skill] = []
    if not root.is_dir():
        return skills
    for skill_md in sorted(root.glob("*/SKILL.md")):
        post = frontmatter.load(str(skill_md))
        meta = post.metadata
        name = str(meta.get("name") or skill_md.parent.name)
        skills.append(
            Skill(
                name=name,
                description=str(meta.get("description", "")),
                when_to_use=str(meta.get("when_to_use", "")),
                triggers=_coerce_triggers(meta.get("triggers")),
                body=post.content.strip(),
                path=str(skill_md),
            )
        )
    skills.sort(key=lambda s: s.name)
    return skills
