# screen-mcp

An MCP server that lets AI agents read and use desktop apps through the
accessibility tree, with safety rules the model cannot skip.

This project is early and not usable yet. So far it holds the pure-Python core
(how a window becomes text, and the rules that rate labels, keys and links), an
in-memory fake screen for tests, and unit tests. There is no MCP layer and no
operating-system backend yet.

Run the tests with [uv](https://docs.astral.sh/uv/):

    uv run pytest -q

Checks: `uv run ruff check`, `uv run ruff format --check`, `uv run pyright`.

Licensed under the MIT License.
