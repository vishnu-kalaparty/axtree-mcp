# The accessibility tree

## What it is

An app that supports accessibility describes its window to the system as a tree. Each node is an element with a role (button, field, link, heading), a name, sometimes a value, some states (on, off, selected, disabled, focused), a position, and a list of actions it can perform. Screen readers use this tree. axtree-mcp reads the same tree and turns it into text for a model.

The text is smaller than a picture of the window and carries the names of controls, which a picture does not. Acting through the tree sends an action to the element itself, so a press needs no pointer and does not depend on where the window is.

## Where it comes from on macOS

The macOS backend uses the Accessibility API through PyObjC (`ApplicationServices`, `Cocoa` and `Quartz`). It asks for the window of an app, walks the elements below it, and maps the system's roles onto the fixed list in `src/axtree_mcp/core/roles.py`.

The API works only for a process the user has allowed. The permission is in System Settings, under Privacy & Security, Accessibility. It belongs to the app that launched the server, such as a terminal or an editor. Anything that app starts can use it. `axtree-mcp doctor` says whether it is granted and which app holds it.

A picture of a window needs a second permission, Screen Recording, which also belongs to the launching app.

## What a read gives and leaves out

- The whole window is read, then written as lines. Elements outside the visible window are left out, and the reply counts them. `find` searches them anyway.
- A read stops at its limits for time and size, and the reply says how many elements it did not read.
- A table shows only the rows that are on screen. The reply counts the rest.
- A dialog or sheet is read alone, and the reply says that the window behind it is not read. A pop-up or context menu that is open is read alone too, and the read starts with a line that says so.
- An app that does not answer in time gives an error. It never reads as an empty window.

## What it cannot see

| Case | What happens | What to do |
|---|---|---|
| A canvas, a chart, a game, a drawing | The app draws pixels and says little or nothing about them in the tree | Use `ax_capture`, which asks the user |
| An app that exposes nothing, or very little | The outline has few or no lines | Use `ax_capture`, or the menu with `ax_read` mode `menu` |
| A password, card number or code field | The value is never read, by design | The user types it |
| A private app | Its name only, by design | None |
| A page behind other windows | The tree may not update | Bring the app forward, or ask the user |

## Chromium and Electron

Chromium browsers and Electron apps build the tree for a page only when a screen reader seems to be present. Until then a window shows the browser's own controls and no page.

The server handles this in three steps:

1. It reads the window. The read also sets `AXManualAccessibility`, which Electron honours.
2. If no page appears within half a second, it turns on `AXEnhancedUserInterface` for that app and waits up to four seconds.
3. When the server stops, it puts the old value back, including when it stops on a signal. An app that already had the setting on is left on.

The reply says when the server turned it on. `--no-browser-wake` skips this, and the read then ends with a hint to start the browser with `--force-renderer-accessibility`.

Two more facts about browsers:

- A browser answers the first hit-test at a point coarsely, with a group in place of the element, and the next one precisely. The check before a ring or a click therefore asks up to three times, 0.15 seconds apart, and answers no at once when the point belongs to another app.
- A page in a window that is behind other windows may not update its tree. When an action shows no change in such an app, the reply says the app is behind other windows.
- Keys sent to a browser page arrive only when the browser is in front, so typing and keys bring it forward first. The server asks the app itself whether it is in front, because the system's list of the front app can be stale in a process with no run loop.

The tests check a Chromium page in a separate browser instance with a throwaway profile (`tests/browser`, behind `AXTREE_BROWSER_TESTS`). The token measurements in `evals/` use a WebKit window, not Chromium.
