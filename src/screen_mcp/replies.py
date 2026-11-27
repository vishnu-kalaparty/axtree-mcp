"""The words of every reply, in one place: each outcome starts with one of OUTCOMES."""

from screen_mcp.core.safety import MONEY_REFUSAL

OUTCOMES = ("Done", "Not sent", "May have been sent", "Refused", "Not done")

DECLINED = "Not done: the user declined."
CHANGED = "Not done: the control changed while the user was deciding. Read again."
REPLAYED = "Not done: this question was already answered or is from an earlier run. Read again."
CHANGED_REQUEST = "Not done: the request changed after the question. Ask again."
UNCHANGED = "unchanged"


def done(what: str) -> str:
    return f"Done: {what}."


def not_sent(detail: str) -> str:
    return f"Not sent: {detail.rstrip('.')}."


def maybe_sent(what: str) -> str:
    return f"May have been sent: {what}. Read again before any retry."


def refused_money(label: str) -> str:
    return f"Refused: “{label}” moves money. {MONEY_REFUSAL} Tell them where the button is."


def refused(why: str) -> str:
    return f"Refused: {why}."


def no_channel(label: str) -> str:
    return (
        f"Not done: “{label}” needs the user's confirmation and this client cannot "
        "show the question. Ask them to press it."
    )


def unknown(name: str, app: str | None) -> str:
    where = f"in the reads of {app}" if app else "yet"
    return f"No element {name} {where}. Call screen_read first."


def gone(label: str, name: str) -> str:
    return f"{name} ({label}) is gone. Call screen_read again."


def unresponsive(app: str) -> str:
    return f"{app} is not answering. Try again, or ask the user."
