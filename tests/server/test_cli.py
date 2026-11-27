import pytest
from conftest import world

from axtree_mcp.backends.fake import FakeScreen
from axtree_mcp.cli import doctor, parse
from axtree_mcp.policy import Policy


def test_the_switches_become_a_policy():
    cmd, p = parse(
        ["--read-only", "--confirm", "all", "--apps", "A,B", "--private", "X", "--private", "Y,Z",
         "--allow-terminals", "--no-capture", "--no-browser-wake",
         "--quiet-when-running", "x.player"]
    )  # fmt: skip
    assert cmd == "serve"
    assert p == Policy(
        read_only=True,
        confirm="all",
        apps=frozenset({"A", "B"}),
        private=frozenset({"X", "Y", "Z"}),
        allow_terminals=True,
        no_capture=True,
        no_browser_wake=True,
        quiet_when_running="x.player",
    )
    assert parse([]) == ("serve", Policy())
    assert parse(["doctor"])[0] == "doctor"


def test_confirm_takes_only_the_three_words():
    with pytest.raises(SystemExit):
        parse(["--confirm", "maybe"])


def test_doctor_names_the_app_that_holds_the_permission():
    w = world()
    lines: list[str] = []
    assert doctor(w.fake, lines.append) == 0
    assert lines[-1] == "Accessibility belongs to the app that launched this server: Shell."
    assert "granted" in lines[0]


def test_doctor_says_when_the_permission_is_missing():
    w = world()
    w.fake.granted = False
    lines: list[str] = []
    assert doctor(w.fake, lines.append) == 1
    assert "not granted" in " ".join(lines) and "Shell" in lines[-1]


def test_doctor_says_when_there_is_no_backend():
    lines: list[str] = []
    assert doctor(None, lines.append) == 1
    assert "no backend" in lines[0].lower()


def test_doctor_without_a_host_app():
    fake = FakeScreen()
    lines: list[str] = []
    assert doctor(fake, lines.append) == 0
    assert lines[-1] == (
        "Accessibility belongs to the app that started this session. None of this process's "
        "parents is a regular app (none found), so it cannot be named here."
    )


def test_doctor_lists_the_parents_it_looked_at():
    class Parents(FakeScreen):
        def parents(self) -> list[str]:
            return ["zsh", "claude", "zsh"]

    lines: list[str] = []
    doctor(Parents(), lines.append)
    assert "(zsh, claude)" in lines[-1]
