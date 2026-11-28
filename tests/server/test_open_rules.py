"""ax_open checks the policy before anything is launched, and takes only an app's bare name."""

import pytest
from conftest import call, session, world

from axtree_mcp.backends.base import App
from axtree_mcp.policy import Policy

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


@pytest.mark.parametrize(
    "target",
    ["/Applications/Vault.app", "../Vault", "Vault/../Notes", "..", "a\\b", "~/Vault", "/bin/sh"],
)
async def test_a_target_that_is_not_a_bare_name_is_not_sent(target: str):
    w = world()
    installed(w, "Vault", "x.vault")
    async with session(w) as c:
        out = await call(c, "ax_open", target=target)
    assert out == "Not sent: only the bare name of an app can be opened." and opened(w) == []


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
