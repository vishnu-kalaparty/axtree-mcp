"""Helpers shared by every tier: table tests, the fixture files (where invisible and look-alike
characters are escapes) and the tree helpers. Pure Python, so the small tier can import it on any
system."""

import csv
import itertools
import json
import re
from collections.abc import Awaitable, Callable, Iterable, Iterator, Sequence
from pathlib import Path
from typing import Any

from axtree_mcp.core.model import Element
from axtree_mcp.core.roles import Role

FIXTURES = Path(__file__).parent / "fixtures"


def _table(names: str | Sequence[str], rows: Iterable) -> Iterator[tuple[dict[str, Any], bool]]:
    """Each row as keyword arguments, and whether it carries an xfail mark (a known gap)."""
    keys = [n.strip() for n in names.split(",")] if isinstance(names, str) else list(names)
    for row in rows:
        values = row.values if hasattr(row, "marks") else row if len(keys) > 1 else (row,)
        gap = any(m.name == "xfail" for m in getattr(row, "marks", ()))
        yield dict(zip(keys, values, strict=True)), gap


def _verdict(bad: list[str], args: dict[str, Any], gap: bool, error: AssertionError | None) -> None:
    shown = ", ".join(f"{k}={v!r}" for k, v in args.items())[:200]
    if error is not None and not gap:
        bad.append(f"{shown}: {error}")
    elif error is None and gap:
        bad.append(f"{shown}: passes now, so drop its xfail mark")


def _done(bad: list[str], total: int) -> None:
    assert not bad, f"{len(bad)} of {total} rows wrong:\n" + "\n".join(bad)


def every(
    names: str | Sequence[str], rows: Iterable, check: Callable[..., None], /, **fixed
) -> None:
    """A table as one test, the way Go writes table tests: check runs on every row with the row's
    values by name (and any fixtures in fixed), and the test fails once, listing each row that
    broke. A row marked xfail is a known gap: it must still fail, and says so when it passes."""
    bad, total = [], 0
    for args, gap in _table(names, rows):
        total += 1
        try:
            check(**args, **fixed)
            error = None
        except AssertionError as e:
            error = e
        _verdict(bad, args, gap, error)
    _done(bad, total)


async def every_async(
    names: str | Sequence[str], rows: Iterable, check: Callable[..., Awaitable[None]], /, **fixed
) -> None:
    """every, for a check that is a coroutine."""
    bad, total = [], 0
    for args, gap in _table(names, rows):
        total += 1
        try:
            await check(**args, **fixed)
            error = None
        except AssertionError as e:
            error = e
        _verdict(bad, args, gap, error)
    _done(bad, total)


def find(el: Element, name: str) -> Element | None:
    """The first element with this name, depth first."""
    if el.name == name:
        return el
    return next((f for c in el.children if (f := find(c, name))), None)


def walk(el: Element) -> Iterator[Element]:
    yield el
    for c in el.children:
        yield from walk(c)


def unescape(s: str) -> str:
    return re.sub(
        r"\\u([0-9A-Fa-f]{4})|\\U([0-9A-Fa-f]{8})", lambda m: chr(int(m[1] or m[2], 16)), s
    )


def read_csv(name: str) -> list[tuple[str, str]]:
    with (FIXTURES / name).open(encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))[1:]
    return [(unescape(a), b) for a, b in rows]


def read_lines(name: str) -> list[str]:
    text = (FIXTURES / name).read_text(encoding="utf-8")
    return [unescape(line) for line in text.split("\n") if line]


def load_tree(name: str) -> Element:
    """A saved window as an Element tree; an element with no "key" gets a number."""
    counter = itertools.count(1)

    def build(d: dict) -> Element:
        return Element(
            Role(d["role"]),
            d.get("name", ""),
            d.get("value", ""),
            frozenset(d.get("states", [])),
            tuple(d["frame"]) if d.get("frame") else None,
            tuple(d.get("actions", [])),
            [build(c) for c in d.get("children", [])],
            d["key"] if "key" in d else next(counter),
            d.get("selectable", False),
        )

    return build(json.loads((FIXTURES / "trees" / f"{name}.json").read_text(encoding="utf-8")))
