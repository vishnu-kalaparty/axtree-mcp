import pytest

from axtree_mcp.core.refs import Ref, RefError, RefTable


def test_names_count_up_per_element():
    refs = RefTable()
    assert [refs.name(k, "button", "x") for k in ("a", "b", "c")] == ["e1", "e2", "e3"]


def test_the_same_key_keeps_its_name_across_reads():
    refs = RefTable()
    refs.begin(1)
    first = refs.name("a", "button", "Save")
    refs.name("b", "link", "Home")
    refs.begin(1)
    assert refs.name("a", "button", "Save") == first == "e1"


def test_a_new_element_never_takes_an_old_name():
    refs = RefTable()
    refs.name("a", "button", "Save")
    refs.begin(1)
    assert refs.name("b", "button", "Save") == "e2"
    refs.begin(1)
    assert refs.name("c", "button", "Save") == "e3"


def test_a_name_stays_usable_when_a_later_read_leaves_it_out():
    refs = RefTable()
    refs.begin(7)
    refs.name(("row", 9), "item", "Row")
    refs.begin(7)  # a text read names fewer elements
    refs.name("other", "button", "Go")
    assert refs.resolve("e1") == Ref(("row", 9), 7)


def test_names_keep_the_app_they_were_read_in():
    refs = RefTable()
    refs.begin(1)
    refs.name("a", "button", "One")
    refs.begin(2)
    refs.name("b", "button", "Two")
    assert refs.resolve("e1").pid == 1 and refs.resolve("e2").pid == 2


def test_resolve_unknown_name_is_a_clear_error():
    with pytest.raises(RefError, match="No element e99"):
        RefTable().resolve("e99")


def test_the_last_label_is_kept_and_sanitized():
    refs = RefTable()
    refs.name("a", "button", 'Say "hi" ' + "x" * 100)
    assert refs.label("e1") == "button “Say 'hi' " + "x" * 50 + "…”"
    refs.name("a", "button", "Renamed")
    assert refs.label("e1") == "button “Renamed”"


def test_label_of_an_unknown_name_is_empty():
    assert RefTable().label("e5") == ""
