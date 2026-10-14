import AppKit
import ApplicationServices
import ScreenCaptureKit
import Vision

/// Accessibility-tree reader: generic for every app, no per-app code.
enum AXReader {
    static var trusted: Bool { AXIsProcessTrusted() }

    static func askForPermission() {
        let key = kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String
        _ = AXIsProcessTrustedWithOptions([key: true] as CFDictionary)
    }

    static func windowTitle(pid: pid_t) -> String? {
        guard trusted else { return cgWindowTitle(pid: pid) }
        let app = AXUIElementCreateApplication(pid)
        AXUIElementSetMessagingTimeout(app, 0.5)
        guard let win: AXUIElement = attr(app, kAXFocusedWindowAttribute) else { return cgWindowTitle(pid: pid) }
        return attr(win, kAXTitleAttribute)
    }

    /// Window title without Accessibility (needs Screen Recording on recent macOS; nil otherwise).
    static func cgWindowTitle(pid: pid_t) -> String? {
        let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] ?? []
        return list.first { ($0[kCGWindowOwnerPID as String] as? pid_t) == pid && ($0[kCGWindowLayer as String] as? Int) == 0 }?[kCGWindowName as String] as? String
    }

    struct Result {
        var text: String
        var nodes: Int
        var hasPasswordField: Bool
        var truncated: Bool
    }

    /// Chromium/Electron build their tree a moment after it is first requested, so a
    /// near-empty first read is retried briefly.
    /// `index`: also note each text element and its words, so spoken words can be found on screen (spoken output).
    static func read(pid: pid_t, mode: ReadMode, refs: RefTable? = nil, index: TextIndex? = nil, maxChars: Int = 14_000) -> Result? {
        var r = readOnce(pid: pid, mode: mode, refs: refs, index: index, maxChars: maxChars)
        var tries = 0
        while (r?.nodes ?? 0) < 40 && (r?.text.count ?? 0) < 80 && tries < 4 {
            Thread.sleep(forTimeInterval: 0.35)
            r = readOnce(pid: pid, mode: mode, refs: refs, index: index, maxChars: maxChars)
            tries += 1
        }
        return r
    }

    private static func readOnce(pid: pid_t, mode: ReadMode, refs: RefTable?, index: TextIndex?, maxChars: Int) -> Result? {
        guard trusted else { return nil }
        refs?.begin(pid: pid)
        let app = AXUIElementCreateApplication(pid)
        AXUIElementSetMessagingTimeout(app, 1.0)
        // Chromium / Electron apps only build their web accessibility tree when asked
        AXUIElementSetAttributeValue(app, "AXManualAccessibility" as CFString, kCFBooleanTrue)
        let enhanced: Bool = attr(app, "AXEnhancedUserInterface") ?? false
        if !enhanced { AXUIElementSetAttributeValue(app, "AXEnhancedUserInterface" as CFString, kCFBooleanTrue) }
        defer { if !enhanced { AXUIElementSetAttributeValue(app, "AXEnhancedUserInterface" as CFString, kCFBooleanFalse) } }

        // the focused window, unless it's a small overlay: then the app's largest window
        let windows: [AXUIElement] = attr(app, kAXWindowsAttribute) ?? []
        let focused: AXUIElement? = attr(app, kAXFocusedWindowAttribute) ?? attr(app, kAXMainWindowAttribute)
        let area = { (w: AXUIElement) -> CGFloat in let f = frame(w) ?? .zero; return f.width * f.height }
        guard let win = (focused.map { area($0) >= 300 * 250 } ?? false) ? focused : windows.max(by: { area($0) < area($1) }) ?? focused
        else { return nil }
        let winFrame = frame(win)
        index?.reset(pid: pid, window: win)
        var out: [String] = []
        var chars = 0, nodes = 0, secure = false, truncated = false
        let deadline = Date().addingTimeInterval(2.0)

        func add(_ line: String) {
            let l = line.trimmingCharacters(in: .whitespacesAndNewlines)
            guard !l.isEmpty, out.last != l else { return }
            out.append(l)
            chars += l.count + 1
        }

        // web pages are read whole (scrolled-away parts too); native windows only what's on screen
        func walk(_ el: AXUIElement, depth: Int, web: Bool = false) {
            if chars > maxChars || nodes > 6000 || Date() > deadline { truncated = true; return }
            nodes += 1
            let names = [kAXRoleAttribute, kAXSubroleAttribute, kAXValueAttribute, kAXTitleAttribute,
                         kAXDescriptionAttribute, kAXChildrenAttribute, kAXPositionAttribute, kAXSizeAttribute] as CFArray
            var raw: CFArray?
            guard AXUIElementCopyMultipleAttributeValues(el, names, AXCopyMultipleAttributeOptions(rawValue: 0), &raw) == .success,
                  let v = raw as? [AnyObject], v.count == 8 else { return }
            let role = v[0] as? String ?? "", sub = v[1] as? String ?? ""
            let value = v[2] as? String ?? "", title = v[3] as? String ?? "", desc = v[4] as? String ?? ""
            let children = (v[5] as? [AXUIElement]) ?? []
            // skip what isn't on screen (scrolled away / other tabs)
            let web = web || role == "AXWebArea"
            if !web, let wf = winFrame, let f = frameFrom(v[6], v[7]), f.width > 0, f.height > 0, !wf.intersects(f) { return }

            if role == "AXSecureTextField" || sub == "AXSecureTextField" { secure = true; return }  // never read passwords
            let label = !title.isEmpty ? title : !desc.isEmpty ? desc : ""
            switch role {
            case "AXStaticText":
                if mode == .text { add(value.isEmpty ? label : value); if !value.isEmpty { index?.add(el, value) } }
                return
            case "AXHeading":
                let t = label.isEmpty ? collectText(children) : label
                add("# " + t); return
            case "AXLink":
                let t = label.isEmpty ? collectText(children) : label
                if !t.isEmpty { add("[link\(ref(el, "link", t))] \(t)") }
                return
            case "AXButton", "AXMenuButton", "AXPopUpButton", "AXTab", "AXRadioButton", "AXCheckBox", "AXDisclosureTriangle":
                let t = label.isEmpty ? collectText(children) : label
                if !t.isEmpty { add("[button\(ref(el, "button", t))] \(t)" + (role == "AXCheckBox" ? (value == "1" ? " ✓" : "") : "")) }
                return
            case "AXTextField", "AXTextArea", "AXComboBox", "AXSearchField":
                let shown = mode == .text ? String(value.prefix(600)) : ""
                if mode == .text, role == "AXTextArea" { index?.add(el, String(value.prefix(4000))) }
                add("[field\(ref(el, "field", label.isEmpty ? "field" : label))\(label.isEmpty ? "" : " " + label)] \(shown)")
                return
            case "AXImage":                       // icons and files (Finder, desktops): named so they can be dragged
                if mode == .outline, !label.isEmpty { add("[image\(ref(el, "image", label))] \(label)") }
                return
            case "AXSlider", "AXIncrementor":
                let n = (v[2] as? NSNumber)?.stringValue ?? value
                add("[slider\(ref(el, "slider", label.isEmpty ? "slider" : label))\(label.isEmpty ? "" : " " + label)] \(n)")
                return
            case "AXRow", "AXOutlineRow":         // list and table rows: one named line, the buttons inside still show
                let t = !value.isEmpty ? value : !label.isEmpty ? label : collectText(children)
                if mode == .outline, !t.isEmpty { add("[item\(ref(el, "item", t))] \(t.prefix(80))") }
                else if mode == .text, !value.isEmpty { add(value) }
            case "AXGroup" where mode == .outline && !label.isEmpty:   // labelled groups: cards, tiles, drop zones
                add("[group\(ref(el, "group", label))] \(label.prefix(80))")
            default:
                if mode == .text, role == "AXCell", !value.isEmpty { add(value) }
            }
            for c in children { walk(c, depth: depth + 1, web: web) }
        }

        // " e12": a short name Claude can act on (empty when no table was passed)
        func ref(_ el: AXUIElement, _ kind: String, _ label: String) -> String {
            guard let refs else { return "" }
            return " " + refs.id(el, kind: kind, label: label)
        }

        func collectText(_ kids: [AXUIElement], budget: Int = 3) -> String {
            var parts: [String] = []
            for k in kids.prefix(8) {
                let v: String? = attr(k, kAXValueAttribute) ?? attr(k, kAXTitleAttribute)
                if let v, !v.isEmpty { parts.append(v) }
                else if budget > 0, let gk: [AXUIElement] = attr(k, kAXChildrenAttribute) {
                    let t = collectText(gk, budget: budget - 1); if !t.isEmpty { parts.append(t) }
                }
            }
            return parts.joined(separator: " ")
        }

        walk(win, depth: 0)
        return Result(text: out.joined(separator: "\n"), nodes: nodes, hasPasswordField: secure, truncated: truncated)
    }

    static func attr<T>(_ el: AXUIElement, _ name: String) -> T? {
        var v: CFTypeRef?
        guard AXUIElementCopyAttributeValue(el, name as CFString, &v) == .success else { return nil }
        return v as? T
    }

    static func frame(_ el: AXUIElement) -> CGRect? {
        frameFrom(attr(el, kAXPositionAttribute) as AnyObject?, attr(el, kAXSizeAttribute) as AnyObject?)
    }

    static func frameFrom(_ pos: AnyObject?, _ size: AnyObject?) -> CGRect? {
        guard let pos, let size, CFGetTypeID(pos) == AXValueGetTypeID(), CFGetTypeID(size) == AXValueGetTypeID() else { return nil }
        var p = CGPoint.zero, s = CGSize.zero
        AXValueGetValue(pos as! AXValue, .cgPoint, &p)
        AXValueGetValue(size as! AXValue, .cgSize, &s)
        return CGRect(origin: p, size: s)
    }
}
