# pyright: reportAttributeAccessIssue=false
"""The ring helper: it starts, draws, exits by itself, and never changes who is in front."""

import os

import pytest
from mac_helpers import Fixture

from axtree_mcp.backends.macos import apps, highlight
from axtree_mcp.core.settle import until


def fully_up(pid: int) -> bool:
    """A window of this process is on screen at full opacity."""
    import Quartz

    shown = Quartz.CGWindowListCopyWindowInfo(
        Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID
    )
    return any(w["kCGWindowOwnerPID"] == pid and w.get("kCGWindowAlpha", 0) >= 0.99 for w in shown)


def top_owner() -> int | None:
    ahead = apps._windows_front_to_back()  # layer 0: the ring's own window is above that layer
    return ahead[0] if ahead else None


def test_the_helper_starts_draws_and_exits_and_the_front_app_is_unchanged(fixture: Fixture):
    send = fixture.element("Send")
    assert send.frame is not None
    before = top_owner()
    assert fixture.backend.highlight(send.frame, 0.6) is True
    ring = highlight._running[-1]
    assert ring.poll() is None  # it is up
    during = top_owner()
    assert ring.wait(timeout=8) == 0  # and it leaves by itself
    assert before == during and until(lambda: top_owner() == before, 2)


def test_a_helper_that_cannot_start_does_not_fail_the_caller(fixture: Fixture, monkeypatch):
    monkeypatch.setattr(highlight, "sys", type("S", (), {"executable": "/nonexistent/python"}))
    assert fixture.backend.highlight((0.0, 0.0, 10.0, 10.0), 0.2) is False


@pytest.mark.skipif(
    os.environ.get("AXTREE_FOCUS_TESTS") != "1",
    reason="clicks the fixture, which must be in front: set AXTREE_FOCUS_TESTS=1",
)
def test_a_click_still_lands_while_the_blur_is_up_and_the_front_app_is_unchanged(fixture: Fixture):
    send = fixture.element("Send")
    assert send.frame is not None
    fixture.backend.activate(fixture.pid)
    assert until(lambda: fixture.backend.frontmost(fixture.pid), 2)
    before, count = top_owner(), fixture.counter()
    assert fixture.backend.visible(send.key, send.frame) is True  # in front, nothing covers it
    assert fixture.backend.highlight(send.frame, 1.5) is True
    ring = highlight._running[-1]
    assert until(lambda: fully_up(ring.pid), 2)  # the blur is at its peak
    x, y, w, h = send.frame
    fixture.backend.pointer(fixture.pid, "double_click", (x + w / 2, y + h / 2), send.key)
    assert top_owner() == before
    assert ring.wait(timeout=8) == 0
    assert fixture.counter() > count  # the click went through the overlay


def test_the_window_frame_and_the_hit_test_of_a_visible_element(fixture: Fixture):
    from axtree_mcp.backends.macos import ax

    send = fixture.element("Send")
    assert send.frame is not None
    window = ax.window_frame(getattr(send.key, "el", None))
    assert window is not None and window[2] > send.frame[2] and window[3] > send.frame[3]
    assert fixture.backend.visible(send.key, (-9000.0, -9000.0, 10.0, 10.0)) is False  # off screen


def test_the_ring_window_sits_around_the_element_and_lets_clicks_through(fixture: Fixture):
    import AppKit

    from axtree_mcp.backends.macos import ring

    send = fixture.element("Send")
    assert send.frame is not None
    x, y, w, h = send.frame  # from the top left of the main screen, as accessibility gives it
    win = ring.window_for(x, y, w, h)
    (wx, wy), (ww, wh) = win.frame()
    top = AppKit.NSScreen.screens()[0].frame().size.height
    out = ring.OUT
    assert (wx, top - wy - wh, ww, wh) == (x - out, y - out, w + 2 * out, h + 2 * out)
    assert win.ignoresMouseEvents() and not win.canBecomeKeyWindow()
