from screen_mcp.core.fold import kind, region_name, region_note, region_unchanged, replacing, runs


def link(i: int) -> str:
    return f"[link e{i}] Item {i}"


def folded(n: int) -> list[str]:
    return runs([link(i) for i in range(n)])


POSTS = [
    line for i in range(40) for line in (f"# Post {i}", "[button e1] Like", "[button e2] Share")
]


def test_thirty_in_a_row_stay():
    assert len(folded(30)) == 30


def test_thirty_one_fold_to_first_ten_a_line_and_last_three():
    out = folded(31)
    assert len(out) == 14 and out[10] == "(18 more like these; mode text reads them all)"
    assert out[0] == link(0) and out[-1] == link(30)


def test_two_hundred_keep_ten_plus_three_plus_the_line():
    out = folded(200)
    assert len(out) == 14 and out[11] == link(197)


def test_forty_posts_of_three_lines_fold_by_post():
    out = runs(POSTS)
    assert len(out) == 10 * 3 + 1 + 3 * 3 and out[30].startswith("(27 more")


def test_thirty_posts_of_three_lines_stay():
    assert len(runs(POSTS[:90])) == 90


def test_a_different_line_inside_breaks_the_run():
    assert len(runs(["# Mid" if i == 20 else link(i) for i in range(40)])) == 40


def test_plain_lines_are_never_folded():
    assert len(runs(["page: x"] * 50)) == 50


def test_a_run_after_other_lines_still_folds():
    out = runs(["# Top", *[link(i) for i in range(40)], "[button e9] End"])
    assert len(out) == 1 + 14 + 1 and out[0] == "# Top" and out[-1] == "[button e9] End"


def test_kinds():
    assert kind("[link e1] a") == "link" and kind("[field e2 Name]") == "field"
    assert kind("# H") == "#" and kind("page: x") == "" and kind("[button] Save") == "button"


def test_region_unchanged_text_folds_changed_or_empty_does_not():
    assert region_unchanged("a\nb", "a\nb")
    assert not region_unchanged("a", "b")
    assert not region_unchanged(None, "a")
    assert not region_unchanged("", "")


def test_region_names_and_the_one_line():
    assert region_name("navigation") == "navigation" and region_name("footer") == "footer"
    assert region_name("complementary") == "complementary"
    assert region_name("main") is None and region_name("") is None
    assert region_note("navigation", 40) == "(navigation unchanged, 40 items)"


def test_region_lines_replaced_in_place():
    assert replacing(["a", "b", "c", "d"], [(range(1, 3), "x")]) == ["a", "x", "d"]
    assert replacing(["a", "b", "c", "d"], [(range(0, 1), "x"), (range(2, 4), "y")]) == [
        "x",
        "b",
        "y",
    ]
