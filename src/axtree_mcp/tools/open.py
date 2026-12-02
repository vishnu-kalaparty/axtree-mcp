"""ax_open: an app by name, or an address."""

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.types import InputRequiredResult, ToolAnnotations

from axtree_mcp import replies
from axtree_mcp.asks import Question, Stop, gate, load_resume
from axtree_mcp.backends.base import App, Status
from axtree_mcp.core import links
from axtree_mcp.core.settle import until
from axtree_mcp.core.text import is_bare_name
from axtree_mcp.state import State


def register(mcp: MCPServer, st: State) -> None:
    @mcp.tool(
        name="ax_open",
        annotations=ToolAnnotations(read_only_hint=False, open_world_hint=True),
        structured_output=False,
    )
    async def ax_open(ctx: Context, target: str, web: bool = False) -> str | InputRequiredResult:
        """Open an app by name, or a web address, then read it. An address that carries a query
        or fragment, has a long or encoded path, leaves for another site, or points at this
        computer or a private network asks the user first, showing the full address. An address
        whose site has an installed app of that name (slack.com, Slack) is opened with the app;
        web opens the site in the browser instead. The reply is the first outline of what
        opened."""
        address = "://" in target
        if address and target.split(":", 1)[0].lower() not in ("http", "https"):
            return replies.not_sent("only http and https addresses can be opened")
        name = links.site_name(target) if address and not web else None
        app = st.backend.find_app(name) if name else None
        if app and st.backend.is_browser(app):
            app = None
        if app and (why := st.policy.block(app, acting=False)):
            return replies.web_hint(why)
        reason = links.risk(target, None) if address else None
        if reason and st.policy.confirm != "none":
            q = Question(
                "Open this address", None, "", reason, grantable=False, label=target, address=target
            )
            verdict = await gate(ctx, st, q, load_resume(ctx), {}, [target], lambda: None)
            if isinstance(verdict, InputRequiredResult):
                return verdict
            if isinstance(verdict, Stop):
                return verdict.reply
        if not address:  # a bare name, found among the apps, and allowed, before anything launches
            if not is_bare_name(target):
                return replies.not_sent("only the bare name of an app can be opened")
            app = st.backend.find_app(target)
            if app is None:
                return replies.not_sent(f"no app called {target} was found")
            if why := st.policy.block(app, acting=False):
                return replies.refused(why)
        out = st.backend.open(target, app if address else None)
        if out.status is Status.NOT_SENT:
            return replies.not_sent(out.detail)

        def arrived() -> bool:  # the app, or for an address the browser, has come forward
            front = st.backend.front_app()
            return bool(front) and (front.name == app.name if app else st.backend.is_browser(front))

        until(arrived, 3.0, 0.1, sleep=st.sleep)  # if it never does, the read says what is
        say = replies.done(f"opened {target}") + (
            f" {replies.used_app(app.name)}" if app and address else ""
        )
        opened = st.pick(app.name if app else None)
        if isinstance(opened, App) and st.policy.block(opened, acting=False) is None:
            return f"{say}\n{st.view(opened, 'outline')}"
        return say
