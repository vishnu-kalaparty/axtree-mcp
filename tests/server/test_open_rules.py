"""ax_open checks the policy before anything is launched, and takes only an app's bare name."""

import pytest
from conftest import call, session, world

from axtree_mcp.backends.base import App
from axtree_mcp.policy import Policy
from support import every_async

pytestmark = pytest.mark.anyio


def installed(w, name: str, bundle: str) -> None:
    w.fake.installed[name] = App(0, name, bundle)


def opened(w) -> list:
    return [x for x in w.fake.log if x.name == "open"]


async def test_a_private_app_that_is_not_running_is_refused_before_it_is_launched():
    w = world()
    installed(w, "Vault", "com.1password.1password")
    async with session(w) as c:
        out = await call(c, "ax_open", target="Vault")
    assert out == "Refused: Vault is a private app." and opened(w) == []


async def test_an_app_outside_the_allowed_apps_is_not_launched():
    w = world(Policy(apps=frozenset({"mail"})))
    installed(w, "Notes", "com.apple.notes")
    async with session(w) as c:
        out = await call(c, "ax_open", target="Notes")
    assert out == "Refused: Notes is not in the allowed apps." and opened(w) == []


async def test_an_installed_app_that_is_allowed_is_opened():
    w = world()
    installed(w, "Notes", "com.apple.notes")
    async with session(w) as c:
        out = await call(c, "ax_open", target="Notes")
    assert out.startswith("Done: opened Notes.") and len(opened(w)) == 1


async def _a_target_that_is_not_a_bare_name_is_not_sent(target: str):
    w = world()
    installed(w, "Vault", "x.vault")
    async with session(w) as c:
        out = await call(c, "ax_open", target=target)
    assert out == "Not sent: only the bare name of an app can be opened." and opened(w) == []


async def test_a_target_that_is_not_a_bare_name_is_not_sent():
    await every_async(
        "target",
        [
            "/Applications/Vault.app",
            "../Vault",
            "Vault/../Notes",
            "..",
            "a\\b",
            "~/Vault",
            "/bin/sh",
        ],
        _a_target_that_is_not_a_bare_name_is_not_sent,
    )


async def test_a_name_that_matches_no_installed_app_is_not_sent():
    w = world()
    async with session(w) as c:
        out = await call(c, "ax_open", target="Nonesuch")
    assert out == "Not sent: no app called Nonesuch was found." and opened(w) == []


async def test_a_running_private_app_is_refused_too():
    w = world()
    w.fake.add_app("Vault", w.root, bundle_id="com.1password.1password")
    async with session(w) as c:
        out = await call(c, "ax_open", target="Vault")
    assert out == "Refused: Vault is a private app." and opened(w) == []


def opened_with(w) -> list[str]:
    return [x.action for x in opened(w)]


async def test_an_address_opens_with_the_installed_app_of_the_site():
    w = world()
    installed(w, "Slack", "com.tinyspeck.slackmacgap")
    async with session(w) as c:
        out = await call(c, "ax_open", target="https://app.slack.com/client")
    assert out.startswith("Done: opened https://app.slack.com/client. The installed app Slack")
    assert opened_with(w) == ["Slack"]


async def test_names_are_compared_in_lower_case_and_without_spaces():
    w = world()
    installed(w, "Day One", "com.bloombuilt.dayone-mac")
    async with session(w) as c:
        await call(c, "ax_open", target="https://dayone.me/")
    assert opened_with(w) == ["Day One"]


async def test_web_opens_the_site_in_the_browser_anyway():
    w = world()
    installed(w, "Slack", "x.slack")
    async with session(w) as c:
        out = await call(c, "ax_open", target="https://slack.com/", web=True)
    assert "installed app" not in out and opened_with(w) == [""]


async def test_a_browser_is_never_the_app_for_its_own_site():
    w = world()
    installed(w, "Brave", "com.brave.browser")
    w.fake.browsers.add("Brave")
    async with session(w) as c:
        await call(c, "ax_open", target="https://brave.com/")
    assert opened_with(w) == [""]


async def test_an_address_of_no_installed_app_goes_to_the_browser():
    w = world()
    async with session(w) as c:
        out = await call(c, "ax_open", target="https://example.com/")
    assert "installed app" not in out and opened_with(w) == [""]


async def test_the_policy_judges_the_app_as_it_would_by_name():
    w = world(Policy(apps=frozenset({"Mail"})))
    installed(w, "Slack", "x.slack")
    async with session(w) as c:
        out = await call(c, "ax_open", target="https://slack.com/")
        assert out.startswith("Refused: Slack is not in the allowed apps.")
        assert "web" in out and opened(w) == []
        await call(c, "ax_open", target="https://slack.com/", web=True)
    assert opened_with(w) == [""]
