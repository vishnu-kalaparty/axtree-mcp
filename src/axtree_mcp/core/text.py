"""Text on its way to the model: hidden characters dropped, and wrapped so it reads as untrusted."""

import unicodedata

_TAGS = range(0xE0000, 0xE0080)
_HARMLESS = str.maketrans({'"': "'", "<": "‹", ">": "›"})


def sanitize(s: str) -> str:
    """Drop format and tag characters (zero-width, bidi, U+E0000..E007F); make quotes and angle
    brackets harmless so a label or title cannot close the tag around it."""
    kept = (c for c in s if unicodedata.category(c) != "Cf" and ord(c) not in _TAGS)
    return "".join(kept).translate(_HARMLESS)


def strip_controls(s: str, keep: str = "\n\t") -> str:
    """Drop C0 (ESC included), DEL and C1 controls except those in `keep`. A bracketed paste into a
    terminal ends at ESC [ 201 ~, so the escape must never get through."""
    return "".join(c for c in s if c in keep or not (ord(c) < 0x20 or 0x7F <= ord(c) <= 0x9F))


def clean_line(s: str) -> str:
    """One plain line: whitespace collapsed, controls dropped, sanitized."""
    return " ".join(strip_controls(sanitize(s)).split())


def app_text(s: str, limit: int = 80) -> str:
    """Any string that comes from an app, made safe to put in a reply or a question: one plain
    line (no newline can start a forged line), cut at `limit` characters."""
    one = clean_line(s[: limit * 4])
    return one if len(one) <= limit else one[: limit - 1] + "\u2026"


def wrap(lines: list[str], app: str, title: str) -> str:
    head = f'<window app="{clean_line(app)}" title="{clean_line(title)}" untrusted>'
    return "\n".join([head, *map(clean_line, lines), "</window>"])


def is_bare_name(name: str) -> bool:
    """An app's bare name: not empty, and no path in it."""
    return bool(name) and "/" not in name and "\\" not in name and ".." not in name


def squash(name: str) -> str:
    """A name to compare apps and sites by: lower case, no spaces."""
    return "".join(name.casefold().split())


def cap_lines(lines: list[str], limit: int) -> list[str]:
    """Whole lines up to about `limit` characters in all, then one line saying how many are left."""
    used = 0
    for i, line in enumerate(lines):
        used += len(line) + 1
        if used > limit and i:
            return [*lines[:i], f"({len(lines) - i} more lines; use find)"]
    return lines
