import pytest
from conftest import call, ref_of, session, world

from axtree_mcp.backends.base import App
from axtree_mcp.core.model import Element
from axtree_mcp.core.roles import Role
from axtree_mcp.policy import CODE_APPS, PRIVATE_APPS, Policy
from support import every

pytestmark = pytest.mark.anyio


async def names(w) -> set[str]:
    async with session(w) as c:
        return {t.name for t in (await c.list_tools()).tools}


async def test_read_only_registers_two_tools():
    assert await names(world(Policy(read_only=True))) == {"ax_read", "ax_capture", "ax_show"}


async def test_no_capture_removes_the_capture_tool():
    got = await names(world(Policy(no_capture=True)))
    assert "ax_capture" not in got and len(got) == 4
    assert await names(world(Policy(read_only=True, no_capture=True))) == {"ax_read", "ax_show"}


async def test_a_private_app_gives_its_name_and_nothing_else():
    w = world(Policy(private=frozenset({"test.mail"})))
    async with session(w) as c:
        out = await call(c, "ax_read", mode="outline")
    assert out == "Mail is a private app: its contents are not read."


async def test_a_default_private_app_is_private_without_a_switch():
    w = world()
    w.fake.add_app("Vault", Element(Role.WINDOW), bundle_id="com.1password.1password")
    async with session(w) as c:
        assert "private app" in await call(c, "ax_read", app="Vault")
        assert "private app" in await call(c, "ax_capture", app="Vault")
    assert w.asked == []


async def test_a_private_app_can_be_named_by_its_name_too():
    w = world(Policy(private=frozenset({"Shell"})))
    async with session(w) as c:
        assert "private app" in await call(c, "ax_read", app="Shell")


async def test_only_the_allowed_apps_can_be_read():
    w = world(Policy(apps=frozenset({"mail"})))
    async with session(w) as c:
        assert (await call(c, "ax_read", mode="outline")).startswith("<window")
        assert await call(c, "ax_read", app="Shell") == "Refused: Shell is not in the allowed apps."


async def test_a_terminal_can_be_read_but_not_acted_in_unless_the_switch_is_on():
    term = sorted(CODE_APPS)[0]
    w = world(shell=term)
    async with session(w) as c:
        e = await call(c, "ax_read", app="Shell")
        out = await call(c, "ax_act", ref=ref_of(e, "Run"), action="press")
    assert out.startswith("1. Refused: Shell runs code") and w.presses() == 0
    w2 = world(Policy(allow_terminals=True), shell=term)
    async with session(w2) as c:
        e = await call(c, "ax_read", app="Shell")
        out = await call(c, "ax_act", ref=ref_of(e, "Run"), action="press")
    assert out.startswith("1. Done: press Run.") and w2.presses("run") == 1


def test_the_two_tables_are_bundle_ids():
    assert "com.apple.keychainaccess" in PRIVATE_APPS and "com.apple.terminal" in CODE_APPS
    assert all("." in x and x == x.lower() for x in PRIVATE_APPS | CODE_APPS)


def test_block_names_the_reason():
    mail = App(1, "Mail", "x.mail")
    assert Policy().block(mail, acting=True) is None
    assert Policy(apps=frozenset({"X.Mail"})).block(mail, acting=False) is None
    assert (
        Policy(apps=frozenset({"other"})).block(mail, acting=False)
        == "Mail is not in the allowed apps"
    )


def _more_password_managers_and_authenticators_are_private(bundle: str):
    assert Policy().is_private(App(1, "X", bundle))


def test_more_password_managers_and_authenticators_are_private():
    every(
        "bundle",
        [
            "me.proton.pass.electron",
            "in.sinew.enpass-desktop",
            "com.nordsec.nordpass",
            "com.keepersecurity.keeper",
            "com.markmcguill.strongbox.mac",
            "com.authy.authy-desktop",
        ],
        _more_password_managers_and_authenticators_are_private,
    )


def _apps_that_run_code_are_refused_for_acting_and_open_for_reading(bundle: str):
    app = App(1, "Editor", bundle)
    assert Policy().block(app, acting=True) == (
        "Editor runs code, and acting in apps that run code is switched off"
    )
    assert Policy().block(app, acting=False) is None
    assert Policy(allow_terminals=True).block(app, acting=True) is None


def test_apps_that_run_code_are_refused_for_acting_and_open_for_reading():
    every(
        "bundle",
        [
            "com.apple.terminal",
            "com.apple.scripteditor2",
            "com.apple.automator",
            "com.apple.shortcuts",
            "com.microsoft.VSCode",
            "com.microsoft.VSCodeInsiders",
            "com.vscodium",
            "com.todesktop.230313mzl4w4u92",
            "com.exafunction.windsurf",
            "dev.zed.Zed",
            "dev.zed.Zed-Preview",
            "com.apple.dt.Xcode",
            "org.tabby",
            "com.termius-dmg.mac",
            "com.jetbrains.intellij",
            "com.jetbrains.pycharm",
            "com.jetbrains.fleet",
        ],
        _apps_that_run_code_are_refused_for_acting_and_open_for_reading,
    )


def _other_apps_are_not_apps_that_run_code(bundle: str):
    assert Policy().block(App(1, "X", bundle), acting=True) is None


def test_other_apps_are_not_apps_that_run_code():
    every(
        "bundle",
        ["com.apple.mail", "com.apple.TextEdit", "com.jetbrainsfan.app"],
        _other_apps_are_not_apps_that_run_code,
    )
