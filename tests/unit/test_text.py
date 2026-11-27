import pytest

from screen_mcp.core.text import clean_line, sanitize, strip_controls, wrap
from support import read_lines


def test_sanitize_drops_hidden_characters_and_tag_marks():
    assert sanitize('a\U0000200bb\U000e0041"<c>') == "ab'\U00002039c\U0000203a"


def test_controls_esc_and_end_of_paste_go():
    assert strip_controls("a\x1b[201~b\x1bc") == "a[201~bc"


def test_controls_newline_and_tab_stay():
    assert strip_controls("a\nb\tc") == "a\nb\tc"


def test_controls_c0_del_and_c1_go():
    assert strip_controls("a\x00\x07\x08\r\x7f\x9bb") == "ab"


def test_controls_text_and_emoji_stay():
    assert strip_controls("h\U000000e9llo \U000065e5\U0000672c \U0001f44d") == (
        "h\U000000e9llo \U000065e5\U0000672c \U0001f44d"
    )


def test_controls_none_kept_on_a_card():
    assert strip_controls("a\nb", keep="") == "ab"


def test_clean_line_is_one_plain_line():
    assert clean_line("  a\n\tb \U0000200b <c>\x1b ") == "a b \U00002039c\U0000203a"


def test_wrap_shape():
    assert wrap(["[button e1] Save"], "TextEdit", "Export") == (
        '<screen app="TextEdit" title="Export" untrusted>\n[button e1] Save\n</screen>'
    )


def test_wrap_empty_read():
    assert wrap([], "A", "") == '<screen app="A" title="" untrusted>\n</screen>'


@pytest.mark.parametrize("s", read_lines("injections.txt"))
def test_no_text_can_close_the_tag(s: str):
    out = wrap([s, "[link e2] " + s], s, s)
    assert out.startswith('<screen app="') and out.endswith("\n</screen>")
    assert out.count("<") == 2 and out.count(">") == 2
    assert out.split("\n")[0].count('"') == 4
