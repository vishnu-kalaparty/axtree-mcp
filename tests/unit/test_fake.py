import pytest

from axtree_mcp.backends.base import Backend, Outcome, Settle, Status, Unresponsive
from axtree_mcp.backends.fake import FakeScreen
from axtree_mcp.core.model import Element
from axtree_mcp.core.outline import outline
from axtree_mcp.core.refs import RefTable
from axtree_mcp.core.roles import Role


def get(fake: FakeScreen, key: str) -> Element:
    found = fake.alive(key)
    assert found is not None
    return found


def screen() -> tuple[FakeScreen, int]:
    root = Element(
        Role.WINDOW,
        children=[
            Element(Role.BUTTON, "Save", actions=("press",), key="save"),
            Element(
                Role.CHECKBOX, "Wrap", states=frozenset({"on"}), actions=("press",), key="wrap"
            ),
            Element(Role.FIELD, "Name", value="Ann", actions=("set_value",), key="name"),
            Element(Role.TEXT, "Nothing to do", key="note"),
        ],
    )
    fake = FakeScreen()
    return fake, fake.add_app("Notes", root, title="Draft")


def test_it_is_a_backend():
    backend: Backend = FakeScreen()
    assert backend.permission() and backend.apps() == []


def test_apps_front_and_host():
    fake, pid = screen()
    other = fake.add_app("Mail", Element(Role.WINDOW))
    assert [a.name for a in fake.apps()] == ["Notes", "Mail"]
    assert fake.front_app() is None and fake.host_app() is None
    fake.activate(other)
    fake.host_pid = pid
    assert fake.front_app() == fake.apps()[1] and fake.host_app() == fake.apps()[0]


def test_read_gives_the_whole_tree_and_the_window():
    fake, pid = screen()
    snap = fake.read(pid)
    assert (snap.app, snap.title, snap.truncated) == ("Notes", "Draft", False)
    assert outline(snap.root, RefTable(), snap.frame).lines == [
        "[button e1] Save",
        "[button e2] Wrap (on)",
        "[field e3 Name] Ann",
    ]


def test_a_press_is_sent_once_and_logged():
    fake, _ = screen()
    assert fake.perform("save", "press") == Outcome(Status.SENT)
    assert fake.count("press", "save") == 1 and fake.count("press", "wrap") == 0


def test_a_press_toggles_a_checkbox_and_typing_sets_a_value():
    fake, _ = screen()
    fake.perform("wrap", "press")
    fake.perform("name", "set_value", "Bob")
    assert "off" in get(fake, "wrap").states and get(fake, "name").value == "Bob"


def test_nothing_is_logged_before_anything_is_performed():
    fake, _ = screen()
    assert fake.log == []


def test_an_action_the_element_does_not_offer_is_not_sent():
    fake, _ = screen()
    assert fake.perform("note", "press").status is Status.NOT_SENT
    assert fake.perform("missing", "press").status is Status.NOT_SENT
    assert fake.log == []


def test_a_scripted_failure_before_acting_sends_nothing():
    fake, _ = screen()
    fake.fail("save", "before")
    assert fake.perform("save", "press").status is Status.NOT_SENT
    assert fake.count("press") == 0
    assert fake.perform("save", "press").status is Status.SENT  # the script is used up


def test_a_scripted_failure_after_acting_reports_maybe_sent():
    fake, _ = screen()
    fake.fail("wrap", "after")
    assert fake.perform("wrap", "press").status is Status.MAYBE_SENT
    assert fake.count("press", "wrap") == 1 and "off" in get(fake, "wrap").states


def test_alive_gives_the_element_as_it_is_now():
    fake, _ = screen()
    fake.change("save", name="Pay now")
    live = fake.alive("save")
    assert live is not None and live.name == "Pay now"
    assert fake.alive("gone") is None


def test_a_changed_label_shows_in_the_next_read():
    fake, pid = screen()
    fake.change("save", name="Pay")
    assert outline(fake.read(pid).root, RefTable()).lines[0] == "[button e1] Pay"


def test_keys_pointer_open_and_activate_are_logged():
    fake, pid = screen()
    assert fake.press_keys(pid, "cmd+s").status is Status.SENT
    assert fake.pointer(pid, "double_click", (1, 2)).status is Status.SENT
    assert fake.open("https://example.com/").status is Status.SENT
    fake.activate(pid)
    assert [c.name for c in fake.log] == ["press_keys", "pointer", "open", "activate"]
    assert fake.front_app() == fake.apps()[0]


def test_settle_reports_a_change_after_an_action():
    fake, pid = screen()
    assert fake.settle(pid, 1.0) is Settle.NO_CHANGE
    fake.perform("save", "press")
    assert fake.settle(pid, 1.0) is Settle.CHANGED
    assert fake.settle(pid, 1.0) is Settle.NO_CHANGE
    fake.still_changing = True
    assert fake.settle(pid, 1.0) is Settle.STILL_CHANGING


def test_settle_follows_the_clock_of_the_fake():
    fake, pid = screen()
    assert fake.settle(pid, 2.0, wait=True) is Settle.NO_CHANGE
    assert 2.0 <= fake.now < 2.1  # a wait with nothing to see lasts the whole time
    fake.notices.append(fake.now + 0.5)
    assert fake.settle(pid, 2.0, wait=True) is Settle.CHANGED


def test_alive_has_no_children_but_the_text_inside_them():
    fake, _ = screen()
    inner = Element(Role.TEXT, "", value="Go")
    fake._windows[100].root.children.append(Element(Role.BUTTON, "", children=[inner], key="kid"))
    live = get(fake, "kid")
    assert live.children == [] and live.name == "Go" and live.texts == ("Go",)


def test_visible_uses_the_frame_and_the_window():
    fake, _ = screen()
    root = fake._windows[100].root
    root.children.append(Element(Role.BUTTON, "In", key="in", frame=(10, 10, 20, 20)))
    root.children.append(Element(Role.BUTTON, "Out", key="out", frame=(10, 5000, 20, 20)))
    assert fake.visible("in", (10, 10, 20, 20)) and not fake.visible("out", (10, 5000, 20, 20))
    fake.behind["in"] = 100
    assert not fake.visible("in", (10, 10, 20, 20))


def test_apps_can_change_between_calls():
    fake, _ = screen()
    fake.launch_after(2, "Later", Element(Role.WINDOW))
    assert [a.name for a in fake.apps()] == ["Notes"]
    assert [a.name for a in fake.apps()] == ["Notes", "Later"]


def test_capture_gives_png_bytes_and_permission_can_be_withdrawn():
    fake, pid = screen()
    assert fake.capture(pid).startswith(b"\x89PNG")
    fake.granted = False
    assert not fake.permission()


def test_the_focused_element_is_the_one_marked_focused():
    fake, pid = screen()
    assert fake.focused(pid) is None
    fake.change("name", states=frozenset({"focused"}))
    focused = fake.focused(pid)
    assert focused is not None and focused.key == "name"


def test_a_hung_app_raises_instead_of_reading_empty():
    fake, pid = screen()
    fake.hang(pid)
    with pytest.raises(Unresponsive):
        fake.read(pid)


def test_apps_carry_a_bundle_id_and_a_start_time():
    fake = FakeScreen()
    pid = fake.add_app("Notes", Element(Role.WINDOW), bundle_id="x.notes")
    app = fake.apps()[0]
    assert app.pid == pid and app.bundle_id == "x.notes" and app.started > 0
