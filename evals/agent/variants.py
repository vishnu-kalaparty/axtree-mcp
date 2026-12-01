"""Changes to the text the model sees (server instructions and tool descriptions), tried in the loop
before any goes into the server. Each takes (instructions, tools) and returns them changed; a change
that wins on both splits is then made in src/axtree_mcp, and baseline is that new text."""

BATCH = (
    " When you already know several steps, such as the fields of a form, send them all as steps "
    "in one call."
)
WORKFLOW = (
    "\n\nWork this way: read the window once (outline to act, find for one thing you know), then "
    "act, and trust the changed lines each action's reply ends with instead of reading again. "
    "When a reply says something is left to the user, stop and tell the user what to do."
)


def baseline(instructions: str, tools: list[dict]) -> tuple[str, list[dict]]:
    return instructions, tools


def batch(instructions: str, tools: list[dict]) -> tuple[str, list[dict]]:
    """ax_act says when to batch, not only that it can."""
    changed = [t | {"description": t["description"] + BATCH} if t["name"] == "ax_act" else t
               for t in tools]  # fmt: skip
    return instructions, changed


def workflow(instructions: str, tools: list[dict]) -> tuple[str, list[dict]]:
    """The instructions give the order of work, and what to do when a step is left to the user."""
    return instructions + WORKFLOW, tools


VARIANTS = {"baseline": baseline, "batch": batch, "workflow": workflow}
