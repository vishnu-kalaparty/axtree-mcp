# pyright: reportAttributeAccessIssue=false
"""Whether this process may use the Accessibility API. Asking never shows a prompt."""

from ApplicationServices import AXIsProcessTrusted


def granted() -> bool:
    return bool(AXIsProcessTrusted())
