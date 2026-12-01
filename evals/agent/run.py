"""A model does one task two ways, with the same model, prompt and settings: through this server's
tools, or through Anthropic's computer use toolset on screenshots. Each run starts a fresh form
and is graded by what the form holds afterwards, not by the model's own report.

    uv run --env-file FILE --with anthropic --with websockets python -m evals.agent.run \\
        [--setting app|browser] [--browser chrome|brave] [--runs 3]

FILE holds ANTHROPIC_API_KEY. Settings:
- app: the native test window. The screenshot arm sees only that window and sends real pointer
  and key events into it (needs Screen Recording), so leave the Mac alone while it runs.
- browser: a local form page in a browser started on its own new, empty profile. The screenshot
  arm sees and acts through the browser's DevTools protocol, page only; the axtree arm reads the
  browser window through accessibility. The page reports what was sent to a local server.
It spends API tokens; RESULTS.md gives the measured cost of every run."""

import argparse
import asyncio
import datetime
import json
import statistics
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from anthropic import AsyncAnthropic
from mcp import Client
from mcp.types import ElicitResult

from axtree_mcp.backends.macos import MacBackend, permission
from evals.agent.graders import grade_page, grade_window
from evals.task.measure import FIXTURE, server
from evals.tokens.measure import commit

HERE = Path(__file__).parent
MODEL = "claude-opus-5-5"
EFFORT = "medium"  # the model's default, set so both arms match
MAX_TURNS = 30
PRICE = {"input": 4.0, "output": 20.0, "cache_read": 0.20, "cache_write": 5.0}  # $ per MTok
FORM = (  # values in quotes, so a sentence's full stop is not taken for part of one
    'fill in the form. Name: "Ada Lovelace". Notes: "Ship the report on Friday". Turn Wrap on. '
    "Set Quality to 80. Then press Send."
)
PLACE = {"app": "the Fixture window", "browser": "the browser window showing the Fixture form"}


@dataclass
class Run:
    arm: str
    turns: int = 0
    calls: int = 0
    screenshots: int = 0
    asks: int = 0
    tokens: dict[str, int] = field(
        default_factory=lambda: dict.fromkeys(("input", "output", "cache_read", "cache_write"), 0)
    )
    seconds: float = 0.0
    stop: str = ""
    checks: dict[str, bool] = field(default_factory=dict)
    sent: object = None  # what the form held or posted, for reading a failure
    answer: str = ""  # the model's last words
    trace: list[dict] = field(default_factory=list)  # every tool call, in order

    def add(self, usage) -> None:
        self.tokens["input"] += usage.input_tokens or 0
        self.tokens["output"] += usage.output_tokens or 0
        self.tokens["cache_read"] += getattr(usage, "cache_read_input_tokens", 0) or 0
        self.tokens["cache_write"] += getattr(usage, "cache_creation_input_tokens", 0) or 0

    @property
    def input_total(self) -> int:
        t = self.tokens
        return t["input"] + t["cache_read"] + t["cache_write"]

    @property
    def cost(self) -> float:
        return sum(self.tokens[k] * PRICE[k] for k in PRICE) / 1e6

    @property
    def ok(self) -> bool:
        return bool(self.checks) and all(self.checks.values())


def start_fixture() -> subprocess.Popen:
    proc = subprocess.Popen(
        [sys.executable, str(FIXTURE)], stdout=subprocess.PIPE, text=True, stdin=subprocess.DEVNULL
    )
    assert proc.stdout and proc.stdout.readline().strip() == "ready"
    backend = MacBackend()
    for _ in range(100):  # the page loads after the window
        if "Web send" in repr(backend.read(proc.pid).root):
            break
        time.sleep(0.1)
    return proc


def form_prompt(setting: str) -> tuple[str, str]:
    """The system prompt and task of the form comparison."""
    system = (
        f"You operate apps on the user's Mac. Work only in {PLACE[setting]}. "
        "When the task is done, say so in one sentence."
    )
    return system, f"In {PLACE[setting]}, {FORM}"


