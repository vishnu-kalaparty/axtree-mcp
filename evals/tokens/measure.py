"""Measures the five encodings of each saved window and writes RESULTS.md.

    uv run python -m evals.tokens.measure          the saved windows, and live reads of the fixture
    uv run python -m evals.tokens.measure --live   the app in front instead (run it yourself)

Characters are counted. Tokens for text are an ESTIMATE: characters / 4. The screenshot column is
the published rule, applied to the window's pixel size; it is a rule, not a measurement."""

import argparse
import asyncio
import datetime
import json
import math
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from mcp import Client

from axtree_mcp.backends.fake import FakeScreen
from axtree_mcp.server import build
from evals.tokens import encode

HERE = Path(__file__).parent
HEADER = [
    "Window",
    "Pixels",
    "Screenshot (rule, tokens)",
    "Screenshot, high resolution (rule, tokens)",
    "Raw tree",
    "Outline",
    "Text",
    "After one press",
]


def est(chars: int | None) -> str:
    return "n/a" if chars is None else f"{chars:,} / ~{math.ceil(chars / 4):,}"


def row(name: str, pixels: list[int] | tuple[int, int], s: dict[str, Any]) -> str:
    cells = [
        name,
        f"{pixels[0]}x{pixels[1]}",
        f"{s['screenshot_tokens']:,}",
        f"{s['screenshot_high_tokens']:,}",
        est(s["raw_chars"]),
        est(s["outline_chars"]),
        est(s["text_chars"]),
        est(s["press_chars"]),
    ]
    return "| " + " | ".join(cells) + " |"


def table(rows: list[str]) -> str:
    head = "| " + " | ".join(HEADER) + " |\n|" + "---|" * len(HEADER)
    return "\n".join([head, *rows])


def saved_rows() -> list[str]:
    out = []
    for path in sorted(encode.WINDOWS.glob("*.json")):
        w = encode.load(path)
        out.append(row(w["name"], w["pixels"], encode.sizes(w)))
    return out


def live_fixture_times() -> dict[str, str]:
    """Read time of the fixture through the real backend, median of 7 reads, in milliseconds."""
    if sys.platform != "darwin":
        return {}
    from axtree_mcp.backends.macos import MacBackend, permission

    if not permission.granted():
        return {}
    fixture = HERE.parents[1] / "tests" / "fixture_app" / "app.py"
    proc = subprocess.Popen([sys.executable, str(fixture)], stdout=subprocess.PIPE, text=True)
    try:
        assert proc.stdout and proc.stdout.readline().strip() == "ready"
        backend = MacBackend()
        for _ in range(100):  # the page loads after the window
            if "Web send" in repr(backend.read(proc.pid).root):
                break
            time.sleep(0.1)
        times = []
        for _ in range(7):
            t = time.perf_counter()
            backend.read(proc.pid)
            times.append((time.perf_counter() - t) * 1000)
        spread = f"{min(times):.0f}-{max(times):.0f} ms"
        label = "whole fixture window (native controls, 500-row table, web page)"
        return {label: f"{statistics.median(times):.0f} ms median, {spread}"}
    finally:
        proc.terminate()
        proc.wait(5)


def live_row() -> str:
    """One row for the app the user used last, read through the real backend."""
    from AppKit import NSScreen

    from axtree_mcp.backends.macos import MacBackend

    backend = MacBackend()
    app = backend.front_app()
    if app is None:
        sys.exit("No app in front other than this terminal.")
    snap = backend.read(app.pid)
    scale = float(NSScreen.mainScreen().backingScaleFactor())
    frame = snap.frame or (0, 0, 0, 0)
    pixels = (round(frame[2] * scale), round(frame[3] * scale))
    tree = snap.root
    s = {
        "screenshot_tokens": encode.screenshot_tokens(*pixels) if all(pixels) else 0,
        "screenshot_high_tokens": encode.screenshot_tokens(*pixels, tier=encode.HIGH)
        if all(pixels)
        else 0,
        "raw_chars": len(encode.raw_tree(tree)),
        "outline_chars": len(encode.outline_read(tree)),
        "text_chars": len(encode.text_read(tree)),
        "press_chars": None,
    }
    return row(app.name, pixels, s)


def commit() -> str:
    """The short commit, and "-dirty" after it when the tree has changes: a number measured on
    code nobody can check out is not a number at any commit."""
    run = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    sha = run.stdout.strip()
    if not sha:
        return "unknown"
    state = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True)
    return f"{sha}-dirty" if state.stdout.strip() else sha


def tool_list() -> str:
    """The size of what a client loads before any call: the instructions, and the name,
    description and input schema of every tool."""

    async def listed() -> int:
        async with Client(build(FakeScreen())) as c:
            tools = (await c.list_tools()).tools
            parts = [c.instructions or ""] + [
                json.dumps([t.name, t.description, t.input_schema], ensure_ascii=False)
                for t in tools
            ]
            return len("".join(parts))

    return est(asyncio.run(listed()))


def write_results() -> None:
    times = live_fixture_times()
    lines = [
        "# Token table, tier 1",
        "",
        f"Measured {datetime.date.today().isoformat()} at commit {commit()}, "
        f"on {sys.platform}, Python {sys.version.split()[0]}. No model was involved.",
        "",
        "Each cell is `characters / estimated tokens`. The estimate is characters / 4 and is an",
        "estimate, not a count from a tokenizer. The screenshot column is the published rule",
        "`ceil(w/28) * ceil(h/28)` on the pixel size, after resizing to fit 1,568 px on the long",
        "side and at most 1,568 patches; the high-resolution column does the same with 2,576 px",
        "and at most 4,784 patches. Both are rules, not measurements. Every text cell is the",
        "wrapped reply the model would receive.",
        "",
        table(saved_rows()),
        "",
        "Windows are slices of the test fixture, read through the real backend. The web",
        "windows are WebKit, not Chromium or Electron. Pixel sizes are the part of the slice",
        "on the window, at the display's scale.",
        "",
        "`After one press` is the whole reply of ax_act to one press: the step line, then the",
        "changed outline lines; when the outline did not change but the text did (a counter, a",
        'note), the changed text lines instead, at most 12; and the words "No visible change"',
        "only when neither changed. The sheet's press closes it, so its reply is the whole window",
        "behind it. The web-table window has no press.",
        "",
        "## Tool list",
        "",
        "The instructions and the tool definitions, which a client loads once per session: "
        f"{tool_list()} (characters / estimated tokens).",
        "",
        "## Read time, live",
        "",
    ]
    lines += [f"- {k}: {v}" for k, v in times.items()] or ["- not measured on this system"]
    (HERE / "RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--live", action="store_true", help="read the app in front instead")
    if ap.parse_args().live:
        print(table([live_row()]))
    else:
        write_results()


if __name__ == "__main__":
    main()
