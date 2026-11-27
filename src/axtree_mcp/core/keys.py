"""Parses a shortcut and rates what pressing it may do."""

from enum import StrEnum


class KeyRisk(StrEnum):
    NONE = "none"
    ALWAYS = "always"  # asked whatever has focus
    BY_FOCUS = "by_focus"  # asked when the focused control sends or submits, or cannot be read


_MODIFIERS = {
    "cmd": "cmd", "command": "cmd", "⌘": "cmd", "shift": "shift", "⇧": "shift",
    "opt": "opt", "option": "opt", "alt": "opt", "⌥": "opt",
    "ctrl": "ctrl", "control": "ctrl", "⌃": "ctrl",
}  # fmt: skip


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


def rate(combo: str) -> KeyRisk:
    """Return or Enter with a modifier, Cmd+Delete, and Ctrl+J or Ctrl+M (a line feed and a carriage
    return) always ask. A bare Return, Enter or Space asks by what has focus."""
    mods, key = parse(combo)
    sends = key in ("return", "enter")
    if (
        (sends and mods)
        or (key in ("delete", "backspace") and "cmd" in mods)
        or (key in ("j", "m") and "ctrl" in mods)
    ):
        return KeyRisk.ALWAYS
    return KeyRisk.BY_FOCUS if sends or key == "space" else KeyRisk.NONE


def types_text(combo: str) -> bool:
    """Whether the key types or pastes text: a plain character (shift allowed) or Cmd+V.
    Refused in a password field."""
    mods, key = parse(combo)
    return (len(key) == 1 and mods <= {"shift"}) or (key == "v" and mods == {"cmd"})
