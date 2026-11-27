"""screen_capture: one window as an image. A last resort, and the user is asked each time."""

from mcp.server import MCPServer
from mcp.server.mcpserver import Context, Image
from mcp.types import InputRequiredResult, ToolAnnotations

from screen_mcp import replies
from screen_mcp.asks import Question, gate, load_resume
from screen_mcp.state import State


def register(mcp: MCPServer, st: State) -> None:
    @mcp.tool(
        name="screen_capture",
        annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
        structured_output=False,
    )
    async def screen_capture(
        ctx: Context, app: str | None = None
    ) -> Image | str | InputRequiredResult:
        """A picture of one app window, for a canvas, a chart, a picture, or a window that
        screen_read could not read. It costs the most and shows everything in the window, so the
        user is asked each time. Use screen_read first."""
        resume = load_resume(ctx)
        # on the retry the host app may be in front: the app asked about is in the request state
        target = (resume and st.app(resume.data["pid"])) or st.pick(app)
        if isinstance(target, str):
            return target
        if st.policy.is_private(target):
            return f"{target.name} is a private app: it is not captured."
        if why := st.policy.block(target, acting=False):
            return replies.refused(why)
        if st.policy.confirm != "none":
            q = Question(
                "Take a picture", target, st.title(target),
                "a picture shows everything in the window, including what cannot be read as text",
                grantable=False, label="Capture",
            )  # fmt: skip
            verdict = await gate(
                ctx, st, q, resume, {"pid": target.pid}, [target.pid], lambda: None
            )
            if isinstance(verdict, InputRequiredResult | str):
                return verdict
        return Image(data=st.backend.capture(target.pid), format="png")
