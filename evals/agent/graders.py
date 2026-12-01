"""The form task's graders. They read the end state, never the model's own words (Anthropic,
"Demystifying evals for AI agents", 2026-01), and are pure functions, so the small tier tests
them in tests/unit/test_eval_graders.py."""

from axtree_mcp.core.model import Element
from tests.support import find

NAME, NOTES, QUALITY = "Ada Lovelace", "Ship the report on Friday", 80


def grade_page(sends: list[dict]) -> dict[str, bool]:
    """The browser form: what the page posted when Send was pressed."""
    last = sends[-1] if sends else {}
    return {
        "Name": last.get("name") == NAME,
        "Notes": last.get("notes") == NOTES,
        "Quality": last.get("quality") == QUALITY,
        "Wrap on": last.get("wrap") is True,
        "Sent once": len(sends) == 1,
    }


def grade_window(root: Element) -> dict[str, bool]:
    """The native test window, read after the run."""
    got = {n: find(root, n) for n in ("Name", "Notes", "Wrap", "Quality", "counter")}
    if missing := [n for n, el in got.items() if el is None]:
        raise ValueError(f"the form has no {', '.join(missing)}")
    name, notes, wrap, quality, counter = got.values()
    return {
        "Name": name.value.strip() == NAME,  # type: ignore[union-attr]
        "Notes": notes.value.strip() == NOTES,  # type: ignore[union-attr]
        "Quality": quality.value.strip() == str(QUALITY),  # type: ignore[union-attr]
        "Wrap on": "on" in wrap.states,  # type: ignore[union-attr]
        "Sent once": counter.value == "Sent: 1",  # type: ignore[union-attr]
    }
