from axtree_mcp.core.text import (
    cap_lines,
    clean_line,
    is_bare_name,
    sanitize,
    squash,
    strip_controls,
    wrap,
)
from support import every, read_lines


def test_sanitize_drops_hidden_characters_and_tag_marks():
    assert sanitize('a\U0000200bb\U000e0041"<c>') == "ab'\U00002039c\U0000203a"


EMOJI = "h\U000000e9llo \U000065e5\U0000672c \U0001f44d"


def _strip_controls(text: str, keep: str, want: str):
    assert strip_controls(text, keep=keep) == want


def test_strip_controls_drops_controls_and_keeps_newline_and_tab_unless_told():
    every(
        "text, keep, want",
        [
            ("a\x1b[201~b\x1bc", "\n\t", "a[201~bc"),  # escape and end of paste go
            ("a\nb\tc", "\n\t", "a\nb\tc"),
            ("a\x00\x07\x08\r\x7f\x9bb", "\n\t", "ab"),  # C0, DEL and C1 go
            (EMOJI, "\n\t", EMOJI),  # text and emoji stay
            ("a\nb", "", "ab"),  # on a card nothing is kept
        ],
        _strip_controls,
    )


def test_clean_line_is_one_plain_line():
    assert clean_line("  a\n\tb \U0000200b <c>\x1b ") == "a b \U00002039c\U0000203a"


def test_wrap_shape():
    assert wrap(["[button e1] Save"], "TextEdit", "Export") == (
        '<window app="TextEdit" title="Export" untrusted>\n[button e1] Save\n</window>'
    )


def test_wrap_empty_read():
    assert wrap([], "A", "") == '<window app="A" title="" untrusted>\n</window>'


def _no_text_can_close_the_tag(s: str):
    out = wrap([s, "[link e2] " + s], s, s)
    assert out.startswith('<window app="') and out.endswith("\n</window>")
    assert out.count("<") == 2 and out.count(">") == 2
    assert out.split("\n")[0].count('"') == 4


def test_no_text_can_close_the_tag():
    every("s", read_lines("injections.txt"), _no_text_can_close_the_tag)


def test_cap_lines_keeps_whole_lines_and_counts_the_rest():
    lines = ["a" * 100] * 10
    assert cap_lines(lines, 10_000) == lines
    out = cap_lines(lines, 350)
    assert out == [*lines[:3], "(7 more lines; use find)"]
    assert cap_lines(["a" * 500], 100) == ["a" * 500]  # the first line is always whole


def test_squash_and_bare_names():
    assert squash("Day One") == squash("dayone") == "dayone"
    assert is_bare_name("Day One") and not any(map(is_bare_name, ["", "a/b", "a\\b", "..", "x..y"]))
