"""Parses a shortcut and rates what pressing it may do."""

import re
from enum import StrEnum

from axtree_mcp.core import links
from axtree_mcp.core.keycodes import CODES, DELETE, RETURN, SPACE
from axtree_mcp.core.model import Element
from axtree_mcp.core.outline import label_of, texts_of
from axtree_mcp.core.roles import Role
from axtree_mcp.core.safety import Ask, Routine, Verdict, is_composer, is_search, rate_texts


class KeyRisk(StrEnum):
    NONE = "none"
    ALWAYS = "always"  # asked whatever has focus
    BY_FOCUS = "by_focus"  # asked when the focused control sends or submits, or cannot be read


_MODIFIERS = {
    "cmd": "cmd", "command": "cmd", "⌘": "cmd", "shift": "shift", "⇧": "shift",
    "opt": "opt", "option": "opt", "alt": "opt", "⌥": "opt",
    "ctrl": "ctrl", "control": "ctrl", "⌃": "ctrl",
}  # fmt: skip
SUBMITS = "Return submits what was typed"


def parse(combo: str) -> tuple[frozenset[str], str]:
    """The modifiers and the main key of a combo such as "cmd+shift+return"."""
    mods: set[str] = set()
    key = ""
    for part in (p.strip() for p in combo.lower().split("+")):
        if part in _MODIFIERS:
            mods.add(_MODIFIERS[part])
        elif part:
            key = part
    return frozenset(mods), key


def _is(key: str, codes: tuple[int, ...]) -> bool:
    """By the code the input layer sends, so every name for a key is rated as the key is."""
    return CODES.get(key) in codes


def rate(combo: str) -> KeyRisk:
    """Return or Enter with a modifier, Cmd+Delete (either delete key), Ctrl+J or Ctrl+M and Cmd+V
    always ask. A bare Return, Enter, Space or Delete, and a single printable key, ask by what has
    focus."""
    mods, key = parse(combo)
    sends = _is(key, RETURN)
    if (
        (sends and mods)
        or (_is(key, DELETE) and "cmd" in mods)
        or (key in ("j", "m") and "ctrl" in mods)
        or is_paste(combo)
    ):
        return KeyRisk.ALWAYS
    by_focus = sends or _is(key, SPACE) or is_bare_delete(combo) or is_single_key(combo)
    return KeyRisk.BY_FOCUS if by_focus else KeyRisk.NONE


def is_paste(combo: str) -> bool:
    mods, key = parse(combo)
    return key == "v" and mods == {"cmd"}


def is_bare_delete(combo: str) -> bool:
    mods, key = parse(combo)
    return not mods and _is(key, DELETE)


def is_single_key(combo: str) -> bool:
    """A printable key, with or without Shift: typing in a field, a shortcut anywhere else."""
    mods, key = parse(combo)
    return len(key) == 1 and mods <= {"shift"}


def is_bare_return(combo: str) -> bool:
    mods, key = parse(combo)
    return not mods and _is(key, RETURN)


def presses_default(combo: str) -> bool:
    """Return, Enter or Space alone: in a dialog, the default button takes it."""
    mods, key = parse(combo)
    return not mods and (_is(key, RETURN) or _is(key, SPACE))


def types_text(combo: str) -> bool:
    """Whether the key types or pastes text: a plain character (shift allowed) or Cmd+V.
    Refused in a password field."""
    mods, key = parse(combo)
    return (len(key) == 1 and mods <= {"shift"}) or (key == "v" and mods == {"cmd"})


_ADDRESS = re.compile(
    r"^(https?://\S+|www\.\S+|[\w-]+(\.[\w-]+)+(:\d+)?/\S*|[\w-]+(\.[\w-]+)+:\d+)$"
)


def looks_like_address(value: str) -> bool:
    """A web address: with a scheme, or www., or a host followed by a path or a port. A bare
    "file.txt" is not one."""
    return bool(_ADDRESS.match(value.strip()))


_OTHER_SCHEME = re.compile(
    r"^(?!https?:)[a-z][a-z0-9+.-]*://\S+$|^(?:file|javascript|data):\S+$", re.I
)


def opens_other_scheme(focused: Element) -> bool:
    """A field that holds an address ax_open would not open (file:, javascript: ...): Return in a
    browser's address bar would open it."""
    return focused.role is Role.FIELD and bool(_OTHER_SCHEME.match(focused.value.strip()))


def rate_return(focused: Element | None) -> tuple[Verdict, str]:
    """What a bare Return does, by what has focus. The second value is the field's label when the
    focus is a field, for the question; "" otherwise."""
    if focused is None:
        return Ask("the focused control cannot be read"), ""
    texts = texts_of(focused)
    if focused.role is not Role.FIELD:  # a button, a link: the texts of the control
        return rate_texts(texts), ""
    label = label_of(focused)
    if "multiline" in focused.states:  # a new line, unless it is a composer where Return sends
        return (Ask(SUBMITS) if is_composer(texts) else Routine()), label
    if looks_like_address(focused.value):  # as ax_open would
        value = focused.value.strip()
        reason = links.risk(value if "://" in value else f"https://{value}", None)
        return (Ask(reason) if reason else Routine()), label
    if "search" in focused.states or is_search(texts):
        return Routine(), label
    return Ask(SUBMITS), label
