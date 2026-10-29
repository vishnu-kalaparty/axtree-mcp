import AppKit
import ApplicationServices
import Carbon.HIToolbox

/// Acting on the app in front through its Accessibility tree, by the element names from the
/// last read (e12). No screenshots and no screen coordinates, except a click at the element's
/// center when it has no press action. Events go to that app's process only, never to the host.
/// Call off the main thread: acting on the host app's own window would otherwise wait on itself.
enum Actor {
    /// Pointer actions: a drag onto another element (`to`, dropped at its `place`: center, top, bottom,
    /// left or right) or by `dx`/`dy` points, a hover, a right click, a double click. The positions come
    /// from the elements' frames in the Accessibility tree (no screenshot); the real pointer moves for
    /// the gesture and goes back where it was (a hover leaves it there).
    struct Pointer { var to: AXUIElement?; var place: String?; var dx: CGFloat = 0; var dy: CGFloat = 0 }

    static func perform(_ action: String, on el: AXUIElement, text: String?, pid: pid_t, pointer: Pointer = Pointer()) -> String? {   // nil = done
        AXUIElementSetMessagingTimeout(el, 1.0)
        switch action {
        case "drag_to":
            guard let to = pointer.to, let a = AXReader.frame(el), let b = AXReader.frame(to) else { return "no position for one of the elements" }
            let p: CGPoint
            switch pointer.place ?? "center" {
            case "top": p = CGPoint(x: b.midX, y: b.minY + min(8, b.height / 4))
            case "bottom": p = CGPoint(x: b.midX, y: b.maxY - min(8, b.height / 4))
            case "left": p = CGPoint(x: b.minX + min(8, b.width / 4), y: b.midY)
            case "right": p = CGPoint(x: b.maxX - min(8, b.width / 4), y: b.midY)
            default: p = CGPoint(x: b.midX, y: b.midY)
            }
            drag(from: CGPoint(x: a.midX, y: a.midY), to: p)
            return nil
        case "drag_by":
            guard let a = AXReader.frame(el) else { return "it has no position" }
            guard pointer.dx.isFinite, pointer.dy.isFinite, pointer.dx != 0 || pointer.dy != 0 else { return "drag_by needs finite dx or dy" }
            drag(from: CGPoint(x: a.midX, y: a.midY), to: CGPoint(x: a.midX + pointer.dx, y: a.midY + pointer.dy))
            return nil
        case "hover":
            guard let a = AXReader.frame(el) else { return "it has no position" }
            glide(to: CGPoint(x: a.midX, y: a.midY))
            return nil
        case "right_click":
            if AXUIElementPerformAction(el, kAXShowMenuAction as CFString) == .success { return nil }
            guard let a = AXReader.frame(el) else { return "it has no menu" }
            gesture { let c = CGPoint(x: a.midX, y: a.midY); glide(to: c); mouse(.rightMouseDown, c, button: .right); mouse(.rightMouseUp, c, button: .right) }
            return nil
        case "double_click":
            guard let a = AXReader.frame(el) else { return "it has no position" }
            gesture {
                let c = CGPoint(x: a.midX, y: a.midY)
                glide(to: c)
                for n in [1, 2] { mouse(.leftMouseDown, c, clicks: n); mouse(.leftMouseUp, c, clicks: n) }
            }
            return nil
        case "set_value":   // sliders and steppers take a number; anything else the text
            let t = text ?? ""
            if let n = Double(t), AXUIElementSetAttributeValue(el, kAXValueAttribute as CFString, n as CFNumber) == .success { return nil }
            return AXUIElementSetAttributeValue(el, kAXValueAttribute as CFString, t as CFString) == .success ? nil : "its value can't be set" 
        case "press":
            if page(of: el) != nil { return pressWeb(el, pid: pid) }
            if AXUIElementPerformAction(el, kAXPressAction as CFString) == .success { return nil }
            guard let f = AXReader.frame(el) else { return "it can't be pressed" }
            click(CGPoint(x: f.midX, y: f.midY), pid: pid)
            return nil
        case "focus":
            return takeFocus(el, pid: pid) ? nil : "it didn't take focus"
        case "type":   // replaces the field's text; never presses Return
            let t = text ?? "", role: String = AXReader.attr(el, kAXRoleAttribute) ?? ""
            if role == "AXPopUpButton" { return choose(t, in: el, pid: pid) }   // ⌘A there selects the page
            let web = page(of: el) != nil
            // keys go wherever focus is, so only once it's here: else they type into another field
            guard takeFocus(el, pid: pid) || (web && clickFocus(el, pid: pid)) else { return "it didn't take focus, so nothing was typed" }
            // a line break goes in as Shift+Return in a multi-line box (Return sends in a chat box, and a break inside a
            // typed chunk made Chromium drop the whole chunk, seen 2026-10-28); a one-line field gets a space
            let lines = t.replacingOccurrences(of: "\r\n", with: "\n").components(separatedBy: .newlines)     // CR, U+2028, U+2029 and U+0085 break lines too
            let typeAll = { (chunk: Int, pause: useconds_t) in
                for (n, line) in lines.enumerated() {
                    if n > 0 { if role == "AXTextArea" { key("shift+return", pid: pid) } else { type(" ", pid: pid) } }
                    type(line, pid: pid, chunk: chunk, pause: pause)
                }
            }
            // real keystrokes first, so the app's own code sees the edit: a value set directly is ignored by web apps
            // (their Save stays off) and never commits a browser's address bar. Chromium also ignores a text insert
            // through the selected-text attribute (tested 2026-10-28: success, nothing inserted)
            let before: String? = AXReader.attr(el, kAXValueAttribute)
            if t.count > 200, paste(lines.joined(separator: role == "AXTextArea" ? "\n" : " "), expecting: t, in: el, from: before, pid: pid) { return nil }
            if let err = key("cmd+a", pid: pid) { return err }
            usleep(40_000)
            typeAll(16, 20_000)
            if !web { key("forwarddelete", pid: pid) }       // drops an address bar's inline completion after the typed text
            guard var now = settledValue(el, from: before, expecting: t) else { return nil }       // a field that hides its value
            if !landed(t, in: now) {      // a busy page can still drop keys: once more, slower
                if let err = key("cmd+a", pid: pid) { return err }
                usleep(40_000)
                typeAll(8, 40_000)
                if !web { key("forwarddelete", pid: pid) }
                guard let again = settledValue(el, from: now, expecting: t) else { return nil }
                now = again
            }
            if landed(t, in: now) { return nil }
            // keystrokes didn't land (some native fields): set the value directly
            if !web, AXUIElementSetAttributeValue(el, kAXValueAttribute as CFString, t as CFString) == .success,
               (AXReader.attr(el, kAXValueAttribute) as String?) == t { return nil }
            return now.isEmpty ? "the field stayed empty: the keys didn't reach it" : "the field shows “\(now.prefix(60))” after typing"
        case "scroll_to":
            return AXUIElementPerformAction(el, "AXScrollToVisible" as CFString) == .success ? nil : "it can't be scrolled to"
        default:
            return "unknown action “\(action)”"
        }
    }

