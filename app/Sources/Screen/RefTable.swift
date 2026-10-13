import AppKit
import ApplicationServices
import ScreenCaptureKit
import Vision

/// Short names (e1, e2 …) for the buttons, links and fields in a read, so Claude can say
/// "press e12". An element keeps its name across reads in the same chat, so an unchanged
/// window still diffs to nothing.
final class RefTable: @unchecked Sendable {
    private var ids: [String: String] = [:]          // kind|label|nth → e12
    private var seen: [String: Int] = [:]
    private var next = 1
    private(set) var elements: [String: AXUIElement] = [:]
    private(set) var labels: [String: String] = [:]
    private(set) var pid: pid_t = 0

    func begin(pid: pid_t) {
        if pid != self.pid { forget(); self.pid = pid }
        elements = [:]; seen = [:]
    }

    func id(_ el: AXUIElement, kind: String, label: String) -> String {
        let base = kind + "|" + label
        let n = seen[base, default: 0]
        seen[base] = n + 1
        let key = base + "|\(n)"
        let id = ids[key] ?? { let v = "e\(next)"; next += 1; ids[key] = v; return v }()
        elements[id] = el
        labels[id] = "\(kind) “\(label.prefix(60))”"
        return id
    }

    func forget() { ids = [:]; seen = [:]; elements = [:]; labels = [:]; next = 1; pid = 0 }
}

/// Remembers the last read per window so an unchanged window costs 0 tokens
/// and a changed one sends only what changed.
final class ReadCache {
    private var last: [String: [String]] = [:]   // key: pid + mode

    enum Outcome { case full(String), changes(String), unchanged }

    func compare(key: String, text: String) -> Outcome {
        let lines = text.components(separatedBy: "\n")
        defer { last[key] = lines }
        guard let prev = last[key] else { return .full(text) }
        if prev == lines { return .unchanged }
        let old = Set(prev), new = Set(lines)
        let added = lines.filter { !old.contains($0) }
        let removed = prev.filter { !new.contains($0) }
        if added.count + removed.count > lines.count / 2 { return .full(text) }
        return .changes((added.map { "+ " + $0 } + removed.map { "- " + $0 }).joined(separator: "\n"))
    }

    func forget() { last.removeAll() }
}
