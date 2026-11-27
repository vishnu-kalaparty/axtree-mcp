"""screen_open: an app by name, or an address."""

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.types import InputRequiredResult, ToolAnnotations

from screen_mcp import replies
from screen_mcp.asks import Question, gate, load_resume
from screen_mcp.backends.base import App, Status
from screen_mcp.core import links
from screen_mcp.state import State


def register(mcp: MCPServer, st: State) -> None:
    @mcp.tool(
        name="screen_open",
        annotations=ToolAnnotations(read_only_hint=False, open_world_hint=True),
        structured_output=False,
    )
    async def screen_open(ctx: Context, target: str) -> str | InputRequiredResult:
        """Open an app by name, or a web address, then read it. An address that carries a query
        or fragment, has a long or encoded path, leaves for another site, or points at this
        computer or a private network asks the user first, showing the full address. The reply is
        the first outline of what opened."""
        address = "://" in target
        reason = links.risk(target, None) if address else None
        if reason and st.policy.confirm != "none":
            q = Question(f"Open {target}", None, "", reason, grantable=False, label=target)
            resume = load_resume(ctx)
            verdict = await gate(ctx, st, q, resume, {}, [target], lambda: None)
            if isinstance(verdict, InputRequiredResult | str):
                return verdict
        out = st.backend.open(target)
        if out.status is Status.NOT_SENT:
            return replies.not_sent(out.detail)
        say = replies.done(f"opened {target}")
        opened = st.pick(None if address else target)
        if isinstance(opened, App) and st.policy.block(opened, acting=False) is None:
            return f"{say}\n{st.view(opened, 'outline')}"
        return say
