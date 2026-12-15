"""Counts written the way people read them: "1 plan", "3 plans", never "plan(s)"."""

from __future__ import annotations


def count(n: int, singular: str, plural: str | None = None) -> str:
    """``n`` followed by the noun in the right number; ``plural`` defaults to ``singular + 's'``.
    Thousands are separated with commas."""
    noun = singular if n == 1 else (plural or singular + "s")
    return f"{n:,} {noun}"
