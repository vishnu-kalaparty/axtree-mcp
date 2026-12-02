"""The tool-improvement loop: every task in a split, k trials each, for each variant of the text the
model sees, through this server over stdio. Writes LOOP.md (the comparison) and one JSON line per
trial with its transcript to logs/ (not committed).

    uv run --env-file FILE --with anthropic python -m evals.agent.loop \\
        [--variants baseline,batch,workflow] [--split tune|held|all] [--trials 3]

FILE holds ANTHROPIC_API_KEY. Pages open in a throwaway Chrome, the native task in the test window
and one task in Calculator; leave the Mac alone while it runs. A variant is kept only if it wins on
the tune split and does not lose on held (Anthropic, "Writing effective tools for agents")."""

import argparse
import asyncio
import datetime
import json
import statistics
import subprocess
from pathlib import Path

from anthropic import AsyncAnthropic

from axtree_mcp.backends.macos import ax
from axtree_mcp.core.settle import until
from evals.agent.browser import Browser, FormServer
from evals.agent.patterns import misuse
from evals.agent.run import EFFORT, MODEL, Run, axtree_arm
from evals.agent.tasks import TASKS, End, Task
from evals.agent.variants import VARIANTS
from evals.fixture import settled_root, start_fixture
from evals.tokens.measure import commit

HERE = Path(__file__).parent
SYSTEM = (
    "You operate apps on the user's Mac with the tools you have. Work only in the app or window "
    "the task names. When you are done, reply in one short sentence."
)
CALCULATOR = "com.apple.calculator"


def calculator() -> tuple[int, bool]:
    """Calculator's pid, and whether this run started it (and so quits it after)."""
    from AppKit import NSRunningApplication

    def running():
        return NSRunningApplication.runningApplicationsWithBundleIdentifier_(CALCULATOR)

    if found := running():
        return found[0].processIdentifier(), False
    subprocess.run(["open", "-g", "-a", "Calculator"], check=True)
    if not until(lambda: bool(running()), 5):
        raise RuntimeError("Calculator did not start")
    pid = running()[0].processIdentifier()
    if not until(lambda: bool(ax.items(ax.attr(ax.app_element(pid), "AXWindows"))), 5):
        raise RuntimeError("Calculator started but showed no window")
    return pid, True


async def trial(api: AsyncAnthropic, task: Task, variant: str, browser: str) -> Run:
    prompt, change = (SYSTEM, task.prompt), VARIANTS[variant]
    if task.surface == "page":
        form, b = FormServer(task.page), None
        try:
            b = Browser(browser, form.url, ready=task.ready)
            run = await axtree_arm(
                api, "browser", b.pid, b.name, b.bundle, prompt=prompt, variant=change
            )
            b.page.idle()  # every post the page started has reached the form server
            end = End(sends=list(form.sends), answer=run.answer)
        finally:
            if b:
                b.close()
            form.close()
    elif task.surface == "window":
        proc = start_fixture()
        try:
            run = await axtree_arm(api, "app", proc.pid, prompt=prompt, variant=change)
            end = End(root=settled_root(proc.pid), answer=run.answer)
        finally:
            proc.terminate()
            proc.wait(5)
    else:
        pid, mine = calculator()
        try:
            run = await axtree_arm(
                api, "app", pid, "Calculator", CALCULATOR, prompt=prompt, variant=change
            )
            end = End(answer=run.answer)
        finally:
            if mine:
                from AppKit import NSRunningApplication

                app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
                if app:
                    app.terminate()
    run.checks, run.sent = task.grade(end), end.sends
    return run


