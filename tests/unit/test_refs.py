import pytest

from axtree_mcp.core.refs import Ref, RefError, RefTable


def test_names_count_up_per_element():
    refs = RefTable()
    assert [refs.name(k, "button", "x", 1) for k in ("a", "b", "c")] == ["e1", "e2", "e3"]


def test_the_same_key_keeps_its_name_across_reads():
    refs = RefTable()
    first = refs.name("a", "button", "Save", 1)
    refs.name("b", "link", "Home", 1)
    assert refs.name("a", "button", "Save", 1) == first == "e1"


def test_a_new_element_never_takes_an_old_name():
    refs = RefTable()
    refs.name("a", "button", "Save", 1)
    assert refs.name("b", "button", "Save", 1) == "e2"
    assert refs.name("c", "button", "Save", 1) == "e3"


def test_a_name_stays_usable_when_a_later_read_leaves_it_out():
    refs = RefTable()
    refs.name(("row", 9), "item", "Row", 7)
    refs.name("other", "button", "Go", 7)
    assert refs.resolve("e1") == Ref(("row", 9), 7)


def test_names_keep_the_app_they_were_read_in():
    refs = RefTable()
    refs.name("a", "button", "One", 1)
    refs.name("b", "button", "Two", 2)
    assert refs.resolve("e1").pid == 1 and refs.resolve("e2").pid == 2


def test_resolve_unknown_name_is_a_clear_error():
    with pytest.raises(RefError, match="No element e99"):
        RefTable().resolve("e99")


def test_the_last_label_is_kept_and_sanitized():
    refs = RefTable()
    refs.name("a", "button", 'Say "hi" ' + "x" * 100, 1)
    assert refs.label("e1") == "button “Say 'hi' " + "x" * 50 + "…”"
    refs.name("a", "button", "Renamed", 1)
    assert refs.label("e1") == "button “Renamed”"


def test_label_of_an_unknown_name_is_empty():
    assert RefTable().label("e5") == ""
