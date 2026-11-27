import os

import pytest
from mac_helpers import Fixture

from axtree_mcp.backends.base import Status
from axtree_mcp.backends.macos import ax, input

FOCUS = pytest.mark.skipif(
    os.environ.get("AXTREE_FOCUS_TESTS") != "1",
    reason="needs the fixture in front: set AXTREE_FOCUS_TESTS=1",
)


def test_a_press_increments_the_counter_once_and_the_pointer_does_not_move(fixture: Fixture):
    before, where = fixture.counter(), input.position()
    out = fixture.backend.perform(fixture.element("Send").key, "press")
    assert out.status is Status.SENT
    assert fixture.counter() == before + 1
    assert input.position() == where


def test_typing_fills_a_field(fixture: Fixture):
    name = fixture.element("Name")
    assert fixture.backend.perform(name.key, "type", "hello").status in (
        Status.SENT,
        Status.MAYBE_SENT,
    )
    assert "hello" in fixture.element("Name").value


def test_set_value_moves_the_slider(fixture: Fixture):
    slider = fixture.element("Quality")
    assert fixture.backend.perform(slider.key, "set_value", "70").status is Status.SENT
    assert fixture.element("Quality").value == "70"


def test_the_checkbox_toggles(fixture: Fixture):
    box = fixture.element("Wrap")
    assert "on" not in box.states
    assert fixture.backend.perform(box.key, "press").status is Status.SENT
    assert "on" in fixture.element("Wrap").states


def test_a_pointer_event_is_refused_while_the_fixture_is_behind(fixture: Fixture):
    out = fixture.backend.pointer(fixture.pid, "hover", (10.0, 10.0))
    assert out.status is Status.NOT_SENT and "in front" in out.detail


@FOCUS
def test_hover_glides_to_the_element_and_stays(fixture: Fixture):
    fixture.backend.activate(fixture.pid)
    send = fixture.element("Send")
    x, y, w, h = send.frame  # type: ignore[misc]
    target = (x + w / 2, y + h / 2)
    assert fixture.backend.pointer(fixture.pid, "hover", target).status is Status.SENT
    assert input.position() == pytest.approx(target, abs=1.0)


def test_typing_falls_back_to_key_events_when_the_write_is_refused(fixture: Fixture, monkeypatch):
    real = ax.set_attr
    monkeypatch.setattr(
        ax,
        "set_attr",
        lambda el, n, v: ax.ILLEGAL_ARGUMENT if n == "AXSelectedText" else real(el, n, v),
    )
    notes = fixture.element("Notes")
    out = fixture.backend.perform(notes.key, "type", "keys")
    assert out.status is Status.SENT
    assert "keys" in fixture.element("Notes").value
