from axtree_mcp.core.keycodes import CODES, DELETE, RETURN
from axtree_mcp.core.keys import (
    KeyRisk,
    is_bare_return,
    looks_like_address,
    opens_other_scheme,
    parse,
    rate,
    rate_return,
    types_text,
)
from axtree_mcp.core.model import Element
from axtree_mcp.core.roles import Role
from axtree_mcp.core.safety import MONEY_REFUSAL, Ask, Refuse, Routine
from support import every


def _keys_that_type_text(combo: str, types: bool):
    assert types_text(combo) == types


def test_keys_that_type_text():
    every(
        ("combo", "types"),
        [
            ("a", True),
            ("A", True),
            ("shift+a", True),
            ("1", True),
            ("cmd+v", True),
            ("space", False),
            ("tab", False),
            ("return", False),
            ("cmd+c", False),
            ("cmd+a", False),
            ("ctrl+a", False),
            ("shift+tab", False),
            ("escape", False),
        ],
        _keys_that_type_text,
    )


def _keys_that_always_ask(combo: str, always: bool):
    assert (rate(combo) is KeyRisk.ALWAYS) == always


def test_keys_that_always_ask():
    every(
        ("combo", "always"),
        [
            ("cmd+return", True),
            ("shift+enter", True),
            ("ctrl+j", True),
            ("ctrl+m", True),
            ("cmd+backspace", True),
            ("cmd+delete", True),
            ("a", False),
            ("cmd+a", False),
            ("ctrl+a", False),
            ("delete", False),
            ("tab", False),
        ],
        _keys_that_always_ask,
    )


def _bare_keys_ask_by_focus(combo: str):
    assert rate(combo) is KeyRisk.BY_FOCUS


def test_bare_keys_ask_by_focus():
    every("combo", ["return", "enter", "space"], _bare_keys_ask_by_focus)


def test_other_keys_are_none():
    assert rate("cmd+s") is KeyRisk.NONE and rate("escape") is KeyRisk.NONE


def test_parse_splits_modifiers_from_the_key():
    assert parse("Command + Shift + Return") == (frozenset({"cmd", "shift"}), "return")
    assert parse("opt+x") == (frozenset({"opt"}), "x")
    assert parse("") == (frozenset(), "")


def _every_name_for_a_key_is_rated_as_the_key_is(name: str, code: int):
    """Walks every key name the input layer accepts."""
    canonical = {36: "return", 76: "return", 51: "delete", 117: "delete", 49: "space"}.get(code)
    if canonical is None:
        return
    for combo in ("{}", "shift+{}", "cmd+{}", "opt+{}", "ctrl+{}"):
        assert rate(combo.format(name)) == rate(combo.format(canonical)), combo
    assert rate(f" {name.upper()} ") == rate(canonical)
    if code in RETURN:
        assert rate(f"opt+{name}") is KeyRisk.ALWAYS and is_bare_return(name)
    if code in DELETE:
        assert rate(f"cmd+{name}") is KeyRisk.ALWAYS and rate(name) is KeyRisk.BY_FOCUS


def test_every_name_for_a_key_is_rated_as_the_key_is():
    every(("name", "code"), sorted(CODES.items()), _every_name_for_a_key_is_rated_as_the_key_is)


def el(role: Role, name: str = "", value: str = "", *states: str, texts=(), kids=()) -> Element:
    return Element(role, name, value, frozenset(states), texts=tuple(texts), children=list(kids))


SUBMITS = "Return submits what was typed"
ADDRESS = "it opens another site than the page in front"


def _a_bare_return_is_rated_by_what_has_focus(focused, verdict, in_field):
    got, field_label = rate_return(focused)
    assert got == verdict and (field_label == in_field or not in_field and not field_label)


