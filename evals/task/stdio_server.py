"""The command line served over stdio, as an MCP client starts it, with the app list pinned to the
test fixture (an accessory app, which the app list otherwise leaves out).

    python -m evals.task.stdio_server PID"""

import sys

from axtree_mcp.backends.base import App
from axtree_mcp.backends.macos import MacBackend
from axtree_mcp.cli import main


class FixtureOnly(MacBackend):
    def __init__(self, pid: int) -> None:
        super().__init__()
        self.app = App(pid, "Fixture", "test.fixture", 1.0)

    def apps(self) -> list[App]:
        return [self.app]

    def front_app(self) -> App | None:
        return self.app

    def host_app(self) -> App | None:
        return None


if __name__ == "__main__":
    sys.exit(main([], FixtureOnly(int(sys.argv[1]))))
