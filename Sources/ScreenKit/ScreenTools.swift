import AppKit
import ScreenRules

/// The screen skill: the tools Claude calls to read and act on the app in front (`read_window`, `act`, `key`,
/// `screenshot`, `open_url`), for the host's chat and for the add-on's sessions alike, with the same asks.
@MainActor
public final class ScreenTools {
    unowned let host: ScreenHost
    public init(host: ScreenHost) { self.host = host }

    /// The "screen" add-on: a tool call from another Claude Code session (terminal or background), on the app
    /// the user used last before the terminal or the one it names. Same tools and the same asks as the host's
    /// own; act and key bring that app forward first, so keys and the pointer land in it.
    public func runAddon(_ name: String, _ args: [String: Any], scope: ToolScope) async -> ToolResult {
        if name == "open_url" { return await run(name, args, app: nil, scope: scope) }
        let named = (args["app"] as? String).flatMap { $0.isEmpty ? nil : $0 }
        guard let target = AppTracker.target(named: named) else {
            return .init(text: named.map { "No running app called “\($0)”. Running: \(AppTracker.runningNames())." }
                         ?? "No app to work on yet: switch to it once (or name it with `app`).", isError: true)
        }
        if name == "act" || name == "key" {
            if let no = Self.hostRefusal(target.bundleIdentifier ?? "") { return no }
            await AppTracker.bringForward(target)
        }
        scope.notes = []
        var r = await run(name, args, app: FrontApp(target), scope: scope)
        if !scope.notes.isEmpty { r.text = (scope.notes + [r.text]).filter { !$0.isEmpty }.joined(separator: "\n") }
        return r
    }

    /// A card in the host; for the add-on it says who's asking.
    func askUser(_ card: ScreenAsk, _ scope: ToolScope) async -> String {
        guard scope.addon else { return await host.ask(card) }
        var c = card
        c.detail += " · asked by Claude Code in the terminal"
        return await host.ask(c)
    }

    /// A note in the host's chat, or for the add-on, back to the session with the tool's result.
    func note(_ text: String, _ scope: ToolScope) {
        if scope.addon { scope.notes.append(text); return }
        host.note(text)
    }

    /// One tool call on `target` (the host's front app, or the add-on's app), with its scope's names and read cache.
    public func run(_ name: String, _ args: [String: Any], app target: FrontApp?, scope: ToolScope) async -> ToolResult {
        if name == "open_url" {         // needs no app in front of the host; the page in front is what it is compared with
            let front = target ?? AppTracker.target(named: nil).map { FrontApp($0) }
            return await openURL(args, front: front, scope: scope)
        }
        guard let shown = target else { return .init(text: "No app is in front of the host.", isError: true) }
        // the app and window as they are now, not as they were when the host opened: the private check runs on every call
        guard let a = Self.rebuilt(shown) else { return .init(text: "\(shown.name) is no longer running.", isError: true) }
        if a.isPrivate { return .init(text: "\(a.name) is private: the host app only shares its name and never reads or acts on it.", isError: true) }
        if (name == "act" || name == "key"), let no = Self.hostRefusal(a.bundleID) { return no }
        switch name {
        case "read_window":
            let mode: ReadMode = args["mode"] as? String == "outline" ? .outline : .text
            guard let (screen, _) = await readScreen(a, mode: mode, scope: scope) else { return .init(text: "Not read: the user declined or the read failed.") }
            return .init(text: Safety.untrustedNote + "\n" + screen)
        case "screenshot":    // last resort, asked every time
            guard let (b64, n) = await screenshot(a, scope: scope) else { return .init(text: "No screenshot: the user declined or capture failed. Work from text.") }
            return .init(text: "Screenshot of \(a.name) “\(a.title)” (~\(k(n)) tokens).", imageBase64: b64)
        case "act", "key":
            if name == "act", let list = args["steps"] as? [[String: Any]] { return await steps(list, a, scope) }
            let s = await step(name, args, a, scope)
            guard !s.failed, let settle = s.settle else { return .init(text: s.text, isError: s.failed) }
            return .init(text: s.text + "\n" + (await changesAfterAction(a, scope, settle: settle)))
        default:
            return .init(text: "Unknown tool \(name).", isError: true)
        }
    }

