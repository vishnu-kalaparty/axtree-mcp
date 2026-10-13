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
            guard pointer.dx != 0 || pointer.dy != 0 else { return "drag_by needs dx or dy" }
            drag(from: CGPoint(x: a.midX, y: a.midY), to: CGPoint(x: a.midX + pointer.dx, y: a.midY + pointer.dy))
            return nil
        case "hover":
            guard let a = AXReader.frame(el) else { return "it has no position" }
            mouse(.mouseMoved, CGPoint(x: a.midX, y: a.midY))
            return nil
        case "right_click":
            if AXUIElementPerformAction(el, kAXShowMenuAction as CFString) == .success { return nil }
            guard let a = AXReader.frame(el) else { return "it has no menu" }
            gesture { let c = CGPoint(x: a.midX, y: a.midY); mouse(.mouseMoved, c); mouse(.rightMouseDown, c, button: .right); mouse(.rightMouseUp, c, button: .right) }
            return nil
        case "double_click":
            guard let a = AXReader.frame(el) else { return "it has no position" }
            gesture {
                let c = CGPoint(x: a.midX, y: a.midY)
                mouse(.mouseMoved, c)
                for n in [1, 2] { mouse(.leftMouseDown, c, clicks: n); mouse(.leftMouseUp, c, clicks: n) }
            }
            return nil
        case "set_value":   // sliders and steppers take a number; anything else the text
            let t = text ?? ""
            if let n = Double(t), AXUIElementSetAttributeValue(el, kAXValueAttribute as CFString, n as CFNumber) == .success { return nil }
            return AXUIElementSetAttributeValue(el, kAXValueAttribute as CFString, t as CFString) == .success ? nil : "its value can't be set" 
        case "press":
            if AXUIElementPerformAction(el, kAXPressAction as CFString) == .success { return nil }
            guard let f = AXReader.frame(el) else { return "it can't be pressed" }
            click(CGPoint(x: f.midX, y: f.midY), pid: pid)
            return nil
        case "focus":
            return AXUIElementSetAttributeValue(el, kAXFocusedAttribute as CFString, kCFBooleanTrue) == .success ? nil : "it can't take focus"
        case "type":   // replaces the field's text; never presses Return
            let t = text ?? ""
            AXUIElementSetAttributeValue(el, kAXFocusedAttribute as CFString, kCFBooleanTrue)
            // web pages: real keystrokes, so the page's own code sees the edit (a value set directly can be
            // ignored by web apps, and their Save stays off)
            if isWeb(el) {
                usleep(120_000)
                if let err = key("cmd+a", pid: pid) { return err }
                usleep(40_000)
                type(t, pid: pid)
                usleep(150_000)
                let now: String = AXReader.attr(el, kAXValueAttribute) ?? ""
                return now.isEmpty || now.contains(String(t.prefix(20))) ? nil : "the field shows “\(now.prefix(60))” after typing"
            }
            // set the value directly when the field accepts it, else type it as keystrokes
            if AXUIElementSetAttributeValue(el, kAXValueAttribute as CFString, t as CFString) == .success,
               (AXReader.attr(el, kAXValueAttribute) as String?) == t { return nil }
            usleep(80_000)
            if let err = key("cmd+a", pid: pid) { return err }
            type(t, pid: pid)
            return nil
        case "scroll_to":
            return AXUIElementPerformAction(el, "AXScrollToVisible" as CFString) == .success ? nil : "it can't be scrolled to"
        default:
            return "unknown action “\(action)”"
        }
    }

    /// Inside a web page (an AXWebArea above it)?
    static func isWeb(_ el: AXUIElement) -> Bool {
        var cur: AXUIElement? = el
        for _ in 0..<40 {
            guard let c = cur else { return false }
            if (AXReader.attr(c, kAXRoleAttribute) as String?) == "AXWebArea" { return true }
            cur = AXReader.attr(c, kAXParentAttribute)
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

    static func type(_ text: String, pid: pid_t) {
        let src = CGEventSource(stateID: .hidSystemState)
        let units = Array(text.utf16)
        var i = 0
        while i < units.count {
            let chunk = Array(units[i..<min(i + 16, units.count)])
            for down in [true, false] {
                guard let e = CGEvent(keyboardEventSource: src, virtualKey: 0, keyDown: down) else { continue }
                e.keyboardSetUnicodeString(stringLength: chunk.count, unicodeString: chunk)
                e.postToPid(pid)
            }
            usleep(8_000)
            i += 16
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

    /// Runs a pointer gesture and puts the pointer back where the user had it.
    private static func gesture(_ body: () -> Void) {
        let home = CGEvent(source: nil)?.location
        body()
        if let home { CGWarpMouseCursorPosition(home) }
    }

    /// Press, a short hold so the app starts a drag, an eased glide, a beat over the target, release.
    static func drag(from a: CGPoint, to b: CGPoint) {
        gesture {
            mouse(.mouseMoved, a)
            mouse(.leftMouseDown, a)
            usleep(90_000)
            let steps = max(10, Int(hypot(b.x - a.x, b.y - a.y) / 16))
            for i in 1...steps {
                let t = CGFloat(i) / CGFloat(steps), e = t * t * (3 - 2 * t)
                guard let ev = CGEvent(mouseEventSource: source, mouseType: .leftMouseDragged,
                                       mouseCursorPosition: CGPoint(x: a.x + (b.x - a.x) * e, y: a.y + (b.y - a.y) * e), mouseButton: .left) else { continue }
                ev.post(tap: .cghidEventTap)
                usleep(10_000)
            }
            usleep(90_000)                         // let the drop target notice
            mouse(.leftMouseUp, b)
        }
    }

    private static func click(_ p: CGPoint, pid: pid_t) {
        for type in [CGEventType.leftMouseDown, .leftMouseUp] {
            CGEvent(mouseEventSource: nil, mouseType: type, mouseCursorPosition: p, mouseButton: .left)?.postToPid(pid)
            usleep(30_000)
        }
    }
}
