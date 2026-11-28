"""ax_open: an app by name, or an address."""

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.types import InputRequiredResult, ToolAnnotations

from axtree_mcp import replies
from axtree_mcp.asks import Question, gate, load_resume
from axtree_mcp.backends.base import App, Status
from axtree_mcp.core import links
from axtree_mcp.state import State


def register(mcp: MCPServer, st: State) -> None:
    @mcp.tool(
        name="ax_open",
        annotations=ToolAnnotations(read_only_hint=False, open_world_hint=True),
        structured_output=False,
    )
    async def ax_open(ctx: Context, target: str) -> str | InputRequiredResult:
        """Open an app by name, or a web address, then read it. An address that carries a query
        or fragment, has a long or encoded path, leaves for another site, or points at this
        computer or a private network asks the user first, showing the full address. The reply is
        the first outline of what opened."""
        address = "://" in target
        if address and target.split(":", 1)[0].lower() not in ("http", "https"):
            return replies.not_sent("only http and https addresses can be opened")
        reason = links.risk(target, None) if address else None
        if reason and st.policy.confirm != "none":
            q = Question(f"Open {target}", None, "", reason, grantable=False, label=target)
            resume = load_resume(ctx)
            verdict = await gate(ctx, st, q, resume, {}, [target], lambda: None)
            if isinstance(verdict, InputRequiredResult | str):
                return verdict
        if not address:  # a bare name, found among the apps, and allowed, before anything launches
            if "/" in target or "\\" in target or ".." in target:
                return replies.not_sent("only the bare name of an app can be opened")
            found = st.backend.find_app(target)
            if found is None:
                return replies.not_sent(f"no app called {target} was found")
            if why := st.policy.block(found, acting=False):
                return replies.refused(why)
        out = st.backend.open(target)
        if out.status is Status.NOT_SENT:
            return replies.not_sent(out.detail)
        st.sleep(0.5)  # the app that opens it takes a moment to come to the front
        say = replies.done(f"opened {target}")
        opened = st.pick(None if address else target)
        if isinstance(opened, App) and st.policy.block(opened, acting=False) is None:
            return f"{say}\n{st.view(opened, 'outline')}"
        return say