def test_a_bare_return_is_rated_by_what_has_focus():
    every(
        ("focused", "verdict", "in_field"),
        [
            (None, Ask("the focused control cannot be read"), ""),
            (el(Role.BUTTON, "Save"), Routine(), ""),
            (el(Role.BUTTON, "Send"), Ask('the label says "send"'), ""),
            (el(Role.LINK, "Delete account"), Ask('the label says "delete"'), ""),
            (el(Role.BUTTON, "Pay now"), Refuse(f'the label says "pay now". {MONEY_REFUSAL}'), ""),
            (el(Role.FIELD, "Name", "Ann"), Ask(SUBMITS), "Name"),
            (el(Role.FIELD, "Name", ""), Ask(SUBMITS), "Name"),
            (el(Role.FIELD, "Search"), Routine(), "Search"),
            (el(Role.FIELD, "Find in page", "x"), Routine(), "Find in page"),
            (el(Role.FIELD, "Filter", "x"), Routine(), "Filter"),
            (el(Role.FIELD, "Look", "x", "search"), Routine(), "Look"),
            (el(Role.FIELD, "Address", "https://example.com/a"), Ask(ADDRESS), "Address"),
            (el(Role.FIELD, "Address", "www.example.com"), Ask(ADDRESS), "Address"),
            (el(Role.FIELD, "Address", "example.com/path"), Ask(ADDRESS), "Address"),
            (
                el(Role.FIELD, "Address", "http://localhost:3000/"),
                Ask("it points at this computer or a private network"),
                "Address",
            ),
            (el(Role.FIELD, "Name", "file.txt"), Ask(SUBMITS), "Name"),
            (el(Role.FIELD, "Notes", "", "multiline"), Routine(), "Notes"),
            (el(Role.FIELD, "Body", "", "multiline"), Routine(), "Body"),
            (el(Role.FIELD, "Message", "", "multiline"), Ask(SUBMITS), "Message"),
            (el(Role.FIELD, "", "", "multiline", texts=("Write a reply",)), Ask(SUBMITS), ""),
            (el(Role.FIELD, "Add a comment", "", "multiline"), Ask(SUBMITS), "Add a comment"),
            (el(Role.FIELD, "Chat", "", "multiline"), Ask(SUBMITS), "Chat"),
            (el(Role.FIELD, "Post", "", "multiline"), Ask(SUBMITS), "Post"),
            (el(Role.FIELD, "Tweet", "", "multiline"), Ask(SUBMITS), "Tweet"),
            (el(Role.FIELD, "Send to", "", "multiline"), Ask(SUBMITS), "Send to"),
            (
                el(Role.BUTTON, "Close", texts=("Delete everything",)),
                Ask('the label says "delete"'),
                "",
            ),
        ],
        _a_bare_return_is_rated_by_what_has_focus,
    )


def _what_looks_like_a_web_address(value: str, yes: bool):
    assert looks_like_address(value) is yes


def test_what_looks_like_a_web_address():
    every(
        ("value", "yes"),
        [
            ("https://example.com", True),
            ("http://a.b/c?d=1", True),
            ("www.example.com", True),
            ("example.com/path", True),
            ("localhost:3000", False),
            ("example.org:8080", True),
            ("file.txt", False),
            ("hello world", False),
            ("a.b", False),
            ("", False),
        ],
        _what_looks_like_a_web_address,
    )


def _the_key_table_after_delete_single_keys_and_paste(combo: str, risk: KeyRisk):
    assert rate(combo) is risk


def test_the_key_table_after_delete_single_keys_and_paste():
    every(
        ("combo", "risk"),
        [
            ("delete", KeyRisk.BY_FOCUS),
            ("backspace", KeyRisk.BY_FOCUS),
            ("forwarddelete", KeyRisk.BY_FOCUS),
            ("opt+delete", KeyRisk.NONE),
            ("shift+delete", KeyRisk.NONE),
            ("cmd+delete", KeyRisk.ALWAYS),
            ("a", KeyRisk.BY_FOCUS),
            ("A", KeyRisk.BY_FOCUS),
            ("shift+a", KeyRisk.BY_FOCUS),
            ("1", KeyRisk.BY_FOCUS),
            ("/", KeyRisk.BY_FOCUS),
            (",", KeyRisk.BY_FOCUS),
            ("cmd+a", KeyRisk.NONE),
            ("ctrl+a", KeyRisk.NONE),
            ("opt+a", KeyRisk.NONE),
            ("tab", KeyRisk.NONE),
            ("escape", KeyRisk.NONE),
            ("left", KeyRisk.NONE),
            ("cmd+v", KeyRisk.ALWAYS),
            ("cmd+c", KeyRisk.NONE),
            ("shift+cmd+v", KeyRisk.NONE),
            ("ctrl+v", KeyRisk.NONE),
            ("space", KeyRisk.BY_FOCUS),
        ],
        _the_key_table_after_delete_single_keys_and_paste,
    )


def _a_field_holding_an_address_ax_open_would_refuse(value: str, other: bool):
    from axtree_mcp.core.model import Element
    from axtree_mcp.core.roles import Role

    assert opens_other_scheme(Element(Role.FIELD, "Address", value)) is other


def test_a_field_holding_an_address_ax_open_would_refuse():
    every(
        ("value", "other"),
        [
            ("file:///etc/passwd", True),
            ("javascript:alert(1)", True),
            ("ftp://host/x", True),
            ("https://example.com", False),
            ("example.com", False),
            ("see://this and that", False),
        ],
        _a_field_holding_an_address_ax_open_would_refuse,
    )
