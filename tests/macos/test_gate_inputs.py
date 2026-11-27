"""The gate's inputs as the real backend reads them: texts, search state, dialog text, shortcuts."""

from mac_helpers import Fixture, find

from axtree_mcp.core import keys, safety
from axtree_mcp.core.model import Element
from axtree_mcp.core.outline import texts_of


def test_a_single_line_field_in_focus_asks_before_return_submits_it(fixture: Fixture):
    name = fixture.element("Name")
    fixture.backend.perform(name.key, "focus")
    focused = fixture.backend.focused(fixture.pid)
    assert focused is not None
    verdict, label = keys.rate_return(focused)
    assert verdict == safety.Ask(keys.SUBMITS) and label == "Name"


def test_every_text_a_control_exposes_is_read(fixture: Fixture):
    send = fixture.element("Send")
    assert "Send" in texts_of(send)


def test_a_control_in_the_sheet_knows_the_text_of_the_sheet(fixture: Fixture):
    opener, send = fixture.element("Open sheet"), fixture.element("Send")
    fixture.backend.perform(opener.key, "press")
    try:
        ok = find(fixture.backend.read(fixture.pid).root, "OK")
        assert ok is not None
        live = fixture.backend.alive(ok.key)
        assert isinstance(live, Element) and "Delete 3 files?" in live.context
        assert safety.rate_context(live.context) == safety.Ask('the dialog says "delete"')
        outside = fixture.backend.alive(send.key)
        assert outside is not None and outside.context == ""
    finally:
        close = find(fixture.backend.read(fixture.pid).root, "Close sheet")
        if close is not None:
            fixture.backend.perform(close.key, "press")


def test_a_shortcut_is_found_in_the_menu_bar(fixture: Fixture):
    assert fixture.backend.shortcut_title(fixture.pid, "shift+cmd+d") == "Do thing"
    assert fixture.backend.shortcut_title(fixture.pid, "cmd+d") is None
    assert fixture.backend.shortcut_title(fixture.pid, "shift+cmd+z") is None
