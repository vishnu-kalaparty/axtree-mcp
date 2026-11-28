"""ax_show: ring an element on screen. Registered only when ax_act is absent (read-only mode);
otherwise show is an action of ax_act."""

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

from axtree_mcp import replies
from axtree_mcp.backends.base import App
from axtree_mcp.core.outline import label_of
from axtree_mcp.core.refs import RefError
from axtree_mcp.state import State


def register(mcp: MCPServer, st: State) -> None:
    @mcp.tool(
        name="ax_show",
        annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
        structured_output=False,
    )
    def ax_show(ref: str) -> str:
        """Ring an element on screen for about 3 seconds, to point the user at it. It sends no
        input and changes nothing. Use it to hand a step to the user: say what to do."""
        try:
            found = st.refs.resolve(ref)
        except RefError:
            picked = st.pick(None)
            return replies.unknown(ref, picked.name if isinstance(picked, App) else None)
        app = st.app(found.pid)
        if app is None:
            return f"{ref} belongs to an app that is no longer running. Call ax_read first."
        if why := st.policy.block(app, acting=False):
            return replies.refused(why)
        live = st.backend.alive(found.key)
        if live is None:
            return replies.gone(st.refs.label(ref), ref)
        if live.frame is None:
            return replies.not_sent("the element has no position to ring")
        said = replies.RINGED if st.ring(live.frame) else replies.NOT_RINGED
        return f"{replies.done(f'show {label_of(live)}')} {said}"
