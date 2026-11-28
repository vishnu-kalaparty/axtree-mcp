# pyright: reportAttributeAccessIssue=false
"""Menu, selection, capture and opening, against the fixture and without touching other apps."""

import pytest
from mac_helpers import Fixture, find

from axtree_mcp.backends.base import NotAvailable, Status
from axtree_mcp.backends.macos import ax, capture
from axtree_mcp.backends.macos.apps import open_target


def test_the_menu_bar_has_titles_and_with_deep_the_items(fixture: Fixture):
    titles = fixture.backend.menu(fixture.pid, False)
    names = [c.name for c in titles.children]
    assert "File" in names and not any(c.children for c in titles.children)
    deep = fixture.backend.menu(fixture.pid, True)
    assert find(deep, "Do thing") is not None and find(deep, "Pay now") is not None


def test_a_menu_item_can_be_pressed_by_its_name(fixture: Fixture):
    item = find(fixture.backend.menu(fixture.pid, True), "Do thing")
    assert item is not None
    assert fixture.backend.perform(item.key, "press").status is Status.SENT
    assert fixture.element("menu").value == "Menu: Do thing"


def test_the_selection_is_the_selected_text_of_the_focused_field(fixture: Fixture):
    import CoreFoundation as CF
    from ApplicationServices import AXValueCreate, kAXValueCFRangeType

    name = fixture.element("Name")
    fixture.backend.perform(name.key, "type", "chosen words")
    el = name.key.el  # type: ignore[union-attr]
    ax.set_attr(el, "AXFocused", True)
    made = AXValueCreate(kAXValueCFRangeType, CF.CFRange(0, 6))
    if ax.set_attr(el, "AXSelectedTextRange", made) != ax.OK:
        pytest.skip("the selection range could not be set on this system")
    assert fixture.backend.selection(fixture.pid) == "chosen"


def test_the_selection_of_a_password_field_is_never_read(fixture: Fixture):
    secret = next(e for e in _walk(fixture) if "secure" in e.states)
    ax.set_attr(secret.key.el, "AXFocused", True)  # type: ignore[union-attr]
    assert fixture.backend.selection(fixture.pid) == ""


def _walk(fx: Fixture):
    from mac_helpers import walk

    return walk(fx.backend.read(fx.pid).root)


def test_capture_says_which_app_holds_the_missing_permission_or_makes_a_small_png(
    fixture: Fixture,
):
    if not capture.granted():  # the permission is asked for by name, never by a prompt
        with pytest.raises(NotAvailable, match="Screen Recording permission, which belongs to"):
            fixture.backend.capture(fixture.pid)
        return
    data = fixture.backend.capture(fixture.pid)
    assert data.startswith(b"\x89PNG")
    import struct

    assert max(struct.unpack(">II", data[16:24])) <= 1568


def test_an_app_that_does_not_exist_is_not_opened():
    assert open_target("No Such App Zzzz") == "no app called No Such App Zzzz was found"


def test_find_app_looks_in_the_application_folders_and_never_builds_a_path():
    from axtree_mcp.backends.macos import apps

    assert apps.find_app("../Calculator") is None and apps.find_app("/bin/sh") is None
    assert apps.find_app("No Such App Zzzz") is None
    found = apps._installed("Calculator")
    assert found is not None and found[1] == "com.apple.calculator"
