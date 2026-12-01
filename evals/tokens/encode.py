"""The five ways to give a model one window, as text sizes. Nothing here calls a model.

Every function returns what would be sent: a string, or for the screenshot a token count by the
published rule. Standard library and axtree_mcp.core only, so it runs on any system."""

import itertools
import json
import math
from pathlib import Path
from typing import Any

from axtree_mcp.core import fold
from axtree_mcp.core.diff import after_action
from axtree_mcp.core.model import Element
from axtree_mcp.core.outline import outline
from axtree_mcp.core.refs import RefTable
from axtree_mcp.core.roles import Role
from axtree_mcp.core.text import wrap

WINDOWS = Path(__file__).parent / "windows"
PATCH = 28
STANDARD = (1568, 1568)  # longest side in pixels, most patches: the usual image size
HIGH = (2576, 4784)  # the same, for a model that takes high-resolution images


def screenshot_tokens(width: int, height: int, tier: tuple[int, int] = STANDARD) -> int:
    """The published rule: ceil(w/28) * ceil(h/28), after the image is resized to fit the tier's
    long side and, if it still needs more patches than the tier allows, shrunk until it does not."""
    longest, most = tier
    long_side = max(width, height)
    for side in range(min(long_side, longest), 0, -1):
        w = max(1, round(width * side / long_side))
        h = max(1, round(height * side / long_side))
        patches = math.ceil(w / PATCH) * math.ceil(h / PATCH)
        if patches <= most:
            return patches
    return 1


def element_from_dict(d: dict[str, Any], counter: itertools.count | None = None) -> Element:
    counter = counter or itertools.count(1)
    return Element(
        Role(d["role"]),
        d.get("name", ""),
        d.get("value", ""),
        frozenset(d.get("states", [])),
        tuple(d["frame"]) if d.get("frame") else None,
        tuple(d.get("actions", [])),
        [element_from_dict(c, counter) for c in d.get("children", [])],
        next(counter),
        d.get("selectable", False),
    )


def element_to_dict(el: Element) -> dict[str, Any]:
    d: dict[str, Any] = {"role": el.role.value}
    for name in ("name", "value"):
        if getattr(el, name):
            d[name] = getattr(el, name)
    if el.states:
        d["states"] = sorted(el.states)
    if el.frame:
        d["frame"] = list(el.frame)
    if el.actions:
        d["actions"] = list(el.actions)
    if el.selectable:
        d["selectable"] = True
    if el.children:
        d["children"] = [element_to_dict(c) for c in el.children]
    return d


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def lines(root: Element, text: bool) -> list[str]:
    frame = root.frame
    return fold.runs(outline(root, RefTable(), frame, text).lines)


def outline_read(root: Element) -> str:
    return wrap(lines(root, False), "App", "Window")


def text_read(root: Element) -> str:
    return wrap(lines(root, True), "App", "Window")


def raw_tree(root: Element) -> str:
    """Every element with every field the core keeps, as compact JSON."""
    return json.dumps(element_to_dict(root), separators=(",", ":"), ensure_ascii=False)


def after_press(before: Element, after: Element, pressed: str) -> str:
    """What ax_act sends back after one press: the step line, then the changed outline lines, or
    when only text changed, the changed text lines (at most 12)."""
    got = after_action(
        lines(before, False), lines(after, False), lines(before, True), lines(after, True)
    )
    say = f"1. Done: press {pressed}."
    if got is None:
        return say + "\nNo visible change."
    more = f"\n({got.more} more changed lines; read with mode text)" if got.more else ""
    return f"{say}\n{wrap(got.lines, 'App', 'Window')}{more}"


def sizes(window: dict[str, Any]) -> dict[str, int | None]:
    """Characters of each text encoding, and the screenshot's tokens by the rule."""
    tree = element_from_dict(window["tree"])
    out: dict[str, int | None] = {
        "screenshot_tokens": screenshot_tokens(*window["pixels"]),
        "screenshot_high_tokens": screenshot_tokens(*window["pixels"], tier=HIGH),
        "raw_chars": len(raw_tree(tree)),
        "outline_chars": len(outline_read(tree)),
        "text_chars": len(text_read(tree)),
        "press_chars": None,
    }
    if window.get("after"):
        after = element_from_dict(window["after"])
        out["press_chars"] = len(after_press(tree, after, window["press"]))
    return out
