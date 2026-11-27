from axtree_mcp.core.diff import After, Changes, Full, Unchanged, after_action, compare

READ = [
    "# Settings",
    "[button e1] Save",
    "[button e2] Cancel",
    "[field e3 Name] Ann",
    "[link e4] Help",
    "[button e5] Reset",
]


def test_the_first_read_is_full():
    assert compare(None, READ) == Full(READ)


def test_the_same_read_is_unchanged():
    assert compare(READ, list(READ)) == Unchanged()


def test_an_added_and_a_removed_line():
    now = [*READ[:5], "[link e9] Docs"]
    assert compare(READ, now) == Changes(["+ [link e9] Docs", "- [button e5] Reset"])


def test_a_line_whose_name_exists_in_both_reads_is_one_change():
    now = [*READ[:3], "[field e3 Name] Bob", *READ[4:]]
    assert compare(READ, now) == Changes(["~ [field e3 Name] Bob"])


def test_a_changed_state_is_one_change():
    now = [READ[0], "[button e1] Save (disabled)", *READ[2:]]
    assert compare(READ, now) == Changes(["~ [button e1] Save (disabled)"])


def test_a_name_in_only_one_read_is_an_add_and_a_remove():
    now = [*READ[:5], "[button e7] Reset"]
    assert compare(READ, now) == Changes(["+ [button e7] Reset", "- [button e5] Reset"])


def test_lines_without_a_name_are_added_or_removed():
    assert compare(["a", "b", "c", "d"], ["a", "b", "c", "x"]) == Changes(["+ x", "- d"])


def test_more_than_half_changed_is_full():
    now = [
        "# Other",
        "[button e1] Save",
        "[link e8] A",
        "[link e9] B",
        "[link e10] C",
        "[link e11] D",
    ]
    assert compare(READ, now) == Full(now)


def test_half_of_the_lines_is_still_changes_more_is_full():
    prev = ["a", "b", "c", "d", "e"]
    assert isinstance(compare(prev, ["a", "b", "c", "d", "x", "y"]), Changes)  # 3 of 6
    assert isinstance(compare(prev, ["a", "b", "c", "x", "y", "z"]), Full)  # 5 of 6


def test_only_a_new_order_is_unchanged():
    assert compare(["a", "b"], ["b", "a"]) == Unchanged()


OUT = [f"[button e{i}] Item {i}" for i in range(1, 7)]
TEXT = ["Saved: 0", *OUT]


def test_an_outline_change_is_the_reply():
    out2 = [*OUT[:1], "[button e2] Item 2 (on)", *OUT[2:]]
    got = after_action(OUT, out2, TEXT, ["Saved: 0", *out2])
    assert got == After(["~ [button e2] Item 2 (on)"])


def test_when_only_text_changed_the_changed_text_lines_are_the_reply():
    text2 = ["Saved: 1", *OUT]
    got = after_action(OUT, OUT, TEXT, text2)
    assert got == After(["+ Saved: 1", "- Saved: 0"], 0, text=True)


def test_nothing_changed_is_none():
    assert after_action(OUT, OUT, TEXT, TEXT) is None


def test_text_lines_are_capped_and_the_rest_counted():
    before = [f"line {i}" for i in range(40)]
    now = [f"new {i}" for i in range(40)]
    got = after_action(OUT, OUT, before, now, cap=12)
    assert got is not None and len(got.lines) == 12 and got.more == 68 and got.text
