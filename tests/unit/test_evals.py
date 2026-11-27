import json

from evals.tokens import encode


def test_the_screenshot_rule_gives_1560_for_1920_by_1080():
    assert encode.screenshot_tokens(1920, 1080) == 1560


def test_a_small_image_is_not_resized_and_a_huge_one_stays_within_the_budget():
    assert encode.screenshot_tokens(800, 600) == 29 * 22  # ceil(800/28) * ceil(600/28)
    assert encode.screenshot_tokens(9000, 6000) <= 1568
    assert encode.screenshot_tokens(1, 1) == 1


def test_every_saved_window_has_a_size_and_gives_all_text_encodings():
    paths = sorted(encode.WINDOWS.glob("*.json"))
    assert {p.stem for p in paths} == {"form", "table", "sheet", "web-article", "web-table"}
    for path in paths:
        window = encode.load(path)
        assert len(window["pixels"]) == 2 and all(n > 0 for n in window["pixels"])
        s = encode.sizes(window)
        assert (s["raw_chars"] or 0) > (s["outline_chars"] or 0) > 0 and (s["text_chars"] or 0) > 0


def test_the_raw_tree_is_compact_json_that_loads_back():
    window = encode.load(encode.WINDOWS / "form.json")
    tree = encode.element_from_dict(window["tree"])
    assert json.loads(encode.raw_tree(tree))["role"] == "window"
    assert " " not in encode.raw_tree(tree).replace("Export options", "")[:20]


def test_the_reply_after_a_press_is_the_step_line_and_only_what_changed():
    window = encode.load(encode.WINDOWS / "form.json")
    before = encode.element_from_dict(window["tree"])
    after = encode.element_from_dict(window["after"])
    reply = encode.after_press(before, after, window["press"])
    assert reply.startswith("1. Done: press Wrap.\n<window")
    assert "~ [button" in reply and len(reply) < len(encode.outline_read(before))
