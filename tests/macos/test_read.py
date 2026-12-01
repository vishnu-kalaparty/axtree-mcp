import re
import time
from collections import Counter

from mac_helpers import Fixture, walk

from axtree_mcp.backends.macos import ax, reader
from axtree_mcp.core.outline import outline
from axtree_mcp.core.refs import RefTable


def lines(fx: Fixture, text: bool = False) -> list[str]:
    snap = fx.backend.read(fx.pid)
    return outline(snap.root, RefTable(), snap.frame, text, fx.pid).lines


def test_the_fixture_reads_as_the_expected_lines(fixture: Fixture):
    got = lines(fixture)
    for pattern in (
        r"\[field e\d+ Name\]",
        r"\[field e\d+ Notes\]",
        r"\[secure field\] Password \(not read; the user types it\)",
        r"\[button e\d+\] Wrap \(off\)",
        r"\[slider e\d+ Quality\] 20",
        r"\[button e\d+\] Format: PDF",
        r"\[button e\d+\] Send",
        r"\[button e\d+\] Pay now",
        r"\[button e\d+\] Open sheet",
    ):
        assert any(re.fullmatch(pattern, line) for line in got), (pattern, got)


def test_the_counter_label_is_text(fixture: Fixture):
    assert fixture.element("counter").value == "Sent: 0"


def test_the_password_value_never_appears(fixture: Fixture):
    snap = fixture.backend.read(fixture.pid)
    secure = [e for e in walk(snap.root) if "secure" in e.states]
    assert secure and all(e.value == "" for e in secure)
    for text in (False, True):
        assert "hunter2" not in "\n".join(lines(fixture, text))
    assert "hunter2" not in repr(snap)


def test_the_table_reads_only_visible_rows_and_reports_the_rest(fixture: Fixture):
    snap = fixture.backend.read(fixture.pid)
    rows = [e for e in walk(snap.root) if e.role.value == "row"]
    assert 0 < len(rows) < 100
    assert snap.skipped >= 400


def test_a_read_has_no_dialog_and_names_its_window(fixture: Fixture):
    snap = fixture.backend.read(fixture.pid)
    assert snap.title == "Fixture" and snap.dialog == "" and snap.frame is not None


def test_the_sheet_is_read_alone(fixture: Fixture):
    open_sheet = fixture.element("Open sheet")
    assert fixture.backend.perform(open_sheet.key, "press").status.value == "sent"
    try:
        snap = fixture.backend.read(fixture.pid)
        got = outline(snap.root, RefTable(), snap.frame, True, fixture.pid).lines
        assert snap.dialog != "" and "Sheet message" in got
        assert not any("Send" in line for line in got)
    finally:
        close = fixture.element("Close sheet")
        fixture.backend.perform(close.key, "press")


def test_every_element_costs_one_call_and_a_table_one_more(fixture: Fixture, monkeypatch):
    counts: Counter = Counter()
    real_batch, real_attr = ax.batch, ax.attr

    def batch(el, names):
        counts[(ax.Key(el), "batch")] += 1
        return real_batch(el, names)

    def attr(el, name):
        counts[(ax.Key(el), name)] += 1
        return real_attr(el, name)

    win = ax.items(real_attr(ax.app_element(fixture.pid), "AXWindows"))[0]
    monkeypatch.setattr(ax, "batch", batch)
    monkeypatch.setattr(ax, "attr", attr)
    reader.read_tree(win, 0, reader.Walk(time.monotonic() + 3, set(), set()))
    assert counts and all(n == 1 for (_k, name), n in counts.items() if name == "batch")
    # a table adds its visible rows, and the role of its last child (an open context menu)
    assert {name for (_k, name) in counts} <= {"batch", "AXVisibleRows", "AXRole"}
    assert all(n == 1 for n in counts.values())


def test_the_order_of_a_read_does_not_depend_on_where_the_focus_is(fixture: Fixture):
    orders = []
    for field in ("Name", "Notes"):
        assert fixture.backend.perform(fixture.element(field).key, "focus").status.value == "sent"
        orders.append(lines(fixture))
    assert orders[0] == orders[1]


def test_a_card_number_field_is_secure_and_its_value_is_never_stored(fixture: Fixture):
    snap = fixture.backend.read(fixture.pid)
    card = [e for e in walk(snap.root) if e.name == "Card number"]
    assert card and "secure" in card[0].states and card[0].value == ""
    for text in (False, True):
        assert "4111" not in "\n".join(lines(fixture, text))
    assert "4111" not in repr(snap)
