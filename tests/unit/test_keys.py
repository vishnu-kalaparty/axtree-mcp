import pytest

from screen_mcp.core.keys import KeyRisk, parse, rate, types_text


@pytest.mark.parametrize(
    ("combo", "types"),
    [
        ("a", True), ("A", True), ("shift+a", True), ("1", True), ("cmd+v", True),
        ("space", False), ("tab", False), ("return", False), ("cmd+c", False),
        ("cmd+a", False), ("ctrl+a", False), ("shift+tab", False), ("escape", False),
    ],
)  # fmt: skip
def test_keys_that_type_text(combo: str, types: bool):
    assert types_text(combo) == types


@pytest.mark.parametrize(
    ("combo", "always"),
    [
        ("cmd+return", True), ("shift+enter", True), ("ctrl+j", True), ("ctrl+m", True),
        ("cmd+backspace", True), ("cmd+delete", True), ("a", False), ("cmd+a", False),
        ("ctrl+a", False), ("delete", False), ("tab", False),
    ],
)  # fmt: skip
def test_keys_that_always_ask(combo: str, always: bool):
    assert (rate(combo) is KeyRisk.ALWAYS) == always


@pytest.mark.parametrize("combo", ["return", "enter", "space"])
def test_bare_keys_ask_by_focus(combo: str):
    assert rate(combo) is KeyRisk.BY_FOCUS


def test_other_keys_are_none():
    assert rate("cmd+s") is KeyRisk.NONE and rate("escape") is KeyRisk.NONE


def test_parse_splits_modifiers_from_the_key():
    assert parse("Command + Shift + Return") == (frozenset({"cmd", "shift"}), "return")
    assert parse("opt+x") == (frozenset({"opt"}), "x")
    assert parse("") == (frozenset(), "")
