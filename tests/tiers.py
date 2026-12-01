"""The test tiers, as a pytest plugin that pyproject loads with -p (a name of its own, so it
never shadows tests/server/conftest.py). Tiers go by the resources a test uses (Software
Engineering at Google, ch. 11):

- small: tests/unit, tests/server. One process, a fake backend, no screen. Run everywhere.
- medium, marker realapp: tests/macos. The real Accessibility API on a test window the suite
  starts itself; skipped without the permission.
- medium, marker browser: tests/browser. A throwaway Chromium instance; opt in with --browser
  (or AXTREE_BROWSER_TESTS=1).

Paid model runs are not tests: they live in evals/agent and are started by hand."""

import os

import pytest

TIER = {"macos": "realapp", "browser": "browser"}


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--browser", action="store_true", help="also start a throwaway Chromium")


def pytest_configure(config: pytest.Config) -> None:
    if config.getoption("--browser"):
        os.environ["AXTREE_BROWSER_TESTS"] = "1"


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if mark := TIER.get(item.path.parent.name):
            item.add_marker(mark)