    /// The web page an element is in (the AXWebArea above it), nil for native controls.
    static func page(of el: AXUIElement) -> AXUIElement? {
        var cur: AXUIElement? = el
        for _ in 0..<40 {
            guard let c = cur else { return nil }
            if (AXReader.attr(c, kAXRoleAttribute) as String?) == "AXWebArea" { return c }
            cur = AXReader.attr(c, kAXParentAttribute)
        }
        return nil
    }

    /// A field's text once the keys are in: as soon as all of `text` is there, else when nothing more came in for 0.6 s
    /// (1.5 s while it still shows `before`). A busy app takes keys in late and in bursts. nil when it hides its value.
    private static func settledValue(_ el: AXUIElement, from before: String?, expecting text: String, idle: Int = 10) -> String? {
        var now: String? = AXReader.attr(el, kAXValueAttribute), still = 0
        for _ in 0..<40 {                                    // at most 6 s
            guard let v = now else { return nil }
            if landed(text, in: v) { return v }
            usleep(150_000)
            let again: String? = AXReader.attr(el, kAXValueAttribute)
            still = again == now ? still + 1 : 0
            now = again
            if still >= (now == before ? idle : 4) { break }
        }
        return now
    }

    /// Whether all of `text` is in the field, ignoring the spaces and line breaks an editor may reflow.
    static func landed(_ text: String, in value: String) -> Bool {
        let squash = { (s: String) in s.filter { !$0.isWhitespace } }
        return squash(value).contains(squash(text))
    }

