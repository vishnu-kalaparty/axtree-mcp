"""ax_capture: one window as an image. A last resort, and the user is asked each time."""

from mcp.server import MCPServer
from mcp.server.mcpserver import Context, Image
from mcp.types import InputRequiredResult, ToolAnnotations

from axtree_mcp import replies
from axtree_mcp.asks import Question, Stop, gate, load_resume
from axtree_mcp.backends.base import NotAvailable
from axtree_mcp.state import State


def register(mcp: MCPServer, st: State) -> None:
    @mcp.tool(
        name="ax_capture",
        annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
        structured_output=False,
    )
    async def ax_capture(ctx: Context, app: str | None = None) -> Image | str | InputRequiredResult:
        """A picture of one app window, for a canvas, a chart, a picture, or a window that
        ax_read could not read. It costs the most and shows everything in the window, so the
        user is asked each time. Use ax_read first."""
        resume = load_resume(ctx)

        def stop(reply: str) -> str:  # the retry ends before its answer is used: close the question
            if resume:
                st.drop(resume.data["tok"])
            return reply

        # on the retry the host app may be in front: the app asked about is in the request state
        if resume:  # the app asked about, and only that app
            target = st.app(resume.data["pid"])
            if target is None or target.started != resume.data.get("started"):
                return stop(replies.GONE)
        else:
            target = st.pick(app)
        if isinstance(target, str):
            return stop(target)
        if st.policy.is_private(target):
            return stop(f"{target.name} is a private app: it is not captured.")
        if why := st.policy.block(target, acting=False):
            return stop(replies.refused(why))
        if st.policy.confirm != "none":
            q = Question(
                "Take a picture", target, st.title(target),
                "a picture shows everything in the window, including what cannot be read as text",
                grantable=False, label="Capture",
            )  # fmt: skip
            verdict = await gate(
                ctx,
                st,
                q,
                resume,
                {"pid": target.pid, "started": target.started},
                [target.pid],
                lambda: None,
            )
            if isinstance(verdict, InputRequiredResult):
                return verdict
            if isinstance(verdict, Stop):
                return verdict.reply
        try:
            return Image(data=st.backend.capture(target.pid, st.title(target)), format="png")
        except NotAvailable as why:
            return str(why) or "Capture is not available on this system. Use ax_read."
