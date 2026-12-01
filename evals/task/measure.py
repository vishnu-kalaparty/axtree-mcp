"""One scripted task through the real server and backend over stdio, the transport an MCP client
uses, measured against a screenshot after every step. No model is involved: the steps are fixed,
so the numbers are the replies alone.

    uv run python -m evals.task.measure                          estimates, writes RESULTS.md
    uv run --with anthropic python -m evals.task.measure --count  counts tokens with the API

The task fills the fixture's form and sends it: read, type Name, type Notes, press Wrap, set
Quality, press Send (which asks; the eval answers yes). It runs twice, one step per call and all
five steps in one call. Without --count, tokens of text are characters / 4 (an ESTIMATE) and the
screenshot side is the published rule on the window's pixel size. With --count, both are counted
by the token counting endpoint (free, needs ANTHROPIC_API_KEY): each reply, and a real capture of
the same window taken through ax_capture. A screenshot agent looks once at the start and once
after each step, so the screenshot side is six looks."""

import argparse
import asyncio
import base64
import datetime
import re
import statistics
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path

from mcp import Client, StdioServerParameters
from mcp.types import ElicitResult

from axtree_mcp.backends.macos import MacBackend, permission
from evals.tokens.encode import screenshot_tokens
from evals.tokens.measure import commit

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
FIXTURE = ROOT / "tests" / "fixture_app" / "app.py"
RUNS = 5
COUNT_MODEL = "claude-opus-5-5"  # counts are model specific; this tokenizer counts the most
LOOKS = 1 + 5  # one look at the start and one after each of the five steps

Call = tuple[str, str, float]  # tool, reply text, milliseconds


async def accept(_ctx, _params) -> ElicitResult:
    return ElicitResult(action="accept", content={"scope": "once"})


def server(pid: int, *app: str) -> StdioServerParameters:
    """The CLI as an MCP client starts it: a subprocess over stdio, pinned to one process (the
    fixture, or the app given as NAME BUNDLE_ID)."""
    args = ["-m", "evals.task.stdio_server", str(pid), *app]
    return StdioServerParameters(command=sys.executable, args=args, cwd=str(ROOT))


def ref(outline: str, name: str) -> str:
    """The element name for a label: inside the brackets for fields, after them for buttons."""
    m = re.search(rf"\[[a-z ]+ (e\d+) {re.escape(name)}\]", outline) or re.search(
        rf"\[[a-z ]+ (e\d+)\] {re.escape(name)}(?: \(|$)", outline, re.M
    )
    assert m, f"no {name!r} in the outline"
    return m[1]


async def task(pid: int, batched: bool) -> list[Call]:
    """Each call of one run. Starting the server is not timed; each call is timed from the
    request leaving to the reply arriving."""
    calls: list[Call] = []
    async with Client(server(pid), elicitation_callback=accept) as c:  # type: ignore[arg-type]

        async def call(tool: str, **args) -> str:
            t = time.perf_counter()
            r = await c.call_tool(tool, args)
            ms = (time.perf_counter() - t) * 1000
            out = "\n".join(b.text for b in r.content if hasattr(b, "text"))  # type: ignore[union-attr]
            calls.append((tool, out, ms))
            return out

        outline = await call("ax_read", mode="outline", app="Fixture")
        steps = [
            {"ref": ref(outline, "Name"), "action": "type", "text": "Ada Lovelace"},
            {"ref": ref(outline, "Notes"), "action": "type", "text": "Ship the report on Friday"},
            {"ref": ref(outline, "Wrap"), "action": "press"},
            {"ref": ref(outline, "Quality"), "action": "set_value", "text": "80"},
            {"ref": ref(outline, "Send"), "action": "press"},
        ]
        if batched:
            out = await call("ax_act", steps=steps)
            assert out.count("Done") == len(steps), out
        else:
            for s in steps:
                out = await call("ax_act", **s)
                assert out.startswith("1. Done"), out
    return calls


async def capture(pid: int) -> tuple[str, str] | None:
    """(media type, base64 data) of the fixture window through ax_capture, or None when this
    terminal lacks Screen Recording."""
    async with Client(server(pid), elicitation_callback=accept) as c:  # type: ignore[arg-type]
        r = await c.call_tool("ax_capture", {"app": "Fixture"})
    for b in r.content:
        if getattr(b, "type", "") == "image":
            return b.mime_type, b.data  # type: ignore[union-attr]
    return None


def blank_png(w: int, h: int) -> bytes:
    """A black PNG of this size: image tokens depend only on the size, so it counts the same as a
    screenshot of the window without capturing the screen."""

    def chunk(kind: bytes, body: bytes) -> bytes:
        crc = struct.pack(">I", zlib.crc32(kind + body))
        return struct.pack(">I", len(body)) + kind + body + crc

    rows = b"".join(b"\x00" + bytes(3 * w) for _ in range(h))
    head = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", head)
        + chunk(b"IDAT", zlib.compress(rows, 9))
        + (chunk(b"IEND", b""))
    )