    /// The app as it is now, from its pid (title, page title and all), nil when it has quit.
    private static func rebuilt(_ a: FrontApp) -> FrontApp? {
        guard let app = NSRunningApplication(processIdentifier: a.pid), !app.isTerminated else { return nil }
        return FrontApp.fresh(app)
    }

    /// Terminals run Claude Code: nothing is typed or clicked in them, even when the call names one.
    private static func hostRefusal(_ bundleID: String) -> ToolResult? {
        AppTracker.hosts.contains(bundleID) ? .init(text: "The host app doesn't type or click in terminal apps. Reads are fine.", isError: true) : nil
    }

    /// What one act or key step came to: its line, whether it stopped, and whether the page may have changed
    /// (`settle`: the page is waited for, true after a press, a key or a drag; nil: nothing to show after it).
    struct Step { var text: String; var failed = false; var settle: Bool? }

    /// Several steps in one call: each is checked and run as a single call is, in order; one that fails stops the list.
    /// The page is waited for only after a step that can change it, and what changed is read once, at the end.
    private func steps(_ list: [[String: Any]], _ a: FrontApp, _ scope: ToolScope) async -> ToolResult {
        guard (1...12).contains(list.count) else { return .init(text: "steps takes 1 to 12 items, got \(list.count).", isError: true) }
        var lines: [String] = [], settle = false, failed = false
        let pid = a.pid
        for (n, item) in list.enumerated() {
            let s = await step(item["action"] as? String == "key" ? "key" : "act", item, a, scope)
            lines.append("\(n + 1). " + s.text)
            if s.failed { lines.append("Stopped at step \(n + 1) of \(list.count)."); failed = true; break }
            settle = s.settle ?? false
            if s.settle == true, n < list.count - 1 { _ = await Task.detached { AXReader.settle(pid: pid) }.value }
        }
        let first = lines.count == 2 && failed        // nothing ran, so nothing changed
        return .init(text: lines.joined(separator: "\n") + (first ? "" : "\n" + (await changesAfterAction(a, scope, settle: settle))),
                     isError: failed)
    }

