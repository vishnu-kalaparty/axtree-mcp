# screen-kit

Read and act in any Mac app through its Accessibility tree, with ask-first safety rules. A host (an app, a server, a
bridge for another program) supplies the questions to the person and gets back plain text.

Two modules, Swift 5 mode, macOS 14 or later:

- `ScreenRules`: Foundation only. `Safety` (which labels, keys and links need a question, text cleaning), `Fold`
  (shorter outlines, the settle wait, the pointer's glide) and `ReadCache` (an unchanged window costs nothing).
  Another OS backend can reuse it as it is.
- `ScreenKit`: the macOS part (Accessibility reading and acting, window capture and OCR, app tracking, the tools).
  Depends on `ScreenRules`.

## Tools

`ScreenTools.toolList` holds the definitions; `ScreenTools.run` and `runAddon` answer them.

| Tool | What it does |
| --- | --- |
| `read_window` | The front window as an outline (named controls such as e12) or as text; an unchanged window returns nothing new, a changed one only the changes |
| `act` | press, type, focus, scroll_to, set_value, drag_to, drag_by, hover, right_click, double_click on a named element; up to 12 `steps` in one call |
| `key` | a key or shortcut such as `cmd+s` |
| `screenshot` | last resort, a JPEG of the window |
| `open_url` | open a web link |

## Safety rules

These run inside the tools, between the call and the action. A host only shows the question and returns the answer.

- Pressing a control whose whole label sends, submits, pays or deletes always asks (Unicode-normalised, a few languages).
- Return or Enter with a modifier, Cmd+Delete and Ctrl+J or Ctrl+M always ask; a bare Return, Enter or Space asks by
  what has focus.
- A link with a query or fragment, to another site than the page in front, or to this Mac or a private network asks.
- Drags onto trash or delete targets, screenshots, and the OCR fallback ask every time.
- Private apps and password fields are never read; terminals are never typed or clicked in.
- Everything read from a screen is marked as untrusted data, and hidden or tag characters are stripped from it.

## Plugging in a host

1. Conform to `ScreenHost` (main actor): show a `ScreenAsk` card and return the key of the option picked, plus the
   small status, spotlight, pointer and spoken-output hooks, and `screenSize(containing:)`.
2. Make a `ScreenTools(host:)` and one `ToolScope` per caller (it holds the element names and the read cache).
3. Answer tool calls with `await tools.run(name, args, app: front, scope: scope)`, or `runAddon` for calls from another
   process (it picks the app, brings it forward and sends notes back in the result).
4. Serve `ScreenTools.toolList` as the tool list.

The raw actors (`Actor`, `AXReader.read`, `ScreenEvents`, `AppTracker.target`) are `@_spi(Raw)`: a plain
`import ScreenKit` cannot reach them, so a host cannot act without the checks by accident. Test code can use
`@_spi(Raw) import ScreenKit`.

## Build and test

`swift build` and `swift test` (tests are Swift Testing, in `Tests/ScreenRulesTests`). The host app compiles both
modules itself with `swiftc` and the same flags as its own code.
