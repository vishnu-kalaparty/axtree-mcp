from axtree_mcp.core.menu import keep
from axtree_mcp.core.model import Element
from axtree_mcp.core.outline import outline
from axtree_mcp.core.refs import RefTable
from axtree_mcp.core.roles import Role


def item(name: str, *kids: Element, key: str | None = None) -> Element:
    return Element(Role.BUTTON, name, children=list(kids), key=key or name)


BAR = Element(
    Role.OTHER,
    children=[
        item("File", Element(Role.OTHER, "", children=[item("New"), item("Save"), item("Close")])),
        item("Edit", Element(Role.OTHER, "", children=[item("Copy"), item("Save as Template")])),
        item("View", Element(Role.OTHER, "", children=[item("Zoom", item("Zoom In"))])),
    ],
)


def lines(root: Element) -> list[str]:
    return outline(root, RefTable(), None).lines


def test_titles_are_listed_with_no_items_for_a_search_that_matches_nothing():
    assert lines(keep(BAR, "zzz")) == ["[button e1] File", "[button e2] Edit", "[button e3] View"]


def test_a_menu_whose_title_matches_shows_all_its_items():
    got = lines(keep(BAR, "file"))
    assert got == [
        "[button e1] File",
        "[button e2] New",
        "[button e3] Save",
        "[button e4] Close",
        "[button e5] Edit",
        "[button e6] View",
    ]


def test_other_menus_show_only_the_items_that_match_and_submenus_are_flat():
    got = lines(keep(BAR, "save"))
    assert [x.split("] ")[1] for x in got] == ["File", "Save", "Edit", "Save as Template", "View"]
    assert [x.split("] ")[1] for x in lines(keep(BAR, "zoom"))][-3:] == ["View", "Zoom", "Zoom In"]


def test_items_keep_the_key_so_they_can_be_pressed():
    kept = keep(BAR, "copy")
    assert [c.key for c in kept.children] == ["File", "Edit", "Copy", "View"]