    /// Long text goes in as one paste, not keys: the clipboard's items are saved, `flat` goes on it marked transient and
    /// concealed (clipboard managers skip it), ⌘V goes to the app, and the items come back after 150 ms unless the user
    /// copied something meanwhile. false when the field didn't take it (unchanged after about 1 s): the caller types it.
    private static func paste(_ flat: String, expecting text: String, in el: AXUIElement, from before: String?, pid: pid_t) -> Bool {
        let board = NSPasteboard.general
        let saved = (board.pasteboardItems ?? []).map { item in item.types.compactMap { t in item.data(forType: t).map { (t, $0) } } }
        let mine = NSPasteboardItem()
        mine.setString(flat, forType: .string)
        for marker in ["org.nspasteboard.TransientType", "org.nspasteboard.ConcealedType"] { mine.setData(Data(), forType: .init(marker)) }
        board.clearContents()
        board.writeObjects([mine])
        let written = board.changeCount
        defer {
            usleep(150_000)
            if board.changeCount == written {
                board.clearContents()
                board.writeObjects(saved.map { types in
                    let item = NSPasteboardItem()
                    for (type, data) in types { item.setData(data, forType: type) }
                    return item
                })
            }
        }
        guard key("cmd+a", pid: pid) == nil else { return false }
        usleep(40_000)
        guard key("cmd+v", pid: pid) == nil else { return false }
        guard let now = settledValue(el, from: before, expecting: text, idle: 6) else { return true }     // a field that hides its value
        return landed(text, in: now)
    }

    /// A dropdown: opens it and presses the option titled `text` (or the first one starting with it). The open menu is an
    /// AXMenu under the dropdown or the app, or the parent of the focused menu item.
    private static func choose(_ text: String, in el: AXUIElement, pid: pid_t) -> String? {
        let app = AXUIElementCreateApplication(pid)
        let kids = { (e: AXUIElement) in (AXReader.attr(e, kAXChildrenAttribute) as [AXUIElement]?) ?? [] }
        let isMenu = { (e: AXUIElement) in (AXReader.attr(e, kAXRoleAttribute) as String?) == "AXMenu" }
        let options = { () -> [(el: AXUIElement, title: String)] in
            let focused: AXUIElement? = AXReader.attr(app, kAXFocusedUIElementAttribute)
            let above = focused.flatMap { AXReader.attr($0, kAXParentAttribute) as AXUIElement? }
            let menu = kids(el).first(where: isMenu) ?? kids(app).first(where: isMenu) ?? above.flatMap { isMenu($0) ? $0 : nil }
            return (menu.map(kids) ?? []).map { item in   // a browser's options carry their text as the value, native ones as the title
                let name = AXReader.label(of: item)
                return (el: item, title: name.isEmpty ? (AXReader.attr(item, kAXValueAttribute) as String? ?? "") : name)
            }.filter { !$0.title.isEmpty }
        }
        if let err = perform("press", on: el, text: nil, pid: pid) { return err }
        usleep(400_000)
        var items = options()
        if items.isEmpty {       // a browser can swallow a press that comes right after a pick
            _ = perform("press", on: el, text: nil, pid: pid)
            usleep(400_000)
            items = options()
        }
        let want = text.lowercased()
        guard let hit = items.first(where: { $0.title.lowercased() == want }) ?? items.first(where: { $0.title.lowercased().hasPrefix(want) }) else {
            // no Escape without a menu: it would go to the page and can close the dialog being edited
            if items.isEmpty { return "its menu can't be read: press it, then pick with up/down and Return" }
            key("escape", pid: pid)
            return "no option “\(text)”; it has " + items.map(\.title).joined(separator: ", ")
        }
        guard AXUIElementPerformAction(hit.el, kAXPressAction as CFString) == .success else { return "its “\(hit.title)” option can't be pressed" }
        var now: String? = AXReader.attr(el, kAXValueAttribute), tries = 0
        while let v = now, v != hit.title, tries < 10 {      // a browser shows the pick a moment later
            usleep(150_000)
            now = AXReader.attr(el, kAXValueAttribute)
            tries += 1
        }
        guard let shown = now, shown != hit.title else { return nil }     // no value: a menu that runs a command
        return "picked “\(hit.title)” but it shows “\(shown)”"
    }

