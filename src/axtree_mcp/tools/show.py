"""ax_show: ring an element on screen. Registered only when ax_act is absent (read-only mode);
otherwise show is an action of ax_act."""

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

from axtree_mcp import replies
from axtree_mcp.core.outline import label_of
from axtree_mcp.state import State


def register(mcp: MCPServer, st: State) -> None:
    @mcp.tool(
        name="ax_show",
        annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
        structured_output=False,
    )
    async def ax_show(ref: str) -> str:
        """Ring an element on screen for about 3 seconds, to point the user at it. It sends no
        input and changes nothing. Use it to hand a step to the user: say what to do."""
        got = st.target(ref)
        if isinstance(got, str):
            return got
        found, app = got
        if why := st.policy.block(app, acting=False):
            return replies.refused(why)
        live = st.backend.alive(found.key)
        if live is None:
            return replies.gone(st.refs.label(ref), ref)
        if live.frame is None:
            return replies.not_sent("the element has no position to ring")
        match st.ring(live, app, bring=True):
            case "behind":
                return replies.not_shown(label_of(live))
            case "ringed":
                said = replies.RINGED
            case _:
                said = replies.NOT_RINGED
        return f"{replies.done(f'show {label_of(live)}')} {said}"
