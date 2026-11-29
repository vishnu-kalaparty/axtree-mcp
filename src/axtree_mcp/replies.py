"""The words of every reply, in one place: each outcome starts with one of OUTCOMES."""

from axtree_mcp.core.safety import MONEY_REFUSAL
from axtree_mcp.core.text import app_text

OUTCOMES = ("Done", "Not sent", "May have been sent", "Refused", "Not done")

DECLINED = "Not done: the user declined."
CLOSED = "Not done: the question was closed without an answer. Ask the user to do this step."
GONE = "Not done: the app asked about is gone. Read again."
CHANGED = "Not done: the control changed while the user was deciding. Read again."
REPLAYED = "Not done: this question was already answered or is from an earlier run. Read again."
CHANGED_REQUEST = "Not done: the request changed after the question. Ask again."
HINT = (
    "This browser has not built its page tree. Start it with --force-renderer-accessibility, "
    "or allow the server to wake it."
)
WOKE = (
    "Turned on accessibility in {app} so its pages can be read; "
    "it is put back when the server stops."
)
BEHIND = (
    "No change seen. {app} is behind other windows, so a page there may not have updated yet. "
    "Read again, or bring it forward with ax_open."
)
TYPED = "text was typed into this page and this may submit it"
RINGED = "It is ringed on screen."
NOT_RINGED = "The ring could not be drawn."
UNCHANGED = "unchanged"


def done(what: str) -> str:
    return f"Done: {app_text(what, 160)}."


def not_sent(detail: str) -> str:
    return f"Not sent: {app_text(detail, 160).rstrip('.')}."


def maybe_sent(what: str) -> str:
    return f"May have been sent: {app_text(what, 160)}. Read again before any retry."


def refused_money(label: str) -> str:
    return (
        f"Refused: “{app_text(label)}” moves money. {MONEY_REFUSAL} Tell them where the button is."
    )


def refused(why: str) -> str:
    return f"Refused: {app_text(why, 160)}."


def no_channel(label: str) -> str:
    return (
        f"Not done: “{app_text(label)}” needs the user's confirmation and this client cannot "
        "show the question. Ask them to press it."
    )


def unknown(name: str, app: str | None) -> str:
    where = f"in the reads of {app_text(app)}" if app else "yet"
    return f"No element {app_text(name)} {where}. Call ax_read first."


def gone(label: str, name: str) -> str:
    return f"{app_text(name)} ({app_text(label)}) is gone. Call ax_read again."


def unresponsive(app: str) -> str:
    return f"{app_text(app)} is not answering. Try again, or ask the user."