    /// The focused control when Return on it may send or submit: a button, link or menu item (with its label), or a
    /// text box: any text area, or a field in a web page. The browser's address bar and search fields aren't boxes.
    static func focusedControl(pid: pid_t) -> (label: String, textBox: Bool)? {
        guard let el: AXUIElement = AXReader.attr(AXUIElementCreateApplication(pid), kAXFocusedUIElementAttribute) else { return nil }
        let role: String = AXReader.attr(el, kAXRoleAttribute) ?? "", sub: String = AXReader.attr(el, kAXSubroleAttribute) ?? ""
        if ["AXButton", "AXLink", "AXMenuItem"].contains(role) { return (AXReader.label(of: el), false) }
        let box = role == "AXTextArea" || (["AXTextField", "AXComboBox"].contains(role) && page(of: el) != nil)
        return box && sub != "AXSearchField" ? (AXReader.label(of: el), true) : nil
    }

    /// Web pages get one physical press, as a person would: a real click at the element's center when nothing covers it,
    /// else focus + Return (Space for toggles). Chromium answers AXPress with success even when the page ignores it, and a
    /// retry can't tell "ignored" from "slow" (a network reply), so nothing is pressed twice; the reply shows what changed.
    private static func pressWeb(_ el: AXUIElement, pid: pid_t) -> String? {
        AXUIElementPerformAction(el, "AXScrollToVisible" as CFString)
        usleep(150_000)
        if let f = AXReader.frame(el) {      // the center, else either end: an overlay on top can cover part of it
            let inset = min(6, f.width / 4)
            let spots = [CGPoint(x: f.midX, y: f.midY), CGPoint(x: f.minX + inset, y: f.midY), CGPoint(x: f.maxX - inset, y: f.midY)]
            if let c = spots.first(where: { lands(on: el, at: $0) }) {
                gesture { glide(to: c); mouse(.leftMouseDown, c); mouse(.leftMouseUp, c) }
                return nil
            }
        }
        let toggle = ["AXCheckBox", "AXRadioButton"].contains(AXReader.attr(el, kAXRoleAttribute) as String? ?? "")
        // Return goes to whatever has focus: a covering overlay's own button got it on a web page
        guard takeFocus(el, pid: pid) else { return "something covers it and it didn't take focus, so nothing was pressed" }
        return key(toggle ? "space" : "return", pid: pid)
    }

    /// Moves keyboard focus to `el` and checks it arrived: the focused element is `el` or inside it. Chromium answers
    /// yes to a focus request it then ignores.
    static func takeFocus(_ el: AXUIElement, pid: pid_t) -> Bool {
        AXUIElementSetAttributeValue(el, kAXFocusedAttribute as CFString, kCFBooleanTrue)
        for _ in 0..<5 {
            usleep(50_000)
            if holdsFocus(el, pid: pid) { return true }
        }
        return false
    }

