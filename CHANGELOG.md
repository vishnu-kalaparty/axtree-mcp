# Changelog

All notable changes are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Fixed

- A Chromium page's slider is set by stepping it; it was focused and typed into, and the keys reached the field that still had focus.
- A Chromium page's number field and date parts read as fields, so they take typing and a set value.
- In a page, a set value types only into fields: a checkbox, button or list is refused, since keys aimed at one landed in the field that had focus.
- A number field that reads back a number is reported done.
- The thread that listens to an app's change notices ends when the app quits; one was left running for every app used.
- A page's number field shows its value in a read; it came as a number and was dropped.
- A search (`find`) reads past the limits that keep an ordinary read small, so a long table's later rows are found; the time limit still holds.
- Setting a page field's text keeps all of the new text: the old text is selected through accessibility and the selection confirmed before any key goes. A select-all key was applied after the first keys, so a 17-character address became "m".
- Every wait is on a condition: an opened app coming forward, a change from an app that sends no notices (shown as soon as it appears), a page's focus. No fixed pauses remain.
- A menu or dialog open in a browser is no longer taken for a page with no tree.
- Typing into an app behind other windows that reports no focused element brings it forward first, then types, instead of refusing at random. Keys are never sent without the app reporting the target in focus.

### Added

- MCP server over standard input and output, with five tools: `ax_read`, `ax_act`, `ax_key`, `ax_capture` and `ax_open`.
- Read modes `outline`, `text`, `menu` and `selection`, a `find` search over the whole window, and a `wait` for the window to change.
- Short replies: a second read of the same window says `unchanged` or gives only the lines that changed, and an action ends with the lines it changed.
- Element names such as `e12` that never move to another element.
- Actions `press`, `type`, `focus`, `set_value`, `scroll_to`, `right_click`, `double_click` and `show`, and up to 12 steps in one call. There is no hover and no drag. The pointer is a fallback double click with a check of the element at the point.
- `ax_key` takes the app to press in. `ax_open` opens an address in the installed app of that name, and `web` opens the site in the browser instead.
- Text replies mark every cut with an ellipsis, cut a line of page text at 1,000 characters and a reply at about 20,000. `find` matches lines that hold every word, in the page text too.
- Reply outcomes `Done`, `Not sent`, `May have been sent`, `Refused` and `Not done`. A press is never repeated.
- Label rules that rate a control as routine, ask first or refuse, with look-alike letter and invisible character folding.
- Key rules by key code for modified Return, Cmd+Delete, bare Return, bare Delete, single keys and Cmd+V, a shortcut rated by its menu item, and refusal to type into password, card and code fields.
- Rules that rate every text of a control and the text of its dialog, and a question after text was typed into a web page.
- Link rules for addresses that can carry data out.
- A question to the user before a risky action, built from the live label. Each question is answered once, and a label that changes while the user decides cancels the action.
- Reads wrapped and marked untrusted, with hidden characters, control characters and angle brackets removed.
- Refusal to read password, card and code fields and private apps, and to act in apps that run code: terminals, script tools and editors with a terminal.
- App text made one plain line before it reaches a reply or a question.
- `ax_show`, which rings an element on screen and sends no input. In read-only mode it is the only tool besides `ax_read` and `ax_capture`. A refusal for a payment or a password field rings the control.
- Switches `--read-only`, `--confirm`, `--apps`, `--private`, `--allow-terminals`, `--no-capture`, `--no-browser-wake` and `--quiet-when-running`.
- `axtree-mcp doctor`, which reports the Accessibility permission and the app that holds it.
- macOS backend through the Accessibility API, with window capture, menu bar reads, open menus and app launching.
- Waking of Chromium and Electron page trees, undone when the server stops.
- A backend interface, and an in-memory backend for tests.
- Token measurements in `evals/`.
- Unit, server and macOS tests, and an opt-in browser test.
