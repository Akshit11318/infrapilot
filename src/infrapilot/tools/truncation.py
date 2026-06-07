"""Helpers that keep tool results within the model's context budget.

Logs/stack traces matter most at the *end*, so truncation keeps a head and a tail with an
explicit elision marker rather than a blind cut.
"""

from __future__ import annotations


def truncate_text(text: str, max_chars: int) -> str:
    """Truncate to ``max_chars`` keeping head + tail, with an elision marker."""
    if max_chars <= 0 or len(text) <= max_chars:
        return text
    keep_head = max_chars // 3
    keep_tail = max_chars - keep_head
    elided = len(text) - keep_head - keep_tail
    head = text[:keep_head]
    tail = text[-keep_tail:]
    return f"{head}\n... [{elided} chars elided] ...\n{tail}"


def tail_lines(text: str, max_lines: int) -> str:
    """Keep only the last ``max_lines`` lines of ``text``."""
    lines = text.splitlines()
    if len(lines) <= max_lines:
        return text
    dropped = len(lines) - max_lines
    return f"... [{dropped} earlier lines elided] ...\n" + "\n".join(lines[-max_lines:])