    /// One act or key call's check and action, without the read after it.
    private func step(_ name: String, _ args: [String: Any], _ a: FrontApp, _ scope: ToolScope) async -> Step {
        let refs = scope.refs
        switch name {
        case "act":
            let ref = args["ref"] as? String ?? "", action = args["action"] as? String ?? "press"
            // a name from any read of this app works: a name never moves to another element
            guard refs.pid == a.pid, var el = refs.elements[ref] ?? refs.known[ref] else {
                return Step(text: "No element \(ref) in the reads of \(a.name). Call read_window first.", failed: true)
            }
            let text = args["text"] as? String, pid = a.pid
            // a page that re-rendered since the read drew the control anew: read once more and take the one element with
            // the same label (with two "Archive" buttons it can't tell which row's, so it doesn't guess)
            let stale = el
            if await Task.detached(operation: { (AXReader.attr(stale, kAXRoleAttribute) as String?) == nil }).value {
                let mode = scope.lastMode, label = refs.labels[ref]
                _ = await Task.detached { AXReader.read(pid: pid, mode: mode, refs: refs) }.value
                let same = refs.elements.keys.filter { refs.labels[$0] == label }
                guard same.count == 1, let fresh = refs.elements[same[0]] else {
                    return Step(text: "\(ref) is gone from \(a.name). Call read_window again.", failed: true)
                }
                el = fresh
            }
            let what = refs.labels[ref] ?? ref
            // the element gets the spotlight first (before any card); pointer gestures keep the real pointer instead
            let lit = Self.spotlit.contains(action) ? await spotlight(el) : false
            var asked = false
            // pointer actions: the target and offsets (positions come from the Accessibility tree)
            let dxy = ((args["dx"] as? NSNumber)?.doubleValue ?? 0, (args["dy"] as? NSNumber)?.doubleValue ?? 0)
            guard dxy.0.isFinite, dxy.1.isFinite else { return Step(text: "dx and dy must be finite numbers.", failed: true) }
            var pointer = Actor.Pointer(to: nil, place: args["place"] as? String, dx: CGFloat(dxy.0), dy: CGFloat(dxy.1))
            if action == "drag_by" {       // no further than the screen the element is on is wide and tall
                let moved = el
                let size = await Task.detached(operation: { AXReader.frame(moved) }).value.flatMap { host.screenSize(containing: $0) }
                if let size {
                    pointer.dx = max(-size.width, min(size.width, pointer.dx)); pointer.dy = max(-size.height, min(size.height, pointer.dy))
                }
            }
            if action == "drag_to" {
                guard let to = args["to"] as? String, let el2 = refs.elements[to] else {
                    return Step(text: "drag_to needs `to`: an element name from the last read of \(a.name).", failed: true)
                }
                pointer.to = el2
                let target = refs.labels[to] ?? to
                if Safety.normalize(target).range(of: #"\b(trash|bin|delete|remove)\b"#, options: .regularExpression) != nil {
                    let choice = await askUser(ScreenAsk(title: "Drag \(what) to \(target) in \(a.name)?", detail: "this may delete it",
                                                       options: [("no", "Deny"), ("once", "Allow once ⏎")], enterKey: "once"), scope)
                    guard choice == "once" else { return Step(text: "The user declined that drag.", failed: true) }
                }
            }
            // sends, submits, purchases: one at a time, always asked; the label is read again now and both it and the one
            // from the read are tested whole (a page can relabel a button after the read)
            let now = el
            let live = ["press", "double_click"].contains(action) ? await Task.detached(operation: { AXReader.label(of: now) }).value : ""
            if ["press", "double_click"].contains(action), Safety.isMoney(live) || Safety.isMoney(what) {    // the ring above already shows where
                if lit { try? await Task.sleep(nanoseconds: 450_000_000) }
                return Step(text: Safety.moneyRefusal, failed: true)
            }
            // Guided mode: the user clicks it, the tool does not (the ring is on it). The re-read after it confirms what changed.
            if host.guided, !scope.addon, ["press", "double_click"].contains(action) {
                guard let frame = await Task.detached(operation: { AXReader.frame(now) }).value else {
                    return Step(text: "\(what) has no position on screen, so it can't be shown. Say in words where the user should click.", failed: true)
                }
                switch await host.waitForClick(on: frame, what: what) {
                case .clicked: return Step(text: "The user clicked it (\(what)).", settle: true)
                case .skipped: return Step(text: "The user skipped this step and did not click \(what).")
                case .stopped: return Step(text: "The user stopped the guide. Stop here.", failed: true)
                }
            }
            if ["press", "double_click"].contains(action), Safety.isFinal(live) || Safety.isFinal(what) {
                let choice = await askUser(ScreenAsk(title: "\(action == "press" ? "Click" : "Double-click") \(what) in \(a.name)?", detail: "this sends or submits · found by its label · \(ref)",
                                                   options: [("no", "Deny"), ("once", "Allow once ⏎")], enterKey: "once"), scope)
                guard choice == "once" else { return Step(text: "The user declined clicking \(what).", failed: true) }
                asked = true
            }
            if lit && !asked { try? await Task.sleep(nanoseconds: 450_000_000) }    // the ring shows first, then the action
            let moves = ["drag_to", "drag_by", "hover", "right_click", "double_click"].contains(action)
            if moves { host.pointer(true) }                   // The host lets the pointer through meanwhile
            let p = pointer, target = el
            let err = await Task.detached { Actor.perform(action, on: target, text: text, pid: pid, pointer: p) }.value
            if moves { host.pointer(false) }
            if err == nil && !scope.addon { await host.waitStep() }   // stop after each point: the next step waits for you
            if let err { return Step(text: "Couldn't \(action) \(what): \(err).", failed: true) }
            let loads = ["press", "double_click", "drag_to"].contains(action)    // typing, focus and hovers load nothing
            return Step(text: "Done: \(action) \(what).", settle: loads)
        case "key":
            let combo = args["combo"] as? String ?? "", pid = a.pid, lower = combo.lowercased()
            // Return with a modifier, Cmd+Delete and Ctrl+J / Ctrl+M always ask. Return or Space on a focused send/submit
            // button is the same click, and Return in a message box or a web form's field sends or submits too, so those
            // ask by what has focus; a focus that can't be read asks as well
            if Safety.keyTypesText(combo), await Task.detached(operation: { Actor.focusedIsSecure(pid: pid) }).value {
                return Step(text: Actor.passwordRefusal, failed: true)
            }
            var ask: (what: String, why: String)?
            switch Safety.keyRisk(combo) {
            case .none: break
            case .always: ask = ("", "this may send, submit or delete")
            case .byFocus:
                if let f = await Task.detached(operation: { Actor.focusedControl(pid: pid) }).value {
                    if !f.textBox, Safety.isMoney(f.label) { return Step(text: Safety.moneyRefusal, failed: true) }
                    if f.textBox ? Safety.parse(combo).key != "space" : Safety.isFinal(f.label) {
                        ask = (f.textBox ? " on the text box “\(f.label.prefix(40))”" : " on “\(f.label)”",
                               f.textBox ? "Return here may send or submit" : "this sends or submits · the focused button")
                    }
                } else { ask = ("", "what has focus can't be read, so this may send or submit") }
            }
            if let ask {
                let choice = await askUser(ScreenAsk(title: "Press \(combo)\(ask.what) in \(a.name)?", detail: ask.why,
                                                   options: [("no", "Deny"), ("once", "Allow once ⏎")], enterKey: "once"), scope)
                guard choice == "once" else { return Step(text: "The user declined pressing \(combo)\(ask.what).", failed: true) }
            }
            let err = await Task.detached { Actor.key(combo, pid: pid) }.value
            if let err { return Step(text: err, failed: true) }
            if ["cmd+a", "cmd+c"].contains(lower) { return Step(text: "Pressed \(combo) in \(a.name).") }    // selects or copies: nothing to show
            let quiet: Set<String> = ["cmd+a", "cmd+c", "cmd+v", "cmd+x", "cmd+z", "tab", "shift+tab", "escape", "esc",
                                      "delete", "backspace", "forwarddelete", "up", "down", "left", "right"]   // edits and moves load nothing
            return Step(text: "Pressed \(combo) in \(a.name).", settle: !quiet.contains(lower))
        default:
            return Step(text: "Unknown tool \(name).", failed: true)
        }
    }

