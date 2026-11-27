# axtree-mcp

An MCP server that lets AI agents read and use desktop apps through the
accessibility tree, with safety rules the model cannot skip.

This project is early. It has the pure-Python core (how a window becomes text,
and the rules that rate labels, keys and links), the MCP tools `ax_read`,
`ax_act`, `ax_key`, `ax_capture` and `ax_open`, and a macOS backend that reads
and acts. Capture, opening apps and addresses, menus and selections are not
available on macOS yet.

Run the tests with [uv](https://docs.astral.sh/uv/):

    uv run pytest -q

The macOS tests start a small window of their own and are skipped without the
Accessibility permission. Set `AXTREE_FOCUS_TESTS=1` to add the tests that need
that window in front. `AXTREE_BROWSER_TESTS=1` starts a separate Brave or Chrome
instance with a throwaway profile for the Chromium checks.

Checks: `uv run ruff check`, `uv run ruff format --check`, `uv run pyright`.

Licensed under the MIT License.
