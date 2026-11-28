import os

import pytest
from mac_helpers import Fixture, walk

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
    if fixture.backend.frontmost(fixture.pid):  # setting a field's focus can activate the app
        pytest.skip("the fixture came to the front by itself, so it is not behind")
    out = fixture.backend.pointer(fixture.pid, "double_click", (10.0, 10.0))
    assert out.status is Status.NOT_SENT and "in front" in out.detail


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


def test_keys_go_only_to_the_target_after_focus_is_confirmed(fixture: Fixture, monkeypatch):
    """A focus that did not happen must never let keys go to whatever was focused."""
    name, notes = fixture.element("Name"), fixture.element("Notes")
    assert fixture.backend.perform(name.key, "focus").status is Status.SENT
    before = fixture.element("Name").value, fixture.element("Notes").value
    real = ax.set_attr

    def refuse_the_write_and_ignore_the_focus(el, attr, value):
        if attr == "AXSelectedText":
            return ax.ILLEGAL_ARGUMENT
        return ax.OK if attr == "AXFocused" else real(el, attr, value)  # says yes, does nothing

    monkeypatch.setattr(ax, "set_attr", refuse_the_write_and_ignore_the_focus)
    out = fixture.backend.perform(notes.key, "type", "stray")
    assert out.status is Status.NOT_SENT and "focus" in out.detail
    assert (fixture.element("Name").value, fixture.element("Notes").value) == before


def test_a_password_field_is_never_typed_into_by_the_backend_either(fixture: Fixture):
    secret = next(e for e in walk(fixture.backend.read(fixture.pid).root) if e.name == "Password")
    out = fixture.backend.perform(secret.key, "type", "x")
    assert out.status is Status.NOT_SENT and "user" in out.detail
    out = fixture.backend.perform(secret.key, "set_value", "x")
    assert out.status is Status.NOT_SENT
