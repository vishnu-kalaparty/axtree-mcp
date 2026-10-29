import AppKit
import ScreenRules
import ApplicationServices
import ScreenCaptureKit
import Vision

/// Accessibility-tree reader: generic for every app, no per-app code.
public enum AXReader {
    public static var trusted: Bool { AXIsProcessTrusted() }

    public static func askForPermission() {
        let key = kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String
        _ = AXIsProcessTrustedWithOptions([key: true] as CFDictionary)
    }

    static func windowTitle(pid: pid_t) -> String? {
        guard trusted else { return cgWindowTitle(pid: pid) }
        let app = AXUIElementCreateApplication(pid)
        AXUIElementSetMessagingTimeout(app, 0.5)
        guard let win: AXUIElement = attr(app, kAXFocusedWindowAttribute) else { return cgWindowTitle(pid: pid) }
        return attr(win, kAXTitleAttribute).map(Safety.sanitize)
    }

    /// Window title without Accessibility (needs Screen Recording on recent macOS; nil otherwise).
    static func cgWindowTitle(pid: pid_t) -> String? {
        let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] ?? []
        let win = list.first { ($0[kCGWindowOwnerPID as String] as? pid_t) == pid && ($0[kCGWindowLayer as String] as? Int) == 0 }
        return (win?[kCGWindowName as String] as? String).map(Safety.sanitize)
    }

    @_spi(Raw) public struct Result {
        public var text: String
        public var nodes: Int
        public var hasPasswordField: Bool
        public var truncated: Bool
        public var shown: String? = nil                  // what a whole read shows when it differs from `text` (folds); text is what the cache compares
        public var regions: [String: String] = [:]       // the regions this read met, for the next read to say once
    }

    /// Chromium/Electron build their tree a moment after it is first requested, so a
    /// near-empty first read is retried briefly.
    /// `index`: also note each text element and its words, so spoken words can be found on screen (spoken output).
    @_spi(Raw) public static func read(pid: pid_t, mode: ReadMode, refs: RefTable? = nil, index: TextIndex? = nil, maxChars: Int = 14_000, seen: [String: String] = [:]) -> Result? {
        var r = readOnce(pid: pid, mode: mode, refs: refs, index: index, maxChars: maxChars, seen: seen)
        var tries = 0
        while (r?.nodes ?? 0) < 40 && (r?.text.count ?? 0) < 80 && tries < 4 {
            Thread.sleep(forTimeInterval: 0.35)
            r = readOnce(pid: pid, mode: mode, refs: refs, index: index, maxChars: maxChars, seen: seen)
            tries += 1
        }
        return r
    }

    private static func readOnce(pid: pid_t, mode: ReadMode, refs: RefTable?, index: TextIndex?, maxChars: Int, seen: [String: String]) -> Result? {
        guard trusted else { return nil }
        refs?.begin(pid: pid)
        _ = ScreenEvents.shared.watch(pid)
        let app = AXUIElementCreateApplication(pid)
        AXUIElementSetMessagingTimeout(AXUIElementCreateSystemWide(), 1.0)   // a timeout set on one element covers only it; this covers all
        // Electron builds its web tree only when asked (Chromium has no handler; reading it is enough there).
        // AXEnhancedUserInterface stays untouched: Chromium debounces it by 2 s, so toggling it around a read cancels
        // itself or flips the whole browser into full mode and back, and it breaks window moves.
        AXUIElementSetAttributeValue(app, "AXManualAccessibility" as CFString, kCFBooleanTrue)
        guard let win = mainWindow(app) else { return nil }
        let winFrame = frame(win)
        index?.reset(pid: pid, window: win)
        var out: [String] = []
        var regionFolds: [(Range<Int>, String)] = [], regions: [String: String] = [:], regionCount: [String: Int] = [:]
        var chars = 0, nodes = 0, secure = false, truncated = false
        let deadline = Date().addingTimeInterval(2.0)

        func add(_ line: String) {
            let l = Safety.sanitize(line).trimmingCharacters(in: .whitespacesAndNewlines)
            guard !l.isEmpty, out.last != l else { return }
            out.append(l)
            chars += l.count + 1
        }

        // text in a browser reads the page itself, not the tabs, the toolbar or the hover status bubble
        let page = mode == .text ? webArea(in: win) : nil
        if let address = page.flatMap(FrontApp.address) { add("page: " + address) }
        // an open dialog is read alone: the page behind it can't be used until it closes
        let dialog = openDialog(app)
        if let dialog { add("dialog: \(label(of: dialog).prefix(80)) (the page behind it isn't read)") }

        // web pages are read whole (scrolled-away parts too); native windows only what's on screen
        func walk(_ el: AXUIElement, depth: Int, web: Bool = false, inList: Bool = false, flat: Bool = false) {
            if chars > maxChars || nodes > 6000 || Date() > deadline { truncated = true; return }
            nodes += 1
            let names = [kAXRoleAttribute, kAXSubroleAttribute, kAXValueAttribute, kAXTitleAttribute,
                         kAXDescriptionAttribute, kAXChildrenAttribute, kAXPositionAttribute, kAXSizeAttribute,
                         kAXSelectedAttribute, "AXExpanded", kAXEnabledAttribute] as CFArray
            var raw: CFArray?
            guard AXUIElementCopyMultipleAttributeValues(el, names, AXCopyMultipleAttributeOptions(rawValue: 0), &raw) == .success,
                  let v = raw as? [AnyObject], v.count == 11 else { return }
            let role = v[0] as? String ?? "", sub = v[1] as? String ?? ""
            let value = v[2] as? String ?? "", title = v[3] as? String ?? "", desc = v[4] as? String ?? ""
            let children = (v[5] as? [AXUIElement]) ?? []
            // skip what isn't on screen (scrolled away / other tabs)
            let web = web || role == "AXWebArea"
            if mode == .outline, role == "AXWebArea", !flat, fastWeb(el) { return }
            if !web, let wf = winFrame, let f = frameFrom(v[6], v[7]), f.width > 0, f.height > 0, !wf.intersects(f) { return }

            if role == "AXSecureTextField" || sub == "AXSecureTextField" { secure = true; return }  // never read passwords
            let label = !title.isEmpty ? title : !desc.isEmpty ? desc : ""
            let state = stateNote(role: role, sub: sub, value: v[2], selected: v[8], expanded: v[9], enabled: v[10])
            switch role {
            case "AXStaticText":
                // a list box's options (a typeahead's suggestions) are selectable text in Chromium: named, so a press
                // picks one (a plain list's items can't be selected)
                if inList, !value.isEmpty, CFGetTypeID(v[8]) == CFBooleanGetTypeID() {
                    add("[option\(ref(el, "option", value))] \(value.prefix(80))\(state)")
                    return
                }
                if mode == .text { add(value.isEmpty ? label : value); if !value.isEmpty { index?.add(el, value) } }
                return
            case "AXHeading":
                let t = label.isEmpty ? collectText(children) : label
                add("# " + t); return
            case "AXLink":
                let t = label.isEmpty ? collectText(children) : label
                if !t.isEmpty { add("[link\(ref(el, "link", t))] \(t)\(state)") }
                return
            case "AXButton", "AXMenuButton", "AXPopUpButton", "AXTab", "AXRadioButton", "AXCheckBox", "AXDisclosureTriangle":
                let t = label.isEmpty ? collectText(children) : label
                let chosen = role == "AXPopUpButton" && !value.isEmpty && value != t ? ": " + value : ""   // a dropdown's current choice
                if !t.isEmpty { add("[button\(ref(el, "button", t))] \(t)\(chosen)\(state)") }
                return
            case "AXTextField", "AXTextArea", "AXComboBox", "AXSearchField":
                let shown = mode == .text ? String(value.prefix(600)) : ""
                if mode == .text, role == "AXTextArea" { index?.add(el, String(value.prefix(4000))) }
                add("[field\(ref(el, "field", label.isEmpty ? "field" : label))\(label.isEmpty ? "" : " " + label)]\(state) \(shown)")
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
                if mode == .outline, !t.isEmpty { add("[item\(ref(el, "item", t))] \(t.prefix(80))\(state)") }
                else if mode == .text, !value.isEmpty { add(value) }
            case "AXGroup" where mode == .outline && !label.isEmpty:   // labelled groups: cards, tiles, drop zones
                add("[group\(ref(el, "group", label))] \(label.prefix(80))")
            default:
                if mode == .text, role == "AXCell", !value.isEmpty { add(value) }
            }
            if !flat { for c in children { walk(c, depth: depth + 1, web: web, inList: role == "AXList") } }
        }

        // A page's outline by one search instead of a walk (VoiceOver's rotor): controls, links, headings, landmarks and
        // lists, what is on screen, in reading order. An unchanged navigation, footer or complementary region is one line.
        // false (the call failed or found nothing): the caller walks the page.
        func fastWeb(_ area: AXUIElement) -> Bool {
            let keys = ["AXButtonSearchKey", "AXLinkSearchKey", "AXTextFieldSearchKey", "AXCheckBoxSearchKey", "AXRadioGroupSearchKey",
                        "AXControlSearchKey", "AXHeadingSearchKey", "AXLandmarkSearchKey", "AXListSearchKey"]
            guard let hits = search(area, keys), !hits.isEmpty else { return false }
            typealias Key = RefTable.Key
            var named: [Key: String] = [:]                   // landmarks that fold, by element
            for m in search(area, ["AXLandmarkSearchKey"]) ?? [] {
                if let name = Fold.regionName(attr(m, kAXSubroleAttribute) ?? "") { named[Key(el: m)] = name }
            }
            let lists = Set((search(area, ["AXListSearchKey"]) ?? []).map(Key.init))
            var covered = Set<Key>()
            for el in hits {
                if truncated { break }
                let k = Key(el: el)
                if covered.contains(k) { continue }
                walk(el, depth: 0, web: true, flat: true)
                if let name = named[k] {
                    let from = out.count
                    for x in search(el, keys) ?? [] where !CFEqual(x, el) { covered.insert(Key(el: x)); walk(x, depth: 0, web: true, flat: true) }
                    let label: String = attr(el, kAXTitleAttribute) ?? attr(el, kAXDescriptionAttribute) ?? ""
                    regionCount[name, default: 0] += 1
                    let id = "\(name) \(label) #\(regionCount[name]!)", text = out[from...].joined(separator: "\n")
                    regions[id] = text
                    if Fold.regionUnchanged(seen: seen[id], now: text) { regionFolds.append((from..<out.count, Fold.regionNote(name, items: out.count - from))) }
                } else if lists.contains(k) {                // a listbox's options (a typeahead's suggestions)
                    let kids: [AXUIElement] = attr(el, kAXChildrenAttribute) ?? []
                    if let f = kids.first, (attr(f, kAXRoleAttribute) as String?) == "AXStaticText" {
                        for c in kids { walk(c, depth: 0, web: true, inList: true, flat: true) }
                    }
                }
            }
            return true
        }

        // " e12": a short name Claude can act on (empty when no table was passed)
        func ref(_ el: AXUIElement, _ kind: String, _ label: String) -> String {
            guard let refs else { return "" }
            return " " + refs.id(el, kind: kind, label: label)
        }

        walk(dialog ?? page ?? win, depth: 0, web: dialog.map { Actor.page(of: $0) != nil } ?? false)
        var r = Result(text: out.joined(separator: "\n"), nodes: nodes, hasPasswordField: secure, truncated: truncated, regions: regions)
        if mode == .outline { r.shown = Fold.runs(Fold.replacing(out, regionFolds)).joined(separator: "\n") }
        return r
    }

    /// The dialog or sheet that holds keyboard focus: a web page's dialog, a native sheet. nil when focus is elsewhere.
    @_spi(Raw) public static func openDialog(_ app: AXUIElement) -> AXUIElement? {
        var cur: AXUIElement? = attr(app, kAXFocusedUIElementAttribute)
        for _ in 0..<40 {
            guard let c = cur else { return nil }
            let role: String = attr(c, kAXRoleAttribute) ?? "", sub: String = attr(c, kAXSubroleAttribute) ?? ""
            if role == "AXSheet" || sub == "AXApplicationDialog" || sub == "AXApplicationAlertDialog" { return c }
            if role == "AXWebArea" || role == "AXWindow" { return nil }
            cur = attr(c, kAXParentAttribute)
        }
        return nil
    }

    static func collectText(_ kids: [AXUIElement], budget: Int = 3) -> String {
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

    /// An element's name: its title or description, else the text inside it (web buttons keep it in children).
    @_spi(Raw) public static func label(of el: AXUIElement) -> String {
        let named: String? = attr(el, kAXTitleAttribute) ?? attr(el, kAXDescriptionAttribute)
        return named.flatMap { $0.isEmpty ? nil : $0 } ?? collectText(attr(el, kAXChildrenAttribute) ?? [])
    }

    /// " (on)", " (selected)", " (expanded)", " (disabled)" from the same batched read. A checkbox's or radio's
    /// AXValue is a number (1 on, 0 off, 2 mixed); tabs and rows say it through AXSelected.
    static func stateNote(role: String, sub: String, value: AnyObject, selected: AnyObject, expanded: AnyObject, enabled: AnyObject) -> String {
        func flag(_ o: AnyObject) -> Bool? { CFGetTypeID(o) == CFBooleanGetTypeID() ? (o as? Bool) : nil }
        let n = CFGetTypeID(value) == CFNumberGetTypeID() ? (value as? Int) : nil
        var s: [String] = []
        if role == "AXCheckBox" || sub == "AXSwitch" {
            if let n { s.append(n == 1 ? "on" : n == 2 ? "mixed" : "off") }
        } else if (role == "AXRadioButton" && n == 1) || flag(selected) == true {
            s.append("selected")
        }
        if flag(expanded) == true { s.append("expanded") }      // Chromium says false on every element, so only true is news
        if flag(enabled) == false { s.append("disabled") }
        return s.isEmpty ? "" : " (" + s.joined(separator: ", ") + ")"
    }

    /// The focused window, unless it's a small overlay: then the app's largest window.
    @_spi(Raw) public static func mainWindow(_ app: AXUIElement) -> AXUIElement? {
        let windows: [AXUIElement] = attr(app, kAXWindowsAttribute) ?? []
        let focused: AXUIElement? = attr(app, kAXFocusedWindowAttribute) ?? attr(app, kAXMainWindowAttribute)
        let area = { (w: AXUIElement) -> CGFloat in let f = frame(w) ?? .zero; return f.width * f.height }
        return (focused.map { area($0) >= 300 * 250 } ?? false) ? focused : windows.max(by: { area($0) < area($1) }) ?? focused
    }

    /// The window's page (its first web area), found without walking into it.
    @_spi(Raw) public static func webArea(in win: AXUIElement) -> AXUIElement? {
        var queue: [(AXUIElement, Int)] = [(win, 0)], seen = 0
        while !queue.isEmpty, seen < 400 {
            let (el, depth) = queue.removeFirst()
            seen += 1
            if (attr(el, kAXRoleAttribute) as String?) == "AXWebArea" { return el }
            if depth < 10, let kids: [AXUIElement] = attr(el, kAXChildrenAttribute) { queue += kids.map { ($0, depth + 1) } }
        }
        return nil
    }

    /// Waits until the app stops sending change notices (value, focus, layout, created, destroyed, load complete): 250 ms
    /// of quiet, the page loaded and its element count unchanged over that window (Chromium sends few notices, so the
    /// count backs them up), at most `timeout` seconds. Without an observer for the app: the old poll.
    /// false = still changing when the time ran out.
    @_spi(Raw) public static func settle(pid: pid_t, timeout: TimeInterval = 2) -> Bool {
        guard ScreenEvents.shared.watch(pid) else { return pollSettle(pid: pid, timeout: timeout) }
        let app = AXUIElementCreateApplication(pid)
        AXUIElementSetMessagingTimeout(app, 1.0)
        let start = ProcessInfo.processInfo.systemUptime
        let page = mainWindow(app).flatMap { webArea(in: $0) }
        var size = page.map(count) ?? 0, mark = start      // mark: a window restarted by a changed count
        while true {
            let now = ProcessInfo.processInfo.systemUptime
            switch Fold.quiet(start: start, lastEvent: max(mark, ScreenEvents.shared.lastEvent(pid)), now: now, cap: timeout) {
            case .settled:
                guard let page else { return true }
                let n = count(page), loaded: Bool? = attr(page, "AXLoaded"), progress: Double? = attr(page, "AXLoadingProgress")
                if n == size, loaded != false, (progress ?? 1) >= 0.999 { return true }
                size = n; mark = ProcessInfo.processInfo.systemUptime
            case .capped: return false
            case .waiting: break
            }
            Thread.sleep(forTimeInterval: 0.02)
        }
    }

    /// The old wait for apps that give no observer: AXLoaded and AXLoadingProgress say done and two element counts
    /// 250 ms apart match.
    private static func pollSettle(pid: pid_t, timeout: TimeInterval) -> Bool {
        let app = AXUIElementCreateApplication(pid)
        AXUIElementSetMessagingTimeout(app, 1.0)
        let start = Date()
        Thread.sleep(forTimeInterval: 0.15)
        guard let win = mainWindow(app), var page = webArea(in: win) else { Thread.sleep(forTimeInterval: 0.25); return true }
        var last = -1
        while Date().timeIntervalSince(start) < timeout {
            var n = count(page)
            if n == 0, let fresh = webArea(in: win) { page = fresh; n = count(page) }   // a new document replaced the page
            let loaded: Bool? = attr(page, "AXLoaded")
            let progress: Double? = attr(page, "AXLoadingProgress")
            if loaded != false, (progress ?? 1) >= 0.999, n > 0, n == last { return true }
            last = n
            Thread.sleep(forTimeInterval: 0.25)
        }
        return false
    }

    /// One AXUIElementsForSearchPredicate call (what VoiceOver's rotor uses; Chromium and WebKit answer it) for the
    /// elements of `el` that match any of `keys`, in reading order. nil = the app can't do it.
    static func search(_ el: AXUIElement, _ keys: [String], visibleOnly: Bool = true, limit: Int = 1500) -> [AXUIElement]? {
        let query: [String: Any] = ["AXSearchKey": keys, "AXResultsLimit": limit, "AXDirection": "AXDirectionNext", "AXVisibleOnly": visibleOnly]
        var found: CFTypeRef?
        guard AXUIElementCopyParameterizedAttributeValue(el, "AXUIElementsForSearchPredicate" as CFString, query as CFDictionary, &found) == .success
        else { return nil }
        return found as? [AXUIElement]
    }

    /// How many elements a page holds, in one call (the search VoiceOver's rotor uses; Chromium and WebKit answer it).
    static func count(_ page: AXUIElement) -> Int {
        // shortcut: a page with more than 20,000 elements counts the same twice and reads as settled once loaded
        let query: [String: Any] = ["AXSearchKey": "AXAnyTypeSearchKey", "AXResultsLimit": 20_000,
                                    "AXDirection": "AXDirectionNext", "AXVisibleOnly": false]
        var found: CFTypeRef?
        guard AXUIElementCopyParameterizedAttributeValue(page, "AXUIElementsForSearchPredicate" as CFString, query as CFDictionary, &found) == .success
        else { return (attr(page, kAXChildrenAttribute) as [AXUIElement]?)?.count ?? 0 }   // shortcut: counts top level only, walk when an app lacks the search
        return (found as? [AXUIElement])?.count ?? 0
    }

    public static func attr<T>(_ el: AXUIElement, _ name: String) -> T? {
        var v: CFTypeRef?
        guard AXUIElementCopyAttributeValue(el, name as CFString, &v) == .success else { return nil }
        return v as? T
    }

    public static func frame(_ el: AXUIElement) -> CGRect? {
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