async def loop(api: AsyncAnthropic, run: Run, system: str, prompt: str, tools: list, act) -> None:
    """The plain agent loop, the same for every arm: call, run every tool use, send the results.
    The model's last words are kept as the run's answer."""
    messages: list = [{"role": "user", "content": prompt}]
    for _ in range(MAX_TURNS):
        resp = await api.messages.create(
            model=MODEL,
            max_tokens=16000,
            system=system,
            tools=tools,
            messages=messages,
            output_config={"effort": EFFORT},
            cache_control={"type": "ephemeral"},
        )
        run.turns += 1
        run.add(resp.usage)
        run.stop = resp.stop_reason or ""
        messages.append({"role": "assistant", "content": resp.content})
        words = " ".join(b.text for b in resp.content if b.type == "text").strip()
        run.answer = words or run.answer
        if resp.stop_reason == "pause_turn":
            continue
        uses = [b for b in resp.content if b.type == "tool_use"]
        if resp.stop_reason == "refusal" or not uses:
            return
        run.calls += len(uses)
        results = await act(uses)
        for u, r in zip(uses, results, strict=True):
            said = " ".join(c.get("text", "") for c in r["content"] if c.get("type") == "text")
            run.trace.append(
                {"turn": run.turns, "tool": u.name, "input": u.input, "reply": said[:300],
                 "error": bool(r.get("is_error"))}
            )  # fmt: skip
        messages.append({"role": "user", "content": results})
    run.stop = "turn cap"


def with_server_text(system: str, instructions: str) -> str:
    """The server's own instructions follow the system prompt, as Claude Code passes them on."""
    if not instructions:
        return system
    return f"{system}\n\n# MCP Server Instructions\n\n## axtree\n{instructions}"


async def axtree_arm(
    api: AsyncAnthropic,
    setting: str,
    pid: int,
    *app: str,
    prompt: tuple[str, str] | None = None,
    variant=None,
) -> Run:
    """The model with this server's tools. prompt: (system, task), the form's by default.
    variant: a function (instructions, tools) -> (instructions, tools) that rewrites the text the
    model sees, to try a change before it goes into the server."""
    run = Run("axtree")

    async def accept(_ctx, _params) -> ElicitResult:
        run.asks += 1
        return ElicitResult(action="accept", content={"scope": "once"})

    async with Client(server(pid, *app), elicitation_callback=accept) as mcp:  # type: ignore[arg-type]
        listed = await mcp.list_tools()
        tools = [
            {"name": t.name, "description": t.description or "", "input_schema": t.input_schema}
            for t in listed.tools
        ]
        instructions = mcp.instructions or ""
        if variant:
            instructions, tools = variant(instructions, tools)
        system, task = prompt or form_prompt(setting)
        system = with_server_text(system, instructions)

        async def act(uses) -> list:
            out = []
            for u in uses:
                r = await mcp.call_tool(u.name, u.input)
                content = []
                for b in r.content:
                    if b.type == "text":
                        content.append({"type": "text", "text": b.text})  # type: ignore[union-attr]
                    elif b.type == "image":
                        src = {"type": "base64", "media_type": b.mime_type, "data": b.data}  # type: ignore[union-attr]
                        content.append({"type": "image", "source": src})
                        run.screenshots += 1
                out.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": u.id,
                        "content": content or [{"type": "text", "text": "(no output)"}],
                        "is_error": bool(r.is_error),
                    }
                )
            return out

        t = time.perf_counter()
        await loop(api, run, system, task, tools, act)
        run.seconds = time.perf_counter() - t
    return run


async def screenshot_arm(api: AsyncAnthropic, setting: str, screen) -> Run:
    run = Run("screenshot")

    async def act(uses) -> list:
        out, failed = [], False
        for u in uses:
            res = {"type": "tool_result", "tool_use_id": u.id, "toolset_name": "computer"}
            if failed:  # the toolset's rule: stop at the first failure in a turn
                text = "Not executed: an earlier computer action in this turn failed."
                out.append(res | {"content": [{"type": "text", "text": text}], "is_error": True})
                continue
            try:
                content = screen.run(u.name, dict(u.input))
                run.screenshots += u.name in ("screenshot", "zoom")
                out.append(res | {"content": content})
            except Exception as e:  # noqa: BLE001 - every failure goes back to the model
                failed = True
                out.append(res | {"content": [{"type": "text", "text": str(e)}], "is_error": True})
        return out

    t = time.perf_counter()
    await loop(api, run, *form_prompt(setting), [{"type": "computer_toolset_20260801"}], act)
    run.seconds = time.perf_counter() - t
    return run


