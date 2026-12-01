import itertools

from axtree_mcp.core.model import Element
from axtree_mcp.core.outline import _says_it_all, outline
from axtree_mcp.core.refs import RefTable
from axtree_mcp.core.roles import Role
from support import FIXTURES, every, load_tree

_keys = itertools.count(1)


def el(role: Role, name: str = "", *children: Element, **kw) -> Element:
    kw.setdefault("key", next(_keys))
    return Element(role, name, children=list(children), **kw)


def lines(*top: Element, text: bool = False, window=None) -> list[str]:
    return outline(el(Role.WINDOW, "", *top), RefTable(), window, text).lines


def expected(name: str) -> list[str]:
    return (FIXTURES / "trees" / name).read_text(encoding="utf-8").splitlines()


def _saved_trees_become_the_expected_lines(tree: str, text: bool, file: str):
    root = load_tree(tree)
    assert outline(root, RefTable(), root.frame, text).lines == expected(file)


def test_saved_trees_become_the_expected_lines():
    every(
        ("tree", "text", "file"),
        [
            ("form", False, "form.outline.txt"),
            ("form", True, "form.text.txt"),
            ("page", False, "page.outline.txt"),
        ],
        _saved_trees_become_the_expected_lines,
    )


def test_what_was_left_out_is_counted():
    form = load_tree("form")
    assert outline(form, RefTable(), form.frame).omitted == 1
    page = load_tree("page")
    assert outline(page, RefTable(), page.frame).omitted == 1  # web content is kept whole


def test_no_window_frame_prunes_nothing():
    off = el(Role.BUTTON, "Far", frame=(0, 9000, 10, 10))
    assert lines(off) == ["[button e1] Far"]
    assert lines(off, window=(0, 0, 100, 100)) == []


def test_a_native_subtree_off_screen_counts_every_element():
    box = el(Role.GROUP, "", el(Role.BUTTON, "a"), el(Role.BUTTON, "b"), frame=(0, 900, 5, 5))
    result = outline(el(Role.WINDOW, "", box), RefTable(), (0, 0, 100, 100))
    assert result.lines == [] and result.omitted == 3


def test_an_element_that_touches_the_window_edge_only_is_off_screen():
    edge = el(Role.BUTTON, "Edge", frame=(100, 0, 10, 10))
    assert lines(edge, window=(0, 0, 100, 100)) == []


def test_button_kinds_and_states():
    on = el(Role.CHECKBOX, "Wrap", states=frozenset({"on", "focused"}))
    tab = el(Role.TAB, "General", states=frozenset({"selected", "expanded", "disabled"}))
    mixed = el(Role.CHECKBOX, "All", states=frozenset({"mixed"}))
    radio = el(Role.RADIO, "Small", states=frozenset({"off"}))
    tri = el(Role.DISCLOSURE, "Details", states=frozenset({"expanded"}))
    assert lines(on, tab, mixed, radio, tri) == [
        "[button e1] Wrap (on)",
        "[button e2] General (selected, expanded, disabled)",
        "[button e3] All (mixed)",
        "[button e4] Small (off)",
        "[button e5] Details (expanded)",
    ]


def test_a_popup_shows_its_choice_unless_it_repeats_the_label():
    assert lines(el(Role.POPUP, "Format", value="PDF"), el(Role.POPUP, "PDF", value="PDF")) == [
        "[button e1] Format: PDF",
        "[button e2] PDF",
    ]


def test_a_button_takes_its_text_from_inside():
    assert lines(el(Role.BUTTON, "", el(Role.TEXT, "", value="Go"))) == ["[button e1] Go"]
    assert lines(el(Role.BUTTON, "")) == []


def test_field_value_is_cut_at_80_in_an_outline_and_600_as_text():
    field = el(Role.FIELD, "Body", value="v" * 700)
    assert lines(field) == ["[field e1 Body] " + "v" * 79 + "…"]
    assert lines(field, text=True) == ["[field e1 Body] " + "v" * 599 + "…"]


def test_every_cut_ends_with_an_ellipsis_and_text_mode_keeps_a_thousand():
    para = el(Role.TEXT, "", value="w" * 1500)
    button = el(Role.BUTTON, "b" * 300)
    assert lines(para, text=True) == ["w" * 999 + "…"]
    assert lines(button) == ["[button e1] " + "b" * 199 + "…"]
    assert lines(el(Role.TEXT, "", value="short"), text=True) == ["short"]


def test_a_field_with_no_label_or_value():
    assert lines(el(Role.FIELD)) == ["[field e1]"]
    assert lines(el(Role.FIELD, states=frozenset({"disabled"}))) == ["[field e1] (disabled)"]


def test_slider_item_group_image_option():
    rows = el(Role.LIST, "", el(Role.TEXT, "", value="Pick me", selectable=True))
    assert lines(
        el(Role.SLIDER, "Volume", value="3"),
        el(Role.ROW, "", el(Role.TEXT, "", value="Row text"), states=frozenset({"selected"})),
        el(Role.GROUP, "Card"),
        el(Role.IMAGE, "Logo"),
        rows,
    ) == [
        "[slider e1 Volume] 3",
        "[item e2] Row text (selected)",
        "[group e3] Card",
        "[image e4] Logo",
        "[option e5] Pick me",
    ]


def test_text_mode_drops_groups_images_items_and_adds_plain_lines():
    assert lines(
        el(Role.GROUP, "Card"),
        el(Role.IMAGE, "Logo"),
        el(Role.TEXT, "", value="Hello"),
        el(Role.TEXT, "A label"),
        el(Role.ROW, "", el(Role.CELL, "", value="Cell A"), value="Row value"),
        text=True,
    ) == ["Hello", "A label", "Row value", "Cell A"]


