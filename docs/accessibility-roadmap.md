# Accessibility roadmap: do more, spend fewer tokens

for the tokens saved or the reach gained. Status: ✓ built, ◻ planned.

| # | Idea | What it does | Token effect | Source of the idea |
|---|---|---|---|---|
| ✓ | Changes after each action | `act`/`key` replies carry what changed on screen | one `read_window` round trip fewer per step | mcp-server-macos-use |
| ✓ | Whole web pages | browsers are read whole, off-screen controls named | fewer scroll-and-read steps | — |
| ✓ | Pointer gestures by name | drag onto / by, hover, right-click, double-click from element frames | no screenshots for drags | macbot-mcp, Peekaboo |
| 1 ◻ | **Selection and focus first** | "this" = the selected text (`AXSelectedText`) or the focused element and its container | ~50–300 tokens instead of a 1–3.5k read | ChatGPT Work with Apps |
| 2 ◻ | **Modal-only reads** | when a sheet/dialog/modal is open, read only it (web edit forms) | 2–4k → 0.2–0.6k per step | goal-relevant AX subtrees (research) |
| 3 ◻ | **Local find** | `find(text, role)` searched in-app, returns just matching names | 2–3.5k outline → ~100 | macbot `find`, AXorcist locators |
| 4 ◻ | **Menu commands** | the app's menu bar as commands (`File › Export…`, shortcuts), cached per app | ~0 after the first time; reaches features not on screen | Peekaboo (semantic menu click) |
| 5 ◻ | **Wait inside the call** | `act(…, wait_for: "Saved")` polls until it appears (≤ N s) | no model turns spent waiting | Windows-MCP `WaitFor`, Ghost recipes |
| 6 ◻ | **Several actions per call** | `act` takes a short list (type, type, press Save) | up to ~half the model calls on forms | UFO speculative multi-action, AXorcist batch |
| 7 ◻ | **Recipes** | record what the user does once (event tap + AX names), save as a readable recipe with parameters, replay deterministically; the model only when a step fails | repeated tasks (a web page update, Task Manager plan) cost ~0 | Ghost OS, Terminator |
| 8 ◻ | **Point and ask** | "what's this?" = the element under the pointer (`AXUIElementCopyElementAtPosition`) | ~50 tokens, no read | — |
| 9 ◻ | **Documents and URLs** | `AXDocument` (the file behind a window) and `AXURL` (the page) → read the file / page directly | complete text without screen limits | — |
| 10 ◻ | **Stable selectors** | `AXIdentifier`, DOM id/classes in browsers for recipes | recipes survive layout changes | AXorcist |
| 11 ◻ | **Watch instead of poll** | AX notifications (value/focus changed) to confirm results and to update context | fewer reads, faster confirmations | AXorcist observers |
| 12 ◻ | **Compact outline** | shorter role tags, dropping repeats, grouping rows | ~20–30% per read | — |
| 13 ◻ | **Paste for long text** | clipboard paste (saved and restored) for long fields | faster, Unicode-safe | macbot-mcp |
| 14 ◻ | **Shared control** | moving the mouse or a key takes over from the AI; an edge glow shows when it's driving | safety, not tokens | Windows-MCP |
| 15 ◻ | **Small model for routine steps** | Haiku runs recipes and simple steps; Sonnet/Opus plans | lower cost per step | Ghost OS |

Suggested order: 1, 2, 3, 5, 6 (cheap, big savings) → 4, 8, 9 → 7 (recipes, the largest) → the rest.
