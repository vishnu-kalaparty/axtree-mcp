"""The ring helper: it starts, draws, exits by itself, and never changes who is in front."""

import time

from mac_helpers import Fixture

from axtree_mcp.backends.macos import apps, highlight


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
    time.sleep(0.2)
    assert before == during == top_owner()


def test_a_helper_that_cannot_start_does_not_fail_the_caller(fixture: Fixture, monkeypatch):
    monkeypatch.setattr(highlight, "sys", type("S", (), {"executable": "/nonexistent/python"}))
    assert fixture.backend.highlight((0.0, 0.0, 10.0, 10.0), 0.2) is False
