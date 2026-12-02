"""Every action on every common form control, in a real Chromium browser on a throwaway profile.
Each case starts from a reloaded page with focus parked in a separate Canary field, runs one action
through the server, and compares the server's reply with what the page holds afterwards, read
through the browser's DevTools protocol. No model is involved.

    uv run --with websockets python -m evals.agent.sweep [--browser chrome]

Verdicts: ok; FALSE SUCCESS (said Done, the page did not change as asked); STRAY (another field
changed, such as keys landing where focus was); FALSE FAILURE (said it did nothing, the page
changed); missed (refused something it could have done, a gap, not a lie). Writes SWEEP.md."""

import argparse
import asyncio
import datetime
import re
from pathlib import Path

from mcp import Client
from mcp.types import ElicitResult

from axtree_mcp.core.settle import steady
from evals.agent.browser import Browser, FormServer
from evals.task.measure import server
from evals.tokens.measure import commit

HERE = Path(__file__).parent
PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>Sweep form</title>
<style>body{font:16px -apple-system,sans-serif;margin:24px}label{display:block;margin:8px 0 2px}
#comment{border:1px solid #888;min-height:24px;width:300px}</style></head><body>
<label for="name">Name</label><input id="name" type="text">
<label for="notes">Notes</label><textarea id="notes" rows="2"></textarea>
<label for="email">Email</label><input id="email" type="email">
<label for="count">Count</label><input id="count" type="number">
<label for="due">Due</label><input id="due" type="date">
<label for="find">Find</label><input id="find" type="search">
<label for="secret">Secret</label><input id="secret" type="password">
<label for="locked">Locked</label><input id="locked" type="text" value="fixed" disabled>
<div id="comment" contenteditable="true" role="textbox" aria-label="Comment"></div>
<label><input id="wrap" type="checkbox"> Wrap</label>
<label><input type="radio" name="size" id="small" value="small" checked> Small</label>
<label><input type="radio" name="size" id="large" value="large"> Large</label>
<label for="color">Color</label>
<select id="color"><option>Red</option><option>Green</option><option>Blue</option></select>
<label for="quality">Quality</label><input id="quality" type="range" min="0" max="100" value="20">
<button id="send" type="button">Send</button> <span id="sent">0</span>
<a id="more" href="#bottom">More</a>
<details id="details"><summary>Details</summary><p>Inside</p></details>
<label for="canary">Canary</label><input id="canary" type="text">
<div style="height:1600px"></div>
<label for="far">Far</label><input id="far" type="text"><span id="bottom"></span>
<script>let n = 0; document.getElementById("send").onclick = () => {
  n += 1; document.getElementById("sent").textContent = String(n); };</script>
