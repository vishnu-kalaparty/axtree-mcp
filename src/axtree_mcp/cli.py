"""The command line: serve over stdio, or `doctor` to check the set-up."""

import argparse
import sys
from collections.abc import Callable

from axtree_mcp import replies
from axtree_mcp.backends.base import Backend
from axtree_mcp.policy import Policy


def _names(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def parse(argv: list[str]) -> tuple[str, Policy]:
    p = argparse.ArgumentParser(prog="axtree-mcp", description="Read and use desktop apps.")
    p.add_argument(
        "command",
        nargs="?",
        choices=["serve", "doctor"],
        default="serve",
        help="serve over standard input and output (default), or check the set-up",
    )
    p.add_argument(
        "--read-only",
        action="store_true",
        help="register only ax_read, ax_capture and ax_show: no tool that acts",
    )
    p.add_argument(
        "--confirm",
        choices=["risky", "all", "none"],
        default="risky",
        help="when to ask the user: risky (default), before every action, or never",
    )
    p.add_argument(
        "--apps", default="", help="only these apps, by name or bundle id, comma separated"
    )
    p.add_argument(
        "--private",
        action="append",
        default=[],
        help="more private apps, by name or bundle id; may be repeated",
    )
    p.add_argument(
        "--allow-terminals",
        action="store_true",
        help="allow acting in apps that run code: terminals, script tools, editors with a terminal",
    )
    p.add_argument("--no-capture", action="store_true", help="do not register ax_capture")
    p.add_argument(
        "--no-browser-wake",
        action="store_true",
        help="never turn on accessibility in a browser or Electron app",
    )
    p.add_argument(
        "--quiet-when-running", default="", metavar="BUNDLE_ID",
        help="while this app runs, the app that launched the server comes forward 20 seconds "
        "after a question starts",
    )  # fmt: skip
    a = p.parse_args(argv)
    policy = Policy(
        read_only=a.read_only,
        confirm=a.confirm,
        apps=frozenset(_names(a.apps)),
        private=frozenset(n for v in a.private for n in _names(v)),
        allow_terminals=a.allow_terminals,
        no_capture=a.no_capture,
        no_browser_wake=a.no_browser_wake,
        quiet_when_running=a.quiet_when_running,
    )
    return a.command, policy


def load_backend(policy: Policy | None = None) -> Backend | None:
    """The backend for this system, or None. Each system's backend is imported only here."""
    if sys.platform == "darwin":
        try:
            from axtree_mcp.backends.macos import MacBackend
        except ImportError:  # the system packages are not installed
            return None
        return MacBackend(wake=not (policy and policy.no_browser_wake))
    return None


def doctor(backend: Backend | None, say: Callable[[str], None] = print) -> int:
    if backend is None:
        say(f"There is no backend for this system ({sys.platform}) yet.")
        return 1
    granted = backend.permission()
    say(
        "Accessibility permission: granted."
        if granted
        else "Accessibility permission: not granted."
    )
    host = backend.host_app()
    if host:
        say(f"Accessibility belongs to the app that launched this server: {host.name}.")
    else:
        found = ", ".join(dict.fromkeys(getattr(backend, "parents", list)())) or "none found"
        say(
            "Accessibility belongs to the app that started this session. None of this "
            f"process's parents is a regular app ({found}), so it cannot be named here."
        )
    return 0 if granted else 1


def main(argv: list[str] | None = None, backend: Backend | None = None) -> int:
    command, policy = parse(sys.argv[1:] if argv is None else argv)
    backend = backend or load_backend(policy)
    if command == "doctor":
        return doctor(backend)
    if backend is None:
        print(f"axtree-mcp has no backend for this system ({sys.platform}) yet.", file=sys.stderr)
        return 1
    from axtree_mcp.server import build

    if not backend.permission():  # say it once, on stderr: stdout belongs to the protocol
        host = backend.host_app()
        print(replies.no_grant(host.name if host else None), file=sys.stderr)
    build(backend, policy).run()
    return 0