def counter():
    """A function that counts one user turn's tokens, less the fixed cost of a user turn
    (measured with a one-character message, taken as one token)."""
    from anthropic import Anthropic

    client = Anthropic()

    def raw(content) -> int:
        msgs = [{"role": "user", "content": content}]
        return client.messages.count_tokens(model=COUNT_MODEL, messages=msgs).input_tokens

    wrapper = raw(".") - 1
    return lambda content: raw(content) - wrapper


def window_tokens(pid: int) -> tuple[tuple[int, int], int]:
    from AppKit import NSScreen

    frame = MacBackend().read(pid).frame
    assert frame, "the fixture window has no frame"
    scale = float(NSScreen.mainScreen().backingScaleFactor())
    px = (round(frame[2] * scale), round(frame[3] * scale))
    return px, screenshot_tokens(*px)


def summary(runs: list[list[Call]]) -> dict[str, float]:
    chars = statistics.median(sum(len(text) for _t, text, _ms in r) for r in runs)
    acts = [ms for r in runs for t, _x, ms in r if t == "ax_act"]
    return {
        "calls": len(runs[0]),
        "chars": chars,
        "tokens": chars / 4,
        "act_ms": statistics.median(acts),
        "task_ms": statistics.median(sum(ms for *_x, ms in r) for r in runs),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", action="store_true", help="count tokens with the API")
    count = ap.parse_args().count
    if sys.platform != "darwin" or not permission.granted():
        sys.exit("Needs macOS and the Accessibility permission for this terminal.")
    proc = subprocess.Popen(
        [sys.executable, str(FIXTURE)], stdout=subprocess.PIPE, text=True, stdin=subprocess.DEVNULL
    )
    try:
        assert proc.stdout and proc.stdout.readline().strip() == "ready"
        backend = MacBackend()
        for _ in range(100):  # the page loads after the window
            if "Web send" in repr(backend.read(proc.pid).root):
                break
            time.sleep(0.1)
        px, shot = window_tokens(proc.pid)
        step = [asyncio.run(task(proc.pid, False)) for _ in range(RUNS)]
        batch = [asyncio.run(task(proc.pid, True)) for _ in range(RUNS)]
        image = asyncio.run(capture(proc.pid)) if count else None
    finally:
        proc.terminate()
        proc.wait(5)

    s, b = summary(step), summary(batch)
    how = "estimated, characters / 4"
    shot_how = "the published rule on the window's pixel size"
    if count:
        n = counter()
        s["tokens"] = sum(n(text) for _t, text, _ms in step[0])  # replies repeat run to run
        b["tokens"] = sum(n(text) for _t, text, _ms in batch[0])
        how = f"counted by the token counting endpoint for {COUNT_MODEL}"
        if image:
            shot_how = f"a real capture of the window, counted the same way for {COUNT_MODEL}"
        else:  # no Screen Recording: an image of the window's size counts the same
            image = ("image/png", base64.b64encode(blank_png(*px)).decode())
            shot_how = (
                f"an image of the window's pixel size (image tokens depend only on size), "
                f"counted the same way for {COUNT_MODEL}"
            )
        source = {"type": "base64", "media_type": image[0], "data": image[1]}
        shot = n([{"type": "image", "source": source}])
    base = LOOKS * shot

    def way(name: str, w: dict[str, float]) -> str:
        return (
            f"| {name} | {w['calls']:.0f} | {w['chars']:,.0f} | {w['tokens']:,.0f} "
            f"| {w['act_ms']:.0f} ms | {w['task_ms']:.0f} ms |"
        )

    def cut(t: float) -> str:
        return f"{t / base:.1%} of the screenshot tokens ({base / t:.0f}x fewer)"

    rows = [
        f"| Screenshot after every step | {LOOKS} | n/a | {base:,} | n/a | n/a |",
        way("axtree, one step per call", s),
        way("axtree, five steps in one call", b),
    ]
    text = "\n".join(
        [
            "# Task table: fill and send a form",
            "",
            f"Measured {datetime.date.today()} at commit {commit()}, on darwin, Python "
            f"{sys.version.split()[0]}. No model ran the task. Median of {RUNS} runs of each way.",
            "",
            "The task: read the fixture window, type Name, type Notes, press Wrap, set Quality, "
            "press Send (the server asks; the eval answers yes). The window is the whole fixture "
            f"(native controls, a 500-row table and a WebKit page), {px[0]}x{px[1]} pixels.",
            "",
            f"Reply tokens are {how}. A screenshot is {shot:,} tokens, {shot_how}; the screenshot "
            f"row is {LOOKS} looks (the start and after each step). Both leave out the model's own "
            "output, which both ways share.",
            "",
            "| Way | Calls | Reply characters | Tokens | Median ax_act | Whole task |",
            "|---|---|---|---|---|---|",
            *rows,
            "",
            f"One step per call: {cut(s['tokens'])}. Five steps in one call: {cut(b['tokens'])}.",
            "",
            "Each run starts the server as an MCP client does, a subprocess over stdio, and its "
            "start is not timed. The times are from each request to its reply, with no model "
            "turn between calls.",
            "",
        ]
    )
    (HERE / "RESULTS.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
