"""The action sweep as a regression test: every action on every common form control in a throwaway
Chromium, each reply checked against the page's own state. Focus starts in a separate Canary field,
so keys that land in the wrong place show. The cases and verdicts are the ones evals/agent/sweep.py
uses to write SWEEP.md; the browser starts once for the module.

Medium tier, opt in with --browser."""

import asyncio
from collections.abc import Iterator

import pytest
from browser_helpers import ready_or_skip

from evals.agent.browser import Browser, FormServer
from evals.agent.sweep import CASES, PAGE, sweep
from support import every

GAPS = {  # known gaps, as strict expected failures: a fix shows as an unexpected pass
    ("Month Due", "type"): "a Chromium date part takes no typed digits",
}


@pytest.fixture(scope="module")
def rows() -> Iterator[dict[tuple[str, str], tuple]]:
    ready_or_skip()
    form = FormServer(PAGE)
    b = None
    try:
        try:
            b = Browser("chrome", form.url, ready="far")
        except RuntimeError as e:
            pytest.skip(str(e))
        yield {(r[0], r[1]): r for r in asyncio.run(sweep(b))}
    finally:
        if b:
            b.close()
        form.close()


def _the_reply_matches_the_page(rows, label: str, action: str):
    _label, _action, reply, verdict, detail = rows[label, action]
    assert verdict == "ok", f"{verdict}: {reply} {detail}"


def test_the_reply_matches_the_page(rows):
    every(
        ("label", "action"),
        [
            pytest.param(
                label, action, marks=pytest.mark.xfail(strict=True, reason=GAPS[label, action])
            )
            if (label, action) in GAPS
            else (label, action)
            for label, action, _text, _want in CASES
        ],
        _the_reply_matches_the_page,
        rows=rows,
    )
