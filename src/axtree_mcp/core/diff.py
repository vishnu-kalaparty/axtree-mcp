"""Compares a read with the last one of the same window: all of it, the changes, or nothing."""

import re
from dataclasses import dataclass

_REF = re.compile(r"\[[^\]\s]+ (e\d+)[ \]]")


@dataclass(frozen=True)
class Full:
    lines: list[str]


@dataclass(frozen=True)
class Changes:
    lines: list[str]  # "~ new line", "+ added line", "- removed line"


@dataclass(frozen=True)
class Unchanged:
    pass


@dataclass(frozen=True)
class After:
    """What changed after an action: lines to show, how many more changed than are shown."""

    lines: list[str]
    more: int = 0
    text: bool = False  # the lines are text lines: only the text changed, not the outline


def after_action(
    outline_before: list[str] | None,
    outline_now: list[str],
    text_before: list[str] | None,
    text_now: list[str],
    cap: int = 12,
) -> After | None:
    """The reply to an action, from one read rendered both ways. The changed outline lines when
    there are any; else the changed text lines (a counter, a "Saved" note), at most `cap`.
    None when neither changed."""
    changed = compare(outline_before, outline_now)
    if not isinstance(changed, Unchanged):
        return After(changed.lines)
    shown = _changes(text_before, text_now)[0] if text_before is not None else []
    if not shown:
        return None
    return After(shown[:cap], max(0, len(shown) - cap), text=True)


def _ref(line: str) -> str | None:
    m = _REF.match(line)
    return m[1] if m else None


def _changes(prev: list[str], lines: list[str]) -> tuple[list[str], int]:
    """The changed lines, and how many lines were added or removed. "~ new" is a line whose name
    is in both reads; "+ new" and "- old" are the rest."""
    old, new = set(prev), set(lines)
    added = [x for x in lines if x not in old]
    removed = [x for x in prev if x not in new]
    removed_refs = {r for x in removed if (r := _ref(x))}
    paired = {r for x in added if (r := _ref(x)) in removed_refs}
    out = [("~ " if _ref(x) in paired else "+ ") + x for x in added]
    return out + ["- " + x for x in removed if _ref(x) not in paired], len(added) + len(removed)


def compare(prev: list[str] | None, lines: list[str]) -> Full | Changes | Unchanged:
    if prev is None:
        return Full(lines)
    out, raw = _changes(prev, lines)
    if not raw:
        return Unchanged()
    return Full(lines) if raw > len(lines) // 2 else Changes(out)
