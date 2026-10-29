import Foundation

/// Remembers the last read per window so an unchanged window costs 0 tokens
/// and a changed one sends only what changed.
public final class ReadCache {
    private var last: [String: [String]] = [:]   // key: pid + mode

    public init() {}

    public enum Outcome { case full(String), changes(String), unchanged }

    public func compare(key: String, text: String) -> Outcome {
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

    public func drop(_ key: String) { last[key] = nil }
    public func forget() { last.removeAll() }
}
