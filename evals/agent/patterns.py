"""Patterns in a trial's transcript that point at unclear tool text rather than at the task: the
signs Anthropic's "Writing effective tools for agents" (2025-09) says to read transcripts for
(redundant calls, errors, an agent fighting a tool). A pure function, tested in the small tier."""

NOTHING = ("1. Refused", "1. Not sent", "Refused", "Not sent")


def misuse(trace: list[dict]) -> dict[str, int]:
    """Counts per pattern; each trace entry is a tool call with its turn, input, reply and error."""
    acts = [t for t in trace if t["tool"] == "ax_act"]
    act_turns = {t["turn"] for t in acts}
    refused = [t for t in acts if t["reply"].startswith(NOTHING)]

    def key(t: dict) -> tuple:
        return t["input"].get("ref"), t["input"].get("action")

    return {
        "one step at a time": sum("steps" not in t["input"] for t in acts) if len(acts) > 1 else 0,
        "read again after acting": sum(
            t["tool"] == "ax_read" and t["turn"] - 1 in act_turns for t in trace
        ),
        "pictures": sum(t["tool"] == "ax_capture" for t in trace),
        "refused or not sent": len(refused),
        "retried a refusal": sum(
            key(t) in {key(r) for r in refused if r["turn"] < t["turn"]} for t in acts
        ),
        "tool errors": sum(t["error"] for t in trace),
    }
