"""Helpers for the fixture files, where invisible and look-alike characters are escapes."""

import csv
import itertools
import json
import re
from pathlib import Path

from screen_mcp.core.model import Element
from screen_mcp.core.roles import Role

FIXTURES = Path(__file__).parent / "fixtures"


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
            d.get("landmark", ""),
            d.get("selectable", False),
        )

    return build(json.loads((FIXTURES / "trees" / f"{name}.json").read_text(encoding="utf-8")))
