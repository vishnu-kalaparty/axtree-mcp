"""One element of a window as plain data. No system types."""

from collections.abc import Hashable
from dataclasses import dataclass, field

from axtree_mcp.core.roles import Role

Frame = tuple[float, float, float, float]  # x, y, width, height

# States an element may carry: on, off, mixed, selected, expanded, disabled, focused, secure.


@dataclass(slots=True)
class Element:
    role: Role
    name: str = ""
    value: str = ""
    states: frozenset[str] = frozenset()
    frame: Frame | None = None
    actions: tuple[str, ...] = ()
    children: list["Element"] = field(default_factory=list)
    key: Hashable | None = None  # the backend's identity for it; None when it cannot be addressed
    landmark: str = ""  # "", navigation, footer or complementary
    selectable: bool = False  # a list option that a press picks
    texts: tuple[str, ...] = ()  # every other text it exposes: tooltip, description, inner text
    context: str = ""  # the text of the dialog, sheet or alert around it; "" outside one