async def one_run(api: AsyncAnthropic, setting: str, arm: str, browser: str) -> Run:
    """One arm on a fresh form, graded afterwards."""
    if setting == "app":
        from evals.agent.screen import Window

        proc = start_fixture()
        try:
            if arm == "axtree":
                run = await axtree_arm(api, setting, proc.pid)
            else:
                run = await screenshot_arm(api, setting, Window(proc.pid))
            time.sleep(0.5)  # let the window settle before reading it
            run.checks = grade_window(MacBackend().read(proc.pid).root)
        finally:
            proc.terminate()
            proc.wait(5)
        return run
    from evals.agent.browser import Browser, FormServer, PageScreen

    form = FormServer()
    b = None
    try:
        b = Browser(browser, form.url)
        if arm == "axtree":
            run = await axtree_arm(api, setting, b.pid, b.name, b.bundle)
        else:
            run = await screenshot_arm(api, setting, PageScreen(b.page))
        time.sleep(1.0)  # the page posts the send in the background
        run.checks, run.sent = grade_page(form.sends), list(form.sends)
    finally:
        if b:
            b.close()
        form.close()
    return run


def med(runs: list[Run], get) -> float:
    return statistics.median(get(r) for r in runs) if runs else 0.0


def report(runs: list[Run], setting: str, browser: str) -> str:
    where = {"app": "the native test window", "browser": f"a local form page in {browser}"}
    lines = [
        f"# Agent table ({setting}): a model fills and sends the form",
        "",
        f"Measured {datetime.date.today()} at commit {commit()}, {MODEL} at effort {EFFORT}, "
        f"{len(runs) // 2} runs of each arm, alternating, each on a fresh form in "
        f"{where[setting]}.",
        "",
        f"The task, word for word, to both arms: 'In {PLACE[setting]}, {FORM}'",
        "Same model, system prompt, effort and prompt caching. The axtree arm gets this server's "
        "tools over stdio, and its Send asks (the eval answers yes). The screenshot arm gets "
        "Anthropic's computer use toolset, with the form's window or page as its whole display. "
        "A run passes when the form afterwards holds every field right and exactly one send. "
        "Tokens and cost come from the API's usage; medians are over all runs of an arm.",
        "",
        "| Arm | Passed | Turns | Tool calls | Images sent | Input tokens | Output tokens | "
        "Cost | Time |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for arm in ("axtree", "screenshot"):
        rs = [r for r in runs if r.arm == arm]
        lines.append(
            f"| {arm} | {sum(r.ok for r in rs)}/{len(rs)} | {med(rs, lambda r: r.turns):.0f} "
            f"| {med(rs, lambda r: r.calls):.0f} | {med(rs, lambda r: r.screenshots):.0f} "
            f"| {med(rs, lambda r: r.input_total):,.0f} "
            f"| {med(rs, lambda r: r.tokens['output']):,.0f} "
            f"| ${med(rs, lambda r: r.cost):.3f} | {med(rs, lambda r: r.seconds):.0f} s |"
        )
    lines += ["", "Every run:", ""]
    for r in runs:
        failed = [k for k, v in r.checks.items() if not v]
        lines.append(
            f"- {r.arm}: {'pass' if r.ok else 'FAIL ' + ', '.join(failed)}; {r.turns} turns, "
            f"{r.calls} calls, {r.input_total:,} in / {r.tokens['output']:,} out, "
            f"${r.cost:.3f}, {r.seconds:.0f} s, stop {r.stop}, asks {r.asks}"
            + ("" if r.ok else f"; sent {r.sent!r}")
        )
    return "\n".join(lines) + "\n"


async def main_async(n: int, setting: str, browser: str) -> None:
    api = AsyncAnthropic()
    runs: list[Run] = []
    for i in range(n * 2):
        run = await one_run(api, setting, ("axtree", "screenshot")[i % 2], browser)
        runs.append(run)
        print(f"{run.arm}: {'pass' if run.ok else 'FAIL'} {run.turns} turns ${run.cost:.3f}")
    text = report(runs, setting, browser)
    (HERE / f"RESULTS-{setting}.md").write_text(text, encoding="utf-8")
    trace = [{"run": i + 1, "arm": r.arm, "ok": r.ok, "sent": r.sent, "calls": r.trace}
             for i, r in enumerate(runs)]  # fmt: skip
    (HERE / f"TRACE-{setting}.json").write_text(json.dumps(trace, indent=1), encoding="utf-8")
    print(text)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--setting", choices=("app", "browser"), default="browser")
    ap.add_argument("--browser", choices=("chrome", "brave"), default="chrome")
    ap.add_argument("--runs", type=int, default=3, help="runs of each arm")
    a = ap.parse_args()
    if sys.platform != "darwin" or not permission.granted():
        sys.exit("Needs macOS and the Accessibility permission for this terminal.")
    if a.setting == "app":
        import Quartz

        if not Quartz.CGPreflightScreenCaptureAccess():
            sys.exit("The app setting needs Screen Recording for this terminal.")
    asyncio.run(main_async(a.runs, a.setting, a.browser))


if __name__ == "__main__":
    main()