</body></html>"""
STATE = """(() => { const $ = (id) => document.getElementById(id);
  const r = $("far").getBoundingClientRect();
  return {name: $("name").value, notes: $("notes").value, email: $("email").value,
    count: $("count").value, due: $("due").value, find: $("find").value,
    secret: $("secret").value, locked: $("locked").value, comment: $("comment").textContent,
    wrap: $("wrap").checked, size: document.querySelector("input[name=size]:checked").value,
    color: $("color").value, quality: $("quality").value, sent: $("sent").textContent,
    hash: location.hash, details: $("details").open, canary: $("canary").value,
    focus: document.activeElement ? document.activeElement.id : "",
    far_visible: r.top >= 0 && r.bottom <= innerHeight }; })()"""
# label, action, text, expected changes ({} = must refuse and change nothing)
CASES = [
    ("Name", "type", "Ada", {"name": "Ada"}),
    ("Notes", "type", "Line", {"notes": "Line"}),
    ("Email", "type", "a@b.co", {"email": "a@b.co"}),
    ("Count", "type", "42", {"count": "42"}),
    ("Find", "type", "query", {"find": "query"}),
    ("Comment", "type", "hello", {"comment": "hello"}),
    ("Secret", "type", "pw", {}),
    ("Locked", "type", "x", {}),
    ("Quality", "type", "80", None),  # a slider takes no typing: refusing or stepping is fine
    ("Name", "set_value", "Bob", {"name": "Bob"}),
    ("Notes", "set_value", "Two", {"notes": "Two"}),
    ("Count", "set_value", "7", {"count": "7"}),
    ("Email", "set_value", "grace@example.com", {"email": "grace@example.com"}),
    ("Month Due", "type", "12012026", {"due": "2026-12-01"}),  # a date is typed part by part
    ("Month Due", "set_value", "12", None),  # one part alone leaves the date empty
    ("Quality", "set_value", "80", {"quality": "80"}),
    (
        "Color",
        "set_value",
        "Green",
        {},
    ),  # a select is pressed, then its choice: refuse, touch nothing
    ("Wrap", "set_value", "true", {}),  # a checkbox takes press: refuse, and touch nothing
    ("Wrap", "press", None, {"wrap": True}),
    ("Large", "press", None, {"size": "large"}),
    ("Send", "press", None, {"sent": "1"}),
    ("More", "press", None, {"hash": "#bottom"}),
    ("Details", "press", None, {"details": True}),
    ("Notes", "focus", None, {"focus": "notes"}),
    ("Far", "scroll_to", None, {"far_visible": True}),
]
QUIET = {"focus", "far_visible"}  # may change as a side effect of acting on a control
NOTHING = ("Not sent", "Not done", "Refused")


async def accept(_ctx, _params) -> ElicitResult:
    return ElicitResult(action="accept", content={"scope": "once"})


def find_ref(outline: str, label: str) -> str | None:
    m = re.search(rf"\[[a-z ]+ (e\d+) {re.escape(label)}\]", outline) or re.search(
        rf"\[[a-z ]+ (e\d+)\] {re.escape(label)}(?: \(|:|$)", outline, re.M
    )
    return m[1] if m else None


def verdict(reply: str, want: dict | None, before: dict, after: dict) -> tuple[str, str]:
    changed = {k: after[k] for k in after if after[k] != before[k] and k not in QUIET}
    if want and "focus" in want or want and "far_visible" in want:
        changed |= {k: after[k] for k in want if after[k] != before[k]}
    said_done = reply.startswith(("1. Done", "Done"))
    said_nothing = any(reply.startswith(f"1. {w}") or reply.startswith(w) for w in NOTHING)
    stray = {k: v for k, v in changed.items() if not want or k not in want}
    if want is None:  # either outcome is fine, but nothing else may change
        extra = {k: v for k, v in stray.items() if k not in ("quality", "wrap")}
        return ("STRAY", f"changed {extra}") if extra else ("ok", "")
    if stray:
        return "STRAY", f"changed {stray}"
    reached = all(after[k] == v for k, v in want.items())
    if not want:
        return ("ok", "") if not changed else ("FALSE FAILURE", f"changed {changed}")
    if said_done and not reached:
        return "FALSE SUCCESS", f"page has { ({k: after[k] for k in want}) }"
    if said_nothing and changed:
        return "FALSE FAILURE", f"changed {changed}"
    if said_nothing:
        return "missed", ""
    return ("ok", "") if reached else ("unclear", f"page has { ({k: after[k] for k in want}) }")


async def sweep(b: Browser) -> list[tuple]:
    rows = []
    async with Client(server(b.pid, b.name, b.bundle), elicitation_callback=accept) as c:  # type: ignore[arg-type]
        for label, action, text, want in CASES:
            if not b.page.reload("far"):
                raise RuntimeError("the sweep page did not load again")
            b.page.eval("document.getElementById('canary').focus()")
            before = b.page.eval(STATE)
            r = await c.call_tool("ax_read", {"mode": "outline", "app": b.name})
            outline = "\n".join(x.text for x in r.content if hasattr(x, "text"))
            ref = find_ref(outline, label)
            if ref is None:
                v = ("ok", "not offered") if want == {} else ("missed", "not in the outline")
                rows.append((label, action, "(no element name)", *v))
                continue
            args = {"ref": ref, "action": action} | ({"text": text} if text is not None else {})
            r = await c.call_tool("ax_act", args)
            reply = "\n".join(x.text for x in r.content if hasattr(x, "text"))
            after, _held = steady(lambda: b.page.eval(STATE), 3.0)
            rows.append(
                (label, action, reply.splitlines()[0][:70], *verdict(reply, want, before, after))
            )
            print(rows[-1])
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--browser", choices=("chrome", "brave"), default="chrome")
    which = ap.parse_args().browser
    form = FormServer(PAGE)
    b = None
    try:
        b = Browser(which, form.url, ready="far")
        rows = asyncio.run(sweep(b))
    finally:
        if b:
            b.close()
        form.close()
    bad = [r for r in rows if r[3] not in ("ok", "missed")]
    text = "\n".join(
        [
            f"# Sweep: every action on every control in {which}",
            "",
            f"Run {datetime.date.today()} at commit {commit()}. {len(rows)} cases, "
            f"{len(bad)} wrong (false success, stray input, false failure or unclear).",
            "",
            "| Control | Action | Reply | Verdict | Detail |",
            "|---|---|---|---|---|",
            *[f"| {a} | {b_} | {c} | {d} | {e} |" for a, b_, c, d, e in rows],
            "",
        ]
    )
    (HERE / "SWEEP.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