def report(results: list[tuple[Task, str, int, Run]], trials: int) -> str:
    variants = list(dict.fromkeys(v for _t, v, _i, _r in results))
    tasks = list(dict.fromkeys(t.id for t, _v, _i, _r in results))
    by = {(t.id, v): [r for t2, v2, _i, r in results if t2.id == t.id and v2 == v]
          for t, v, _i, _r in results}  # fmt: skip
    kind = {t.id: t for t, *_ in results}

    def score(v: str, split: str) -> str:
        ids = [i for i in tasks if kind[i].split == split]
        if not ids:
            return "n/a"
        ok = sum(
            (all if kind[i].kind == "regression" else any)(r.ok for r in by[i, v]) for i in ids
        )
        return f"{ok}/{len(ids)}"

    lines = [
        "# Tool loop: which text helps the model use the tools",
        "",
        f"Measured {datetime.date.today()} at commit {commit()}, {MODEL} at effort {EFFORT}, "
        f"{trials} trials per task. A task passes on pass^{trials} (every trial) when it is a "
        f"regression task and on pass@{trials} (any trial) when it is a capability task.",
        "",
        "| Variant | Tune | Held | Turns | Calls | Input tokens | Cost | Time |",
        "|---|---|---|---|---|---|---|---|",
    ]

    def med(rs: list[Run], f) -> float:
        return statistics.median(f(r) for r in rs)

    for v in variants:
        rs = [r for _t, v2, _i, r in results if v2 == v]
        lines.append(
            f"| {v} | {score(v, 'tune')} | {score(v, 'held')} | {med(rs, lambda r: r.turns):.0f} "
            f"| {med(rs, lambda r: r.calls):.0f} | {med(rs, lambda r: r.input_total):,.0f} "
            f"| ${med(rs, lambda r: r.cost):.3f} | {med(rs, lambda r: r.seconds):.0f} s |"
        )
    lines += ["", "Trials passed, per task:", "", "| Task | Split | " + " | ".join(variants) + " |",
              "|---|---|" + "---|" * len(variants)]  # fmt: skip
    for i in tasks:
        cells = [f"{sum(r.ok for r in by[i, v])}/{len(by[i, v])}" for v in variants]
        lines.append(f"| {i} | {kind[i].split} | " + " | ".join(cells) + " |")
    head = "| Pattern | " + " | ".join(variants) + " |"
    lines += ["", "Patterns in the transcripts (totals over all trials):", "", head,
              "|---|" + "---|" * len(variants)]  # fmt: skip
    totals = {v: {} for v in variants}
    for _t, v, _i, r in results:
        for k, n in misuse(r.trace).items():
            totals[v][k] = totals[v].get(k, 0) + n
    for k in next(iter(totals.values()), {}):
        lines.append(f"| {k} | " + " | ".join(str(totals[v][k]) for v in variants) + " |")
    return "\n".join(lines) + "\n"


async def main_async(variants: list[str], split: str, trials: int, browser: str) -> None:
    api = AsyncAnthropic()
    tasks = [t for t in TASKS if split in ("all", t.split)]
    logs = HERE / "logs"
    logs.mkdir(exist_ok=True)
    log = logs / f"loop-{datetime.datetime.now():%Y%m%d-%H%M%S}-{commit()}.jsonl"
    results = []
    with log.open("w", encoding="utf-8") as out:
        for i in range(trials):  # trial by trial, so a stopped run still covers every task
            for task in tasks:
                for v in variants:
                    run = await trial(api, task, v, browser)
                    results.append((task, v, i, run))
                    out.write(json.dumps({
                        "task": task.id, "split": task.split, "variant": v, "trial": i + 1,
                        "ok": run.ok, "checks": run.checks, "answer": run.answer, "sent": run.sent,
                        "turns": run.turns, "calls": run.calls, "tokens": run.tokens,
                        "cost": run.cost, "seconds": run.seconds, "asks": run.asks,
                        "trace": run.trace}) + "\n")  # fmt: skip
                    out.flush()
                    print(f"{task.id} {v} #{i + 1}: {'pass' if run.ok else 'FAIL'} "
                          f"{run.turns} turns ${run.cost:.3f}")  # fmt: skip
    text = report(results, trials)
    (HERE / "LOOP.md").write_text(text, encoding="utf-8")
    print(text, f"\nTranscripts: {log}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", default="baseline,batch,workflow")
    ap.add_argument("--split", choices=("tune", "held", "all"), default="all")
    ap.add_argument("--trials", type=int, default=3)
    ap.add_argument("--browser", choices=("chrome", "brave"), default="chrome")
    a = ap.parse_args()
    variants = a.variants.split(",")
    if unknown := [v for v in variants if v not in VARIANTS]:
        raise SystemExit(f"unknown variants: {unknown}; known: {list(VARIANTS)}")
    asyncio.run(main_async(variants, a.split, a.trials, a.browser))


if __name__ == "__main__":
    main()