    /// Opens a web link. A link with a query or fragment, to another site than the page in front, or to this Mac or a
    /// private network asks first.
    private func openURL(_ args: [String: Any], front: FrontApp?, scope: ToolScope) async -> ToolResult {
        guard let s = args["url"] as? String, let u = URL(string: s), ["http", "https"].contains(u.scheme ?? "") else {
            return .init(text: "Not a web URL.", isError: true)
        }
        let pid = front.flatMap { FrontApp.browsers.contains($0.bundleID) ? $0.pid : nil }
        let page = await Task.detached(operation: { pid.flatMap { FrontApp.pageURL(pid: $0) } }).value
        if let why = Safety.urlRisk(u, pageHost: page.flatMap { URL(string: $0)?.host }) {
            let choice = await askUser(ScreenAsk(title: "Open this link?", detail: s + "\n" + why, options: [("no", "Deny"), ("once", "Allow once ⏎")],
                                               enterKey: "once", mono: true), scope)
            guard choice == "once" else { return .init(text: "The user declined opening that link.", isError: true) }
        }
        NSWorkspace.shared.open(u)
        // wait for the page in the browser that took it, so the next read isn't half loaded
        guard let bundle = NSWorkspace.shared.urlForApplication(toOpen: u).flatMap({ Bundle(url: $0)?.bundleIdentifier }),
              let pid = NSRunningApplication.runningApplications(withBundleIdentifier: bundle).first?.processIdentifier
        else { return .init(text: "Opened \(s).") }
        try? await Task.sleep(nanoseconds: 300_000_000)          // the new tab comes to the front
        let loaded = await Task.detached { AXReader.settle(pid: pid, timeout: 5) }.value
        return .init(text: "Opened \(s)" + (loaded ? "." : "; still loading after 5 s."))
    }

