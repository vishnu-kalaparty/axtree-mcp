"""The command line served over stdio, as an MCP client starts it, with the app list pinned to one
process: the test fixture (an accessory app, which the app list otherwise leaves out) or a browser
the eval started on its own profile.

    python -m evals.task.stdio_server PID [NAME BUNDLE_ID]"""

import sys

from axtree_mcp.backends.base import App
from axtree_mcp.backends.macos import MacBackend
from axtree_mcp.cli import main


class PinnedApp(MacBackend):
    def __init__(self, pid: int, name: str = "Fixture", bundle: str = "test.fixture") -> None:
        super().__init__()
        self.app = App(pid, name, bundle, 1.0)

    def apps(self) -> list[App]:
        return [self.app]

    def front_app(self) -> App | None:
        return self.app

    def host_app(self) -> App | None:
        return None


if __name__ == "__main__":
    pid, *rest = sys.argv[1:]
    sys.exit(main([], PinnedApp(int(pid), *rest)))
