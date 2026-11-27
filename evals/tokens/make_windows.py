"""Saves the five windows in windows/ from the test fixture, reading it through the real backend.

Run on a Mac with the Accessibility permission. It starts the fixture itself and touches nothing
else:  uv run python -m evals.tokens.make_windows"""

import json
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path

from AppKit import NSScreen

from axtree_mcp.backends.macos import MacBackend
from axtree_mcp.core.model import Element
from axtree_mcp.core.roles import Role
from evals.tokens.encode import WINDOWS, element_to_dict

FIXTURE = Path(__file__).parents[2] / "tests" / "fixture_app" / "app.py"


def contains(el: Element, role: Role) -> bool:
    return el.role is role or any(contains(c, role) for c in el.children)


def has_text(el: Element, start: str) -> bool:
    return el.value.startswith(start) or any(has_text(c, start) for c in el.children)


def find(el: Element, name: str) -> Element | None:
    if el.name == name:
        return el
    return next((f for c in el.children if (f := find(c, name))), None)


def first(el: Element, role: Role) -> Element | None:
    if el.role is role:
        return el
    return next((f for c in el.children if (f := first(c, role))), None)


def table_of(el: Element) -> Element | None:
    """The deepest element that holds rows."""
    for c in el.children:
        if (t := table_of(c)) is not None:
            return t
    return el if any(c.role is Role.ROW for c in el.children) else None


def slices(root: Element) -> dict[str, Element]:
    """The form, the native table, the web article and the web table. WebKit gives a page as one
    flat list, so the article is what comes before the first table cell."""
    web = first(root, Role.WEB)
    assert web is not None
    native = [c for c in root.children if not contains(c, Role.ROW) and not contains(c, Role.WEB)]
    cut = next(i for i, c in enumerate(web.children) if has_text(c, "Cell "))
    return {
        "form": replace(root, children=native),
        "table": table_of(root) or root,
        "web-article": replace(web, children=web.children[:cut]),
        "web-table": replace(web, children=web.children[cut:]),
    }


def visible(frame: tuple[float, ...], window: tuple[float, ...]) -> tuple[float, float]:
    """The part of a slice that is on the window, in points: what a screenshot would show."""
    x, y, w, h = frame
    wx, wy, ww, wh = window
    return (max(0.0, min(x + w, wx + ww) - max(x, wx)), max(0.0, min(y + h, wy + wh) - max(y, wy)))


def save(
    name: str, tree: Element, after: Element | None, press: str | None, scale: float,
    window: tuple[float, ...],
) -> None:  # fmt: skip
    assert tree.frame, name
    w, h = visible(tree.frame, window)
    pixels = [round(w * scale), round(h * scale)]
    data = {"name": name, "pixels": pixels, "press": press, "tree": element_to_dict(tree)}
    data["after"] = element_to_dict(after) if after else None
    (WINDOWS / f"{name}.json").write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    print("saved", name, pixels)


def main() -> None:
    scale = float(NSScreen.mainScreen().backingScaleFactor())
    proc = subprocess.Popen([sys.executable, str(FIXTURE)], stdout=subprocess.PIPE, text=True)
    try:
        assert proc.stdout and proc.stdout.readline().strip() == "ready"
        backend = MacBackend()
        for _ in range(100):
            root = backend.read(proc.pid).root
            if find(root, "Web send"):
                break
            time.sleep(0.1)
        WINDOWS.mkdir(parents=True, exist_ok=True)
        frame = root.frame or (0.0, 0.0, 0.0, 0.0)
        before = slices(root)
        # one press each, then the same slice again, then the press undone
        for name, target in (("form", "Wrap"), ("table", "Row 2"), ("web-article", "Web send")):
            table = table_of(root)
            el = table.children[2] if target.startswith("Row") and table else find(root, target)
            assert el is not None and backend.perform(el.key, "press").status.value == "sent"
            time.sleep(0.4)
            after = slices(backend.read(proc.pid).root)[name]
            save(name, before[name], after, target, scale, frame)
            if target == "Wrap":
                backend.perform(el.key, "press")
        save("web-table", before["web-table"], None, None, scale, frame)
        opener = find(root, "Open sheet")
        assert opener is not None
        backend.perform(opener.key, "press")
        time.sleep(0.6)
        sheet = backend.read(proc.pid)
        close = find(sheet.root, "Close sheet")
        assert close is not None
        backend.perform(close.key, "press")
        time.sleep(0.6)
        win = backend.read(proc.pid).root
        save("sheet", sheet.root, win, "Close sheet", scale, sheet.root.frame or frame)
    finally:
        proc.terminate()
        proc.wait(5)


if __name__ == "__main__":
    main()
