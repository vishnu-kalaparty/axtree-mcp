"""Tests of the real backend, against a small window this suite starts itself. They never read or
touch any other app. Skipped off macOS, without the Accessibility permission, and when the
fixture's window cannot be seen (a locked screen, no display)."""

from collections.abc import Iterator

import pytest

pytest.importorskip("ApplicationServices")

from mac_helpers import Fixture  # noqa: E402

from axtree_mcp.backends.macos import MacBackend, permission  # noqa: E402
from evals.fixture import NotShown, start_fixture  # noqa: E402


@pytest.fixture(scope="module")
def fixture() -> Iterator[Fixture]:
    if not permission.granted():
        pytest.skip("Accessibility is not granted to this process")
    try:
        proc = start_fixture()
    except NotShown as e:
        pytest.skip(str(e))
    try:
        yield Fixture(proc.pid, MacBackend())
    finally:
        proc.terminate()
        proc.wait(5)