def test_static_text_is_not_an_outline_line():
    assert lines(el(Role.TEXT, "", value="Hello")) == []


def test_a_static_text_outside_a_list_is_never_an_option():
    assert lines(el(Role.TEXT, "", value="Maybe", selectable=True)) == []


def test_a_secure_field_is_never_read_and_gets_no_name():
    pw = el(Role.FIELD, "Password", value="hunter2", states=frozenset({"secure"}))
    refs = RefTable()
    result = outline(el(Role.WINDOW, "", pw, el(Role.BUTTON, "Next")), refs)
    assert result.lines == [
        "[secure field] Password (not read; the user types it)",
        "[button e1] Next",
    ]
    assert "hunter2" not in "".join(result.lines)


def test_an_element_without_a_key_has_no_name():
    assert lines(el(Role.BUTTON, "Save", key=None)) == ["[button] Save"]


def test_consecutive_identical_lines_collapse():
    assert lines(el(Role.HEADING, "A"), el(Role.HEADING, "A"), el(Role.HEADING, "B")) == [
        "# A",
        "# B",
    ]


def test_every_line_is_sanitized():
    name = 'a\nb "<c>" d\U0000200be'
    assert lines(el(Role.HEADING, name)) == ["# a b '\U00002039c\U0000203a' de"]


def test_names_are_the_same_in_every_read():
    refs = RefTable()
    root = el(Role.WINDOW, "", el(Role.BUTTON, "A"), el(Role.LINK, "B"), el(Role.GROUP, "G"))
    first = outline(root, refs).lines
    assert outline(root, refs, text=True).lines == ["[button e1] A", "[link e2] B"]
    assert outline(root, refs).lines == first == ["[button e1] A", "[link e2] B", "[group e3] G"]


def test_text_mode_starts_at_the_web_page_so_tabs_and_toolbars_are_not_content():
    page = el(Role.WEB, "", el(Role.HEADING, "Guide"), el(Role.TEXT, "", value="Body"))
    root = el(Role.WINDOW, "", el(Role.TAB, "Tab one"), el(Role.BUTTON, "Back"), page)
    assert outline(root, RefTable(), text=True).lines == ["# Guide", "Body"]
    assert outline(root, RefTable()).lines[:2] == ["[button e1] Tab one", "[button e2] Back"]


def row(*cells: Element, text: str = "") -> Element:
    return el(Role.ROW, text, *cells)


def test_a_row_and_its_own_text_cell_are_one_line():
    table = el(
        Role.OTHER,
        "",
        row(el(Role.FIELD, "", value="Row 0")),
        row(el(Role.TEXT, "", value="Row 1")),
    )
    assert lines(table) == ["[item e1] Row 0", "[item e2] Row 1"]


def test_a_row_whose_cell_is_wrapped_in_an_unnamed_cell_is_still_one_line():
    inner = el(Role.CELL, "", el(Role.FIELD, "", value="Row 0"))
    assert lines(row(inner)) == ["[item e1] Row 0"]


def test_a_row_with_a_button_keeps_it():
    got = lines(row(el(Role.TEXT, "", value="Row 0"), el(Role.BUTTON, "Delete")))
    assert got == ["[item e1] Row 0 Delete", "[button e2] Delete"]


def test_a_row_with_an_unnamed_control_is_not_said_in_full_by_its_text():
    r = row(el(Role.TEXT, "", value="Row 0"), el(Role.CHECKBOX, ""))
    assert not _says_it_all(r, "Row 0")


def test_a_row_with_two_cells_of_different_text_keeps_both():
    got = lines(row(el(Role.FIELD, "", value="Ann"), el(Role.FIELD, "", value="Bob")))
    assert got == ["[item e1] Ann Bob", "[field e2] Ann", "[field e3] Bob"]


def test_a_cell_whose_text_differs_from_the_row_keeps_its_line():
    got = lines(row(el(Role.FIELD, "", value="Other"), text="Row label"))
    assert got == ["[item e1] Row label", "[field e2] Other"]


def test_text_mode_does_not_drop_cells():
    got = lines(row(el(Role.CELL, "", value="Row 0")), text=True)
    assert got == ["Row 0"]


def test_menu_items_are_lines_of_kind_item_with_their_states_and_no_separators():
    got = lines(
        el(
            Role.MENU,
            "",
            el(Role.MENU_ITEM, "PDF", states=frozenset({"on"})),
            el(Role.MENU_ITEM, "PNG"),
            el(Role.MENU_ITEM, ""),
            el(Role.MENU_ITEM, "More", states=frozenset({"submenu"})),
            el(Role.MENU_ITEM, "Remove", states=frozenset({"disabled", "selected"})),
        )
    )
    assert got == [
        "[item e1] PDF (on)",
        "[item e2] PNG",
        "[item e3] More (has submenu)",
        "[item e4] Remove (selected, disabled)",
    ]


def _a_sensitive_field_is_never_read_in_either_mode(label: str):
    field = el(Role.FIELD, label, value="4111111111111111")
    for text in (False, True):
        result = outline(el(Role.WINDOW, "", field), RefTable(), None, text)
        assert result.lines == [f"[secure field] {label} (not read; the user types it)"]
        assert "4111" not in "".join(result.lines)


def test_a_sensitive_field_is_never_read_in_either_mode():
    every(
        "label",
        ["Card number", "CVV", "One-time code", "IBAN"],
        _a_sensitive_field_is_never_read_in_either_mode,
    )


def test_a_field_with_a_sensitive_tooltip_is_secure_too():
    field = el(Role.FIELD, "Code", value="123456", texts=("Your verification code",))
    assert lines(field) == ["[secure field] Code (not read; the user types it)"]
