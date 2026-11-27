"""Chromium, checked against a separate browser instance with a throwaway profile.

Off by default: set AXTREE_BROWSER_TESTS=1. The instance is found by its own --user-data-dir and
only its process tree is stopped; no other browser process or window is read or touched. Chromium
brings a new instance to the front whatever `open -g` says, so the fixture puts the app that was in
front before back at once."""

from collections.abc import Iterator

import pytest

pytest.importorskip("ApplicationServices")

from browser_helpers import Browser, find, open_instance, wait  # noqa: E402


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="module")
def browser() -> Iterator[Browser]:
    """An instance started with --force-renderer-accessibility, with the page's tree built."""
    for b in open_instance(("--force-renderer-accessibility",)):

        def ready(b: Browser = b) -> bool:
            try:
                return find(b.root(), "Send") is not None
            except Exception:
                return False

        assert wait(ready, 15), "the page's tree never appeared even with the flag"
        b.send_behind()
        yield b


@pytest.fixture
def plain_browser() -> Iterator[Browser]:
    """An instance started without the flag, as a user's browser is."""
    yield from open_instance(())