    /// Right after an action: a quick read of the same kind as the last one, sent back as just what changed,
    /// so Claude rarely needs another read_window (one round trip fewer per step).
    private func changesAfterAction(_ was: FrontApp, _ scope: ToolScope, settle: Bool) async -> String {
        let pid = was.pid, mode = scope.lastMode, refs = scope.refs
        // pages: until loaded and still; after an edit or a move only a short redraw
        let settled = await Task.detached { settle ? AXReader.settle(pid: pid) : { Thread.sleep(forTimeInterval: 0.15); return true }() }.value
        // the action may have taken the window somewhere private: the check runs again on the app as it is now
        guard let a = Self.rebuilt(was) else { return "(the app quit)" }
        if a.isPrivate { return "(\(a.name) is private now: the host app doesn't read it)" }
        guard let r = await Task.detached(operation: { AXReader.read(pid: pid, mode: mode, refs: refs) }).value, !r.text.isEmpty else {
            return "(couldn't read the window after it)"
        }
        let title = a.title
        let key = "\(pid)|\(mode.rawValue)", loading = settled ? "" : " (still loading)"
        // no classifier reviews each action now (allow rule), so a sign-in form after a step stops the agent
        let warn = r.hasPasswordField ? "A password field is on screen: stop and ask the user before typing anything.\n" : ""
        switch scope.cache.compare(key: key, text: r.text) {
        case .unchanged: return warn + "No visible change yet\(loading)."
        case .changes(let d) where d.count <= 2500: return warn + Safety.untrustedNote + "\nWindow “\(title)” now\(loading), changes (\(mode.rawValue)):\n\(d)"
        case .changes, .full:
            scope.cache.drop(key)       // none of it was sent, so the next read must come back whole
            return warn + "The window changed a lot (“\(title)”)\(loading). read_window to see it."
        }
    }

    /// Actions on one element that get the navigate spotlight (clicks by name, values, focus, typing).
    static let spotlit: Set<String> = ["press", "focus", "set_value", "type"]

    /// Lights the element up, found by its Accessibility frame (nothing when it's off screen or the host is closed).
    func spotlight(_ el: AXUIElement) async -> Bool {
        guard let f = await Task.detached(operation: { AXReader.frame(el) }).value, f.width >= 2, f.height >= 2,
              host.screenSize(containing: f) != nil else { return false }
        return host.spotlight(f)
    }
}

/// Whose screen tools a call is for: the host's chat, or one Claude Code session using the "screen" add-on.
/// Each has its own element names and read cache, so the two never mix.
public final class ToolScope {
    let refs: RefTable
    let cache: ReadCache
    public let addon: Bool
    var regions: [pid_t: [String: String]] = [:]   // per app: the regions its last read showed, said once
    var lastMode: ReadMode = .outline       // the last read's kind, for the read after an action
    var notes: [String] = []                // add-on: what the host would show as a note goes back with the result
    public init(refs: RefTable = RefTable(), cache: ReadCache = ReadCache(), addon: Bool) {
        self.refs = refs; self.cache = cache; self.addon = addon
    }
}

// the same two one-liners as the app's token meter; the package keeps its own so it needs nothing from a host
func tokens(_ s: String) -> Int { max(1, s.count / 4) }
func k(_ n: Int) -> String { n < 1000 ? "\(n)" : String(format: "%.1fk", Double(n) / 1000) }
