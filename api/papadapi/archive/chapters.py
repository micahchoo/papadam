"""Named parts of a long recording, and who speaks when: both are names in time."""

from __future__ import annotations

import math
from typing import Any

MOST = 100
MOST_TURNS = 1000


def _time(value: object) -> float | None:
    # True is a number for Python
    if not isinstance(value, int | float) or isinstance(value, bool):
        return None
    return round(float(value), 1) if math.isfinite(value) and value >= 0 else None


def _name(value: object) -> str:
    name = value.strip() if isinstance(value, str) else ""
    return name if len(name) <= 100 else ""


def _is_picture(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) <= 16
        and not any(c.isascii() or c.isalnum() for c in value)
    )


def read_turns(value: object) -> list[dict[str, Any]] | None:
    """A turn is a part with the name of the person who speaks from there on."""
    return read_chapters(value, MOST_TURNS)


def read_chapters(value: object, most: int = MOST) -> list[dict[str, Any]] | None:
    """The chapters in their order, or None when something is wrong with them."""
    if not isinstance(value, list) or len(value) > most:
        return None
    chapters: dict[float, dict[str, Any]] = {}
    for row in value:
        if not isinstance(row, dict):
            return None
        at, name, picture = (
            _time(row.get("start")),
            _name(row.get("name")),
            row.get("picture", ""),
        )
        if at is None or at in chapters or not name or not _is_picture(picture):
            return None
        chapters[at] = {"start": at, "name": name, "picture": picture}
    return [chapters[at] for at in sorted(chapters)]
