"""The switches as one value, and the two small tables of apps the rules know about."""

from dataclasses import dataclass
from typing import Literal

from axtree_mcp.backends.base import App

# Apps that hold secrets: they give their name and nothing else. Bundle ids.
PRIVATE_APPS = frozenset(
    {
        "com.apple.keychainaccess",
        "com.apple.passwords",
        "com.1password.1password",
        "com.agilebits.onepassword7",
        "com.bitwarden.desktop",
        "org.keepassxc.keepassxc",
        "com.lastpass.lastpass",
        "com.dashlane.dashlanephonefinal",
        "me.proton.pass.electron",
        "in.sinew.enpass-desktop",
        "com.nordsec.nordpass",
        "com.keepersecurity.keeper",
        "com.callpod.keepermac.lite",
        "com.markmcguill.strongbox",
        "com.markmcguill.strongbox.mac",
        "com.authy.authy-desktop",
        "com.twilio.authy",
        "com.yubico.authenticator",
        "com.bitwarden.authenticator",
        "com.2fas.2fas",
    }
)
# Apps that run code: a shell, a script or automation tool, an editor with a terminal built in.
# Acting in them can run anything, so it is off unless --allow-terminals. Bundle ids, lower case.
CODE_APPS = frozenset(
    {
        "com.apple.terminal",
        "com.googlecode.iterm2",
        "dev.warp.warp-stable",
        "net.kovidgoyal.kitty",
        "org.alacritty",
        "com.mitchellh.ghostty",
        "com.github.wez.wezterm",
        "co.zeit.hyper",
        "org.tabby",
        "com.termius-dmg.mac",
        "com.apple.scripteditor2",
        "com.apple.automator",
        "com.apple.shortcuts",
        "com.microsoft.vscode",
        "com.microsoft.vscodeinsiders",
        "com.vscodium",
        "com.todesktop.230313mzl4w4u92",
        "com.exafunction.windsurf",
        "dev.zed.zed",
        "dev.zed.zed-preview",
        "com.apple.dt.xcode",
    }
)
CODE_PREFIXES = ("com.jetbrains.",)  # every JetBrains IDE

Confirm = Literal["risky", "all", "none"]


def _ids(app: App) -> set[str]:
    return {app.bundle_id.lower(), app.name.lower()} - {""}


@dataclass(frozen=True)
class Policy:
    read_only: bool = False
    confirm: Confirm = "risky"
    apps: frozenset[str] = frozenset()  # empty: every app that is not private
    private: frozenset[str] = frozenset()  # added to PRIVATE_APPS, by bundle id or name
    allow_terminals: bool = False
    no_capture: bool = False
    no_browser_wake: bool = False  # never turn on accessibility in a browser
    quiet_when_running: str = ""  # a bundle id: while it runs, the host comes forward late

    def is_private(self, app: App) -> bool:
        return bool(_ids(app) & (PRIVATE_APPS | {p.lower() for p in self.private}))

    @staticmethod
    def runs_code(app: App) -> bool:
        bundle = app.bundle_id.lower()
        return bundle in CODE_APPS or bundle.startswith(CODE_PREFIXES)

    def block(self, app: App, acting: bool) -> str | None:
        """Why the app may not be used, or None."""
        if self.apps and not _ids(app) & {a.lower() for a in self.apps}:
            return f"{app.name} is not in the allowed apps"
        if self.is_private(app):
            return f"{app.name} is a private app"
        if acting and not self.allow_terminals and self.runs_code(app):
            return f"{app.name} runs code, and acting in apps that run code is switched off"
        return None
