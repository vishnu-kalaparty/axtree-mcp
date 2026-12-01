"""The form task's graders at the lowest layer: pure functions of what the form holds or sent."""

import pytest

from axtree_mcp.core.model import Element
from axtree_mcp.core.roles import Role
from evals.agent.graders import NAME, NOTES, QUALITY, grade_page, grade_window
from support import every

RIGHT = {"name": NAME, "notes": NOTES, "wrap": True, "quality": QUALITY}


def window(name=NAME, notes=NOTES, wrap="on", quality=str(QUALITY), sent="Sent: 1") -> Element:
    return Element(
        Role.WINDOW,
        children=[
            Element(Role.FIELD, "Name", name),
            Element(Role.FIELD, "Notes", notes),
            Element(Role.CHECKBOX, "Wrap", states=frozenset({wrap})),
            Element(Role.SLIDER, "Quality", quality),
            Element(Role.TEXT, "counter", sent),
        ],
    )


def test_a_page_that_sent_nothing_fails_every_check():
    assert not any(grade_page([]).values())


def test_one_right_send_passes_every_check():
    assert all(grade_page([RIGHT]).values())


def test_a_second_send_fails_only_the_send_check():
    got = grade_page([RIGHT, RIGHT])
    assert [k for k, v in got.items() if not v] == ["Sent once"]


def test_a_full_stop_typed_after_the_notes_is_not_the_asked_value():
    assert grade_page([RIGHT | {"notes": NOTES + "."}])["Notes"] is False


def test_the_right_window_passes_every_check():
    assert all(grade_window(window()).values())


def _each_wrong_field_fails_its_own_check_alone(changed, failed):
    got = grade_window(window(**changed))
    assert [k for k, v in got.items() if not v] == [failed]


def test_each_wrong_field_fails_its_own_check_alone():
    every(
        ("changed", "failed"),
        [
            ({"name": ""}, "Name"),
            ({"notes": NOTES + "."}, "Notes"),
            ({"wrap": "off"}, "Wrap on"),
            ({"quality": "20"}, "Quality"),
            ({"sent": "Sent: 2"}, "Sent once"),
        ],
        _each_wrong_field_fails_its_own_check_alone,
    )


def test_a_window_without_the_form_is_an_error_not_a_fail():
    with pytest.raises(ValueError, match="Name"):
        grade_window(Element(Role.WINDOW))
