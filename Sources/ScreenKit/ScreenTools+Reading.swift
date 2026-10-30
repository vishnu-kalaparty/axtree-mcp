import AppKit
import ScreenRules

/// The read ladder behind `read_window`, and the screenshot fallback.
extension ScreenTools {
    // MARK: context ladder: title → outline → text → reused (0) → changes → screenshot (asked every time)
    // Reads run when Claude calls read_window (auto mode, no card); private apps and password fields never.

    func readScreen(_ a: FrontApp, mode: ReadMode, scope: ToolScope) async -> (String, String)? {
        guard AXReader.trusted else {
            let choice = await askUser(ScreenAsk(title: "The host app needs Accessibility to read windows",
                                          detail: "One-time: System Settings → Privacy & Security → Accessibility → the host app. Text only; password fields are never read.",
                                          options: [("no", "Not now"), ("open", "Open Settings ⏎")], enterKey: "open"), scope)
            if choice == "open" { AXReader.askForPermission() }
            note("Nothing read yet. Ask again once the host app is allowed.", scope)
            return nil
        }
        let host = !scope.addon                                          // The host's own read: its meter and spoken output
        if host { host.setBusy(true) }
        let pid = a.pid, refs = scope.refs
        let readStart = Date()
        let seen = scope.regions[pid] ?? [:]              // regions already shown in this chat
        let index = host && host.spokenTurn && mode == .text ? TextIndex() : nil      // Spoken output: the words, to find them on screen
        var result = await Task.detached { AXReader.read(pid: pid, mode: mode, refs: refs, index: index, seen: seen) }.value
        if (result?.text.count ?? 0) < 160, mode == .text {     // a dialog mid-open reads sparse: once more before OCR
            try? await Task.sleep(nanoseconds: 400_000_000)
            result = await Task.detached { AXReader.read(pid: pid, mode: mode, refs: refs, index: index, seen: seen) }.value
        }
        var source = mode == .outline ? "outline" : "text"
        if (result?.text.count ?? 0) < 160, mode == .text {
            // sparse tree (canvas apps, some Electron views): fall back to on-device OCR of this window
            if result?.hasPasswordField == true {
                if host { host.setBusy(false) }
                note("This window has a password field, so it isn't scanned.", scope)
                return nil
            }
            // the same card as a screenshot: OCR captures the window too
            let ok = await askShot(a, "The text tree is nearly empty, so this reads the window by on-device OCR · no image is sent · asked every time", scope)
            if ok, !WindowShot.allowed { WindowShot.askForPermission() }
            if ok, let img = await WindowShot.capture(pid: pid) {
                let text = await Task.detached { Safety.sanitize(WindowShot.ocr(img)) }.value      // page text: no angle marks to close a wrapper tag
                result = AXReader.Result(text: text, nodes: 0, hasPasswordField: false, truncated: false)
                source = "OCR"
            }
        }
        if host { host.setBusy(false) }
        if let index, source == "text", !index.isEmpty { host.explain(index) }
        guard let r = result, !r.text.isEmpty else {
            note(host ? "Couldn't read \(a.name)'s window. Try “look at this” for a screenshot." : "Couldn't read \(a.name)'s window.", scope)
            return nil
        }
        let key = "\(a.pid)|\(mode.rawValue)"           // no title: a read after an action compares with the one before
        scope.lastMode = mode
        let readMs = Int(Date().timeIntervalSince(readStart) * 1000)
        func setState(_ s: String, _ kind: String) { if host { self.host.setStatus(s, kind) } }
        scope.regions[pid, default: [:]].merge(r.regions) { $1 }
        switch scope.cache.compare(key: key, text: r.text) {
        case .unchanged:
            if host { host.didRead("reused", tokens: 0, ms: readMs) }
            setState("reused · 0", "reused")
            return ("<screen app=\"\(a.name)\" title=\"\(a.title)\" mode=\"unchanged\">(same as the last read in this chat)</screen>", "reused · 0")
        case .changes(let diff):
            let n = tokens(diff)
            if host { host.didRead("changes", tokens: n, ms: readMs) }
            setState("changes · \(k(n))", "diff")
            return ("<screen app=\"\(a.name)\" title=\"\(a.title)\" mode=\"changes since last read\">\n\(diff)\n</screen>", "changes · \(k(n))")
        case .full(let full):
            let text = r.shown ?? full
            let n = tokens(text)
            if host { host.didRead(source, tokens: n, ms: readMs) }
            setState("\(source) · \(k(n))", "read")
            return ("<screen app=\"\(a.name)\" title=\"\(a.title)\" mode=\"\(source)\"\(r.truncated ? " truncated=\"yes\"" : "")>\n\(text)\n</screen>",
                    "\(source) · \(k(n))")
        }
    }

    private func askShot(_ a: FrontApp, _ detail: String, _ scope: ToolScope) async -> Bool {
        await askUser(ScreenAsk(title: "Take a screenshot of \(a.name)?", detail: detail,
                              options: [("no", "No"), ("once", "Allow once ⏎")], enterKey: "once"), scope) == "once"
    }

    func screenshot(_ a: FrontApp, scope: ToolScope) async -> (String, Int)? {
        let host = !scope.addon
        let ok = await askShot(a, "Only this window · sends an image, about 1.6k tokens · asked every time", scope)
        guard ok else {
            if host { host.blip() }
            note(host ? "Okay, no screenshot. I can read the window text instead." : "The user said no to the screenshot.", scope)
            return nil
        }
        if !WindowShot.allowed {
            WindowShot.askForPermission()
            note("The host app needs Screen Recording for screenshots (System Settings → Privacy & Security). Ask again after allowing it.", scope)
            return nil
        }
        if host { host.setBusy(true) }
        let img = await WindowShot.capture(pid: a.pid)
        if host { host.setBusy(false) }
        guard let img, let b64 = WindowShot.jpegBase64(img) else {
            note("Couldn't capture the window.", scope); return nil
        }
        let w = min(img.width, 1280), h = img.height * w / max(img.width, 1)
        if host { host.setStatus("screenshot · \(k(w * h / 750))", "shot") }
        return (b64, w * h / 750)
    }
}