    private static func holdsFocus(_ el: AXUIElement, pid: pid_t) -> Bool {
        var cur: AXUIElement? = AXReader.attr(AXUIElementCreateApplication(pid), kAXFocusedUIElementAttribute)
        for _ in 0..<6 {
            guard let c = cur else { return false }
            if CFEqual(c, el) { return true }
            cur = AXReader.attr(c, kAXParentAttribute)
        }
        return false
    }

    /// A web field that ignores a focus request still takes a click, when nothing covers it.
    private static func clickFocus(_ el: AXUIElement, pid: pid_t) -> Bool {
        guard let f = AXReader.frame(el) else { return false }
        let c = CGPoint(x: f.midX, y: f.midY)
        guard lands(on: el, at: c) else { return false }
        gesture { glide(to: c); mouse(.leftMouseDown, c); mouse(.leftMouseUp, c) }
        usleep(100_000)
        return holdsFocus(el, pid: pid)
    }

    /// Whether a click at `p` reaches `el` (or something inside it), not a window or overlay on top of it.
    private static func lands(on el: AXUIElement, at p: CGPoint) -> Bool {
        var hit: AXUIElement?
        guard AXUIElementCopyElementAtPosition(AXUIElementCreateSystemWide(), Float(p.x), Float(p.y), &hit) == .success else { return false }
        for _ in 0..<12 {
            guard let h = hit else { return false }
            if CFEqual(h, el) { return true }
            hit = AXReader.attr(h, kAXParentAttribute)
        }
        return false
    }

    static let keyCodes: [String: Int] = [
        "return": kVK_Return, "enter": kVK_Return, "tab": kVK_Tab, "space": kVK_Space, "escape": kVK_Escape, "esc": kVK_Escape,
        "delete": kVK_Delete, "backspace": kVK_Delete, "forwarddelete": kVK_ForwardDelete,
        "up": kVK_UpArrow, "down": kVK_DownArrow, "left": kVK_LeftArrow, "right": kVK_RightArrow,
        "pageup": kVK_PageUp, "pagedown": kVK_PageDown, "home": kVK_Home, "end": kVK_End,
        "a": kVK_ANSI_A, "b": kVK_ANSI_B, "c": kVK_ANSI_C, "d": kVK_ANSI_D, "e": kVK_ANSI_E, "f": kVK_ANSI_F,
        "g": kVK_ANSI_G, "h": kVK_ANSI_H, "i": kVK_ANSI_I, "j": kVK_ANSI_J, "k": kVK_ANSI_K, "l": kVK_ANSI_L,
        "m": kVK_ANSI_M, "n": kVK_ANSI_N, "o": kVK_ANSI_O, "p": kVK_ANSI_P, "q": kVK_ANSI_Q, "r": kVK_ANSI_R,
        "s": kVK_ANSI_S, "t": kVK_ANSI_T, "u": kVK_ANSI_U, "v": kVK_ANSI_V, "w": kVK_ANSI_W, "x": kVK_ANSI_X,
        "y": kVK_ANSI_Y, "z": kVK_ANSI_Z, "0": kVK_ANSI_0, "1": kVK_ANSI_1, "2": kVK_ANSI_2, "3": kVK_ANSI_3,
        "4": kVK_ANSI_4, "5": kVK_ANSI_5, "6": kVK_ANSI_6, "7": kVK_ANSI_7, "8": kVK_ANSI_8, "9": kVK_ANSI_9,
        "[": kVK_ANSI_LeftBracket, "]": kVK_ANSI_RightBracket, ",": kVK_ANSI_Comma, ".": kVK_ANSI_Period,
        "/": kVK_ANSI_Slash, "-": kVK_ANSI_Minus, "=": kVK_ANSI_Equal,
    ]

