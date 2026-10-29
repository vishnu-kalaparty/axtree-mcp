import Foundation

/// Pure rules for shorter outlines, quicker settling and the pointer's glide. Foundation only (no AppKit, no
/// Accessibility), like Safety.
public enum Fold {
    public static let minRun = 30, head = 10, tail = 3

    /// "link", "button", "#" … the kind of an outline line ("" for anything else).
    public static func kind(_ line: String) -> String {
        if line.hasPrefix("# ") { return "#" }
        guard line.hasPrefix("["), let end = line.firstIndex(where: { $0 == " " || $0 == "]" }) else { return "" }
        return String(line[line.index(after: line.startIndex)..<end])
    }

    /// More than 30 repeats of one row shape (1 to 6 lines of the same kinds, e.g. a heading and 3 buttons per post)
    /// in a row: the first 10 and the last 3 stay, one line says how many are left out.
    public static func runs(_ lines: [String]) -> [String] {
        let kinds = lines.map(kind)
        var out: [String] = [], i = 0
        outer: while i < lines.count {
            if !kinds[i].isEmpty {
                for p in 1...6 where i + p <= lines.count && !kinds[i..<i + p].contains("") {
                    var reps = 1
                    while i + (reps + 1) * p <= lines.count, kinds[i + reps * p..<i + (reps + 1) * p] == kinds[i..<i + p] { reps += 1 }
                    guard reps > minRun else { continue }
                    out += lines[i..<i + head * p]
                    out.append("(\(reps - head - tail) more like these; mode text reads them all)")
                    out += lines[i + (reps - tail) * p..<i + reps * p]
                    i += reps * p
                    continue outer
                }
            }
            out.append(lines[i]); i += 1
        }
        return out
    }

    /// The landmark kinds that repeat on every page and are said once per chat.
    public static func regionName(_ subrole: String) -> String? {
        ["AXLandmarkNavigation": "navigation", "AXLandmarkContentInfo": "footer", "AXLandmarkComplementary": "complementary"][subrole]
    }

    public static func regionUnchanged(seen: String?, now: String) -> Bool { !now.isEmpty && seen == now }

    public static func regionNote(_ name: String, items: Int) -> String { "(\(name) unchanged, \(items) items)" }

    /// `out` with each (range, line) replacing its lines; ranges ascending and apart.
    public static func replacing(_ lines: [String], _ folds: [(Range<Int>, String)]) -> [String] {
        var out: [String] = [], i = 0
        for (r, note) in folds { out += lines[i..<r.lowerBound]; out.append(note); i = r.upperBound }
        return out + lines[i...]
    }

    /// A page is settled after 250 ms with no change notice; at 2 s the wait ends anyway (capped).
    public enum Quiet { case waiting, settled, capped }
    public static func quiet(start: Double, lastEvent: Double, now: Double, window: Double = 0.25, cap: Double = 2.0) -> Quiet {
        if now - max(start, lastEvent) >= window { return .settled }
        return now - start >= cap ? .capped : .waiting
    }

    // MARK: the pointer's glide

    /// Ease-in-out: progress 0...1 in, 0...1 out, never backwards, exactly 1 at the end.
    public static func ease(_ t: Double) -> Double { let c = min(1, max(0, t)); return c * c * (3 - 2 * c) }

    /// 120 ms for a short hop, 400 ms for 1,000 points or more.
    public static func glideDuration(_ distance: Double) -> Double { 0.12 + 0.28 * min(1, max(0, distance) / 1000) }

    /// The points of a straight glide at `hz`, the last exactly the target.
    public static func glidePath(from a: (x: Double, y: Double), to b: (x: Double, y: Double), hz: Double = 120) -> [(x: Double, y: Double)] {
        let d = hypot(b.x - a.x, b.y - a.y)
        let n = max(1, Int((glideDuration(d) * hz).rounded()))
        return (1...n).map { i in
            guard i < n else { return b }
            let e = ease(Double(i) / Double(n))
            return (a.x + (b.x - a.x) * e, a.y + (b.y - a.y) * e)
        }
    }
}
