import Foundation

extension ScreenTools {
    /// What one `act` takes; a step in `steps` takes the same, and `action: "key"` with `combo`.
    private nonisolated static let actFields: [String: Any] = [
        "ref": ["type": "string"],
        "action": ["type": "string", "enum": ["press", "type", "focus", "scroll_to", "set_value", "drag_to", "drag_by", "hover", "right_click", "double_click"]],
        "text": ["type": "string"], "to": ["type": "string"],
        "place": ["type": "string", "enum": ["center", "top", "bottom", "left", "right"]],
        "dx": ["type": "number"], "dy": ["type": "number"]]
    private nonisolated static let stepFields = actFields.merging([
        "action": ["type": "string", "enum": ["press", "type", "focus", "scroll_to", "set_value", "drag_to", "drag_by", "hover", "right_click", "double_click", "key"]],
        "combo": ["type": "string"]]) { $1 }

    public nonisolated static let toolList: [[String: Any]] = [
        ["name": "read_window",
         "description": "Read the window of the app in front as text from its accessibility tree. mode \"outline\": headings, links, buttons and fields only, each with a name like e12 (~0.3k tokens). mode \"text\": all visible text (~1k). An unchanged window returns nothing new and a changed one returns only the changes. The user may decline.",
         "inputSchema": ["type": "object", "properties": ["mode": ["type": "string", "enum": ["outline", "text"]]], "required": ["mode"]]],
        ["name": "act",
         "description": "Act on an element of the app in front by its name from the last read_window (e.g. e12; rows, files, cards and sliders are named in an outline too). press: click it. type: replace a field's text (never presses Return). focus. scroll_to. set_value: a slider's number. drag_to: drag it onto element `to` (dropped at `place`). drag_by: drag it by dx/dy points (resize, nudge). hover. right_click: its context menu. double_click: open it. No screenshot needed. Several steps in one call: `steps`, up to 12, instead of ref/action.",
         "inputSchema": ["type": "object", "properties": actFields.merging([
            "steps": ["type": "array", "maxItems": 12, "items": ["type": "object", "properties": stepFields, "required": ["action"]],
                      "description": "Up to 12 act steps (action key + combo for a key) run in order, each checked as a single call; a failed one stops the list; the reply has a line per step, then what changed."]]) { $1 }]],
        ["name": "key",
         "description": "Press a key or shortcut in the app in front, e.g. \"return\", \"pagedown\", \"cmd+s\", \"shift+tab\".",
         "inputSchema": ["type": "object", "properties": ["combo": ["type": "string"]], "required": ["combo"]]],
        ["name": "screenshot",
         "description": "Last resort: an image of the window of the app in front, only when read_window's text can't answer (canvas, chart, picture) or reading failed. The user is asked every time and may decline.",
         "inputSchema": ["type": "object", "properties": [:]]],
        ["name": "open_url",
         "description": "Open a URL in the default browser (new tab).",
         "inputSchema": ["type": "object", "properties": ["url": ["type": "string"]], "required": ["url"]]],
    ]
}
