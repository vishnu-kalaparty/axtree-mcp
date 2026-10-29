import AppKit
import ScreenRules
import ApplicationServices
import Carbon.HIToolbox

/// Key presses, typing and the real pointer.
extension Actor {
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
    public static func key(_ combo: String, pid: pid_t) -> String? {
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

    public static func type(_ text: String, pid: pid_t, chunk size: Int = 16, pause: useconds_t = 20_000) {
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

    static func mouse(_ type: CGEventType, _ p: CGPoint, button: CGMouseButton = .left, clicks: Int = 1) {
        guard let e = CGEvent(mouseEventSource: source, mouseType: type, mouseCursorPosition: p, mouseButton: button) else { return }
        e.setIntegerValueField(.mouseEventClickState, value: Int64(clicks))
        e.post(tap: .cghidEventTap)
        usleep(type == .mouseMoved ? 30_000 : 22_000)
    }

    /// Runs a pointer gesture. The pointer stays where the action ended; it is taken there, never jumped.
    static func gesture(_ body: () -> Void) { body() }

    /// Takes the real pointer from where it is to `p` in a straight line, eased, 120 to 400 ms by distance at 120 Hz
    /// (leftMouseDragged while the button is down). No jitter: the same path every time, for the user to watch.
    static func glide(to p: CGPoint, down: Bool = false) {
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

    static func click(_ p: CGPoint, pid: pid_t) {
        for type in [CGEventType.leftMouseDown, .leftMouseUp] {
            CGEvent(mouseEventSource: nil, mouseType: type, mouseCursorPosition: p, mouseButton: .left)?.postToPid(pid)
            usleep(30_000)
        }
    }
}