    /// "cmd+s", "shift+tab", "return", "pagedown" …
    @discardableResult
    static func key(_ combo: String, pid: pid_t) -> String? {
        var flags: CGEventFlags = []
        var code: Int?
        for part in combo.lowercased().split(separator: "+").map({ $0.trimmingCharacters(in: .whitespaces) }) {
            switch part {
            case "cmd", "command", "⌘": flags.insert(.maskCommand)
            case "shift", "⇧": flags.insert(.maskShift)
            case "opt", "option", "alt", "⌥": flags.insert(.maskAlternate)
            case "ctrl", "control", "⌃": flags.insert(.maskControl)
            default: code = keyCodes[part]
            }
        }
        guard let code else { return "unknown key “\(combo)”" }
        let src = CGEventSource(stateID: .hidSystemState)
        for down in [true, false] {
            guard let e = CGEvent(keyboardEventSource: src, virtualKey: CGKeyCode(code), keyDown: down) else { return "couldn't make the key" }
            e.flags = flags
            e.postToPid(pid)
            usleep(12_000)
        }
        return nil
    }

    static func type(_ text: String, pid: pid_t, chunk size: Int = 16, pause: useconds_t = 20_000) {
        let src = CGEventSource(stateID: .hidSystemState)
        let units = Array(text.utf16)
        var i = 0
        while i < units.count {
            var end = min(i + size, units.count)
            if end < units.count, UTF16.isLeadSurrogate(units[end - 1]) { end += 1 }     // an emoji's two halves stay together
            let chunk = Array(units[i..<end])
            for down in [true, false] {
                guard let e = CGEvent(keyboardEventSource: src, virtualKey: 0, keyDown: down) else { continue }
                e.keyboardSetUnicodeString(stringLength: chunk.count, unicodeString: chunk)
                e.postToPid(pid)
            }
            usleep(pause)
            i = end
        }
    }

    // MARK: the real pointer (through the window server, so drags and hovers register like a person's)

    private static let source = CGEventSource(stateID: .hidSystemState)

    private static func mouse(_ type: CGEventType, _ p: CGPoint, button: CGMouseButton = .left, clicks: Int = 1) {
        guard let e = CGEvent(mouseEventSource: source, mouseType: type, mouseCursorPosition: p, mouseButton: button) else { return }
        e.setIntegerValueField(.mouseEventClickState, value: Int64(clicks))
        e.post(tap: .cghidEventTap)
        usleep(type == .mouseMoved ? 30_000 : 22_000)
    }

    /// Runs a pointer gesture. The pointer stays where the action ended; it is taken there, never jumped.
    private static func gesture(_ body: () -> Void) { body() }

    /// Takes the real pointer from where it is to `p` in a straight line, eased, 120 to 400 ms by distance at 120 Hz
    /// (leftMouseDragged while the button is down). No jitter: the same path every time, for the user to watch.
    private static func glide(to p: CGPoint, down: Bool = false) {
        let from = CGEvent(source: nil)?.location ?? p
        let path = Fold.glidePath(from: (from.x, from.y), to: (p.x, p.y))
        let pause = useconds_t(Fold.glideDuration(hypot(p.x - from.x, p.y - from.y)) / Double(path.count) * 1_000_000)
        for q in path {
            CGEvent(mouseEventSource: source, mouseType: down ? .leftMouseDragged : .mouseMoved,
                    mouseCursorPosition: CGPoint(x: q.x, y: q.y), mouseButton: .left)?.post(tap: .cghidEventTap)
            usleep(pause)
        }
    }

    /// Glide to the start, press, a short hold so the app starts a drag, a glide to the target, a beat over it, release.
    static func drag(from a: CGPoint, to b: CGPoint) {
        glide(to: a)
        mouse(.leftMouseDown, a)
        usleep(90_000)
        glide(to: b, down: true)
        usleep(90_000)                         // let the drop target notice
        mouse(.leftMouseUp, b)
    }

    private static func click(_ p: CGPoint, pid: pid_t) {
        for type in [CGEventType.leftMouseDown, .leftMouseUp] {
            CGEvent(mouseEventSource: nil, mouseType: type, mouseCursorPosition: p, mouseButton: .left)?.postToPid(pid)
            usleep(30_000)
        }
    }
}
