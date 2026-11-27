from axtree_mcp.core.walkorder import priority


def test_the_focused_branch_is_visited_first_then_document_order():
    assert priority([False, False, True, False], 10) == [2, 0, 1, 3]


def test_a_cap_never_cuts_the_focused_branch():
    assert priority([False] * 300 + [True], 250)[0] == 300
    assert len(priority([False] * 300 + [True], 250)) == 250


def test_nothing_focused_is_plain_document_order():
    assert priority([False, False, False], 2) == [0, 1]
    assert priority([], 5) == []
