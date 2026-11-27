"""Short names (e1, e2 ...) for the elements in a read, so the model can say "press e12"."""

from collections.abc import Hashable
from typing import NamedTuple

from axtree_mcp.core.text import sanitize


class RefError(Exception):
    """A name cannot be used. The message says what to do next."""


class Ref(NamedTuple):
    key: Hashable
    pid: int  # the app it belongs to


class RefTable:
    """A name belongs to one element for the whole run. The counter never resets, so a name can
    never come back on another element: a control drawn anew gets a new name."""

    def __init__(self) -> None:
        self._names: dict[Hashable, str] = {}
        self._refs: dict[str, Ref] = {}
        self._labels: dict[str, str] = {}
        self._pid = 0

    def begin(self, pid: int) -> None:
        """Start a read of this app. Names stay usable across reads and apps: only the backend
        can say an element is gone."""
        self._pid = pid

    def name(self, key: Hashable, kind: str, label: str) -> str:
        if key not in self._names:
            self._names[key] = f"e{len(self._names) + 1}"
            self._refs[self._names[key]] = Ref(key, self._pid)
        name = self._names[key]
        self._labels[name] = f"{kind} \u201c{sanitize(label)[:60]}\u201d"
        return name

    def resolve(self, name: str) -> Ref:
        if name not in self._refs:
            raise RefError(f"No element {name} has been read.")
        return self._refs[name]

    def label(self, name: str) -> str:
        """The element's kind and label as last read, for a question or a refusal."""
        return self._labels.get(name, "")
