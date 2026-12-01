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
RING_HIDDEN = "It is behind other windows."


def not_shown(label: str) -> str:
    return f"Not shown: {app_text(label, 80)} is not visible on screen."


READ_FAILED = "The result could not be read. Read again before any retry."
NO_STEPS = "Give ref and action, or steps."
NEWLINE_PLAIN = (
    "Not done: a newline can only be typed into a multi-line field. "
    "Use ax_key for Return, which goes through the key rules."
)
NEWLINE_COMPOSER = (
    "Not done: Return may send what is typed in this field, so no newline is typed. "
    "Use ax_key for Return, which asks."
)


def unchanged(app: str, title: str) -> str:
    return (
        f"unchanged: {app_text(app)}, {app_text(title)}" if title else f"unchanged: {app_text(app)}"
    )


def not_running(name: str) -> str:
    return f"{app_text(name)} belongs to an app that is no longer running. Call ax_read first."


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


def used_app(name: str) -> str:
    return f"The installed app {app_text(name)} was used; pass web to open the site in the browser."


def web_hint(why: str) -> str:
    return f"{refused(why)} Pass web to open the site in the browser."


def no_grant(host: str | None) -> str:
    who = app_text(host) if host else "the app that started this server"
    return (
        f"Accessibility is off for {who}. It lets this server read windows and press controls "
        "in other apps. Turn it on in System Settings, Privacy & Security, Accessibility, "
        "then restart the server."
    )
