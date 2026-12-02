# Contributing

## Set up

You need Python 3.11 or newer and [uv](https://docs.astral.sh/uv/).

    git clone https://github.com/vishnu-kalaparty/axtree-mcp
    cd axtree-mcp
    uv sync

On macOS this also installs the PyObjC packages. On other systems the pure parts install and the macOS parts are left out.

## Run the tests and checks

    uv run ruff check
    uv run ruff format --check
    uv run pyright
    uv run pytest

On Linux the macOS packages are missing, so pyright reports errors there. CI runs it on macOS only.

Tests are tiered by what they use (Software Engineering at Google, ch. 11), and each bug gets its test in the lowest tier that shows it:

| Tier | Folder | Uses | Select with |
|---|---|---|---|
| small | `tests/unit`, `tests/server` | one process and an in-memory backend; any system | `-m "not realapp and not browser"` |
| medium | `tests/macos` | the Accessibility API on a small window the tests start and read alone; skips without the permission (`uv run axtree-mcp doctor`) | `-m realapp` |
| medium | `tests/browser` | a throwaway Brave or Chrome instance; off unless asked | `--browser` |

The tiers are markers that `tests/tiers.py` sets by folder; an unknown marker is an error. Model runs that cost money are not tests: they live in `evals/agent` (see `evals/README.md`).

If you change a tool's name, description or arguments, the contract test fails. After checking that the change is meant, rewrite the saved file with:

    UPDATE_CONTRACT=1 uv run pytest tests/server/test_contract.py

## Opt-in tests

Two sets of tests change what is on your screen, so they stay off until you ask.

| Switch | What it runs | What it does to your screen |
|---|---|---|
| `AXTREE_FOCUS_TESTS=1` | The tests in `tests/macos` that need the test window in front | Brings the test window to the front and sends clicks and keys to it. Do not use the computer while it runs. |
| `--browser` (or `AXTREE_BROWSER_TESTS=1`) | `tests/browser` | Starts a separate Brave or Chrome instance with a throwaway profile and a window of its own. The instance may come to the front, and the app that was in front is put back. Your own browser is not read or touched. |

Example:

    AXTREE_FOCUS_TESTS=1 uv run pytest tests/macos

## Add a row to a rule table

The rules are tables, and each table has a test file of the same kind.

| To change | Edit | Add a test row to |
|---|---|---|
| A word that makes a label ask or refuse | `_FINAL` or `_MONEY` in `src/axtree_mcp/core/safety.py` (`_FINAL_CJK` and `_MONEY_CJK` for scripts written without spaces) | `tests/fixtures/labels.csv`: the label, then `ask`, `refuse` or `routine` |
| What makes an address ask | `src/axtree_mcp/core/links.py` | `tests/fixtures/links.csv`: the address, then `yes` or `no` |
| A private app or an app that runs code | `PRIVATE_APPS`, `CODE_APPS` or `CODE_PREFIXES` in `src/axtree_mcp/policy.py` (lower-case bundle ids) | The checks in `tests/server/test_policy.py` |
| A key that asks | `rate` in `src/axtree_mcp/core/keys.py` | The cases in `tests/unit/test_keys.py` |
| A string a read must survive | Nothing to edit | `tests/fixtures/injections.txt`: one string per line |

In the fixture files, write invisible and look-alike characters as escapes, `\uXXXX` or `\UXXXXXXXX`, so they stay visible in review.

Add the row first and see the test fail, then change the rule.

A table is one test: `every` (or `every_async`) in `tests/support.py` runs the check on each row and fails
once, listing every row that broke. A row wrapped in `pytest.param(..., marks=pytest.mark.xfail(...))` is a
known gap: it must keep failing, and the test says so when it starts to pass.

## Style

- Lines are at most 100 characters. `ruff format` sets the rest.
- The `core` package imports only the standard library and itself. Anything that needs the operating system goes in a backend.
- Never wait a fixed time. Wait for a condition with `core.settle.until`, or for state to hold still with `steady`; the deadline is only a safety net, and running out of it is reported, not ignored.
- Decide what an element can do from the one role map and from what the element reports (settable attributes, its actions), then read the result back. No lists of role, app or browser names inside a tool.
- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/): `feat`, `fix`, `perf`, `refactor`, `test` or `docs`, with a subject of at most 72 characters.
- Report security problems privately, as `SECURITY.md` says.
