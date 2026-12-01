"""The eval's form page and its grader together: the page posts what was filled in, once per Send,
and the grader reads that. Filled through DevTools only, the toolset actions a model would send.
Medium tier, opt in with --browser."""

import time
from collections.abc import Iterator

import pytest
from browser_helpers import ready_or_skip

from evals.agent.browser import Browser, FormServer, PageScreen
from evals.agent.graders import NAME, NOTES, QUALITY, grade_page


@pytest.fixture
def page() -> Iterator[tuple[Browser, FormServer]]:
    ready_or_skip()
    form = FormServer()
    b = None
    try:
        try:
            b = Browser("chrome", form.url)
        except RuntimeError as e:
            pytest.skip(str(e))
        yield b, form
    finally:
        if b:
            b.close()
        form.close()


def centre(b: Browser, element_id: str) -> list[float]:
    """An element's centre in screenshot pixels, where the toolset's coordinates live."""
    js = (
        f"(() => {{ const r = document.getElementById('{element_id}').getBoundingClientRect();"
        " return [r.x + r.width / 2, r.y + r.height / 2, devicePixelRatio]; })()"
    )
    x, y, dpr = b.page.eval(js)
    return [x * dpr, y * dpr]


def test_an_untouched_page_sends_nothing(page):
    _b, form = page
    time.sleep(0.5)
    assert form.sends == [] and not any(grade_page(form.sends).values())


def test_the_filled_form_posts_exactly_what_was_asked_once(page):
    b, form = page
    s = PageScreen(b.page)
    s.run("left_click", {"coordinate": centre(b, "name")})
    s.run("type", {"text": NAME})
    s.run("left_click", {"coordinate": centre(b, "notes")})
    s.run("type", {"text": NOTES})
    s.run("left_click", {"coordinate": centre(b, "wrap")})
    s.run("left_click", {"coordinate": centre(b, "quality")})  # the middle: 50
    now = int(b.page.eval("document.getElementById('quality').value"))
    s.run("key", {"text": "Right" if now < QUALITY else "Left", "repeat": abs(QUALITY - now)})
    s.run("left_click", {"coordinate": centre(b, "send")})
    time.sleep(1)  # the page posts in the background
    assert all(grade_page(form.sends).values()), form.sends
