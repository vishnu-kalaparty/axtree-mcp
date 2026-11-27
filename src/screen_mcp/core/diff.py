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


def _ref(line: str) -> str | None:
    m = _REF.match(line)
    return m[1] if m else None


def compare(prev: list[str] | None, lines: list[str]) -> Full | Changes | Unchanged:
    if prev is None:
        return Full(lines)
    old, new = set(prev), set(lines)
    added = [x for x in lines if x not in old]
    removed = [x for x in prev if x not in new]
    if not added and not removed:
        return Unchanged()
    if len(added) + len(removed) > len(lines) // 2:
        return Full(lines)
    removed_refs = {r for x in removed if (r := _ref(x))}  # a name in both reads: one change
    paired = {r for x in added if (r := _ref(x)) in removed_refs}
    out = [("~ " if _ref(x) in paired else "+ ") + x for x in added]
    return Changes(out + ["- " + x for x in removed if _ref(x) not in paired])
