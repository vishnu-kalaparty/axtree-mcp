import AppKit
import ApplicationServices

/// The text of a window read, in reading order, by Accessibility element, so the words the voice says can be
/// found on screen (explain on screen). Each word keeps its element and UTF-16 range, and its bounds come
/// from `kAXBoundsForRangeParameterizedAttribute`. Matching is the spoken guide's `syncTo`: spoken words
/// map to the page in reading order, stop words and short words skipped, simple stems allowed, searching
/// forward from the last match. No UI; call the AX parts off the main thread.
public final class TextIndex: @unchecked Sendable {
    @_spi(Raw) public struct Word { public let el: Int; public let loc: Int; public let len: Int; let n: String; let st: String }
    @_spi(Raw) public private(set) var elements: [AXUIElement] = []
    @_spi(Raw) public private(set) var texts: [String] = []
    @_spi(Raw) public private(set) var words: [Word] = []
    var window: AXUIElement?
    @_spi(Raw) public init() {}
    var pid: pid_t = 0
    static let maxWords = 8000
    private static let wordRE = try! NSRegularExpression(pattern: #"\S+"#)

    public var isEmpty: Bool { words.isEmpty }

    /// A fresh read (the reader retries while a web view builds its tree).
    func reset(pid: pid_t, window: AXUIElement) {
        elements = []; texts = []; words = []
        self.pid = pid
        self.window = window
    }

    /// A text element in reading order (static text, a text area's value).
    func add(_ el: AXUIElement, _ text: String) {
        guard words.count < Self.maxWords, text.rangeOfCharacter(from: .alphanumerics) != nil else { return }
        let k = elements.count
        elements.append(el)
        texts.append(text)
        let ns = text as NSString
        for m in Self.wordRE.matches(in: text, range: NSRange(location: 0, length: ns.length)) {
            let n = Self.norm(ns.substring(with: m.range))
            guard !n.isEmpty else { continue }
            words.append(Word(el: k, loc: m.range.location, len: m.range.length, n: n, st: Self.stem(n)))
            if words.count >= Self.maxWords { break }
        }
    }

    // MARK: matching (the spoken guide's normWord, stem, STOP and syncTo)

    static let stop: Set<String> = Set(("the a an of and or to in on is are be it its this that these those for with as at by from we you i he she "
        + "they them his her our your their was were will would can could should do does did not no so if then than but which what who "
        + "when where how why there here about into over under also just only very more most less much many any each one two like say says said")
        .split(separator: " ").map(String.init))

    /// Lowercase, accents off, letters/digits/inner dots only ("Sklearn.svm," → "sklearn.svm").
    static func norm(_ w: String) -> String {
        let s = w.lowercased().folding(options: .diacriticInsensitive, locale: nil)
        let kept = String(s.unicodeScalars.filter { ("a"..."z").contains($0) || ("0"..."9").contains($0) || $0 == "." }.map(Character.init))
        return kept.trimmingCharacters(in: CharacterSet(charactersIn: "."))
    }

    static func stem(_ w: String) -> String {
        w.count > 4 ? w.replacingOccurrences(of: "(ies|es|s|ing|ed)$", with: "", options: .regularExpression) : w
    }

    /// Spoken word index → page word index, searching from `cursor` (moved past each match). Short and
    /// stop words aren't matched; a longer word not found nearby is looked for anywhere.
    public func match(_ spoken: [String], cursor: inout Int) -> [Int: Int] {
        var map: [Int: Int] = [:]
        for (i, w) in spoken.enumerated() {
            let n = Self.norm(w)
            guard !n.isEmpty, !Self.stop.contains(n), n.count >= 3 || n.contains(where: \.isNumber) else { continue }
            let sn = Self.stem(n)
            var hit = -1
            if cursor < words.count {
                for p in cursor..<min(words.count, cursor + 30) where words[p].n == n || words[p].st == sn { hit = p; break }
            }
            if hit < 0, n.count >= 5 { hit = words.firstIndex { $0.n == n || $0.st == sn } ?? -1 }
            if hit >= 0 { map[i] = hit; cursor = hit + 1 }
        }
        return map
    }

    // MARK: where it is on screen (screen points from the top-left)

    /// The word's bounds, from its text element; nil when the app gives none.
    public func bounds(_ i: Int) -> CGRect? {
        guard words.indices.contains(i) else { return nil }
        let w = words[i]
        return Self.bounds(elements[w.el], CFRange(location: w.loc, length: w.len))
    }

    /// The paragraph holding word `i`: its lines in a text area, or the text element itself; a run of text
    /// inside a paragraph (a link, a bold word) frames the whole paragraph.
    public func block(_ i: Int) -> CGRect? {
        guard words.indices.contains(i) else { return nil }
        let w = words[i], el = elements[w.el], ns = texts[w.el] as NSString
        var para = ns.paragraphRange(for: NSRange(location: w.loc, length: w.len))
        while para.length > 0, let c = Unicode.Scalar(ns.character(at: para.location + para.length - 1)),
              CharacterSet.whitespacesAndNewlines.contains(c) { para.length -= 1 }
        let role: String = AXReader.attr(el, kAXRoleAttribute) ?? ""
        if role == "AXStaticText", let p = Self.paragraph(around: el) { return p }
        if para.length > 0, para.length < ns.length, let r = Self.bounds(el, CFRange(location: para.location, length: para.length)) { return r }
        return AXReader.frame(el) ?? Self.bounds(el, CFRange(location: para.location, length: max(1, para.length)))
    }

    /// The window read is still the one in front.
    public func stillShowing() -> Bool {
        guard let window else { return false }
        let app = AXUIElementCreateApplication(pid)
        AXUIElementSetMessagingTimeout(app, 0.4)
        let focused: AXUIElement? = AXReader.attr(app, kAXFocusedWindowAttribute)
        let main: AXUIElement? = AXReader.attr(app, kAXMainWindowAttribute)
        return [focused, main].contains { $0.map { CFEqual($0, window) } ?? false }
    }

    static func bounds(_ el: AXUIElement, _ range: CFRange) -> CGRect? {
        var r = range
        guard let v = AXValueCreate(.cfRange, &r) else { return nil }
        AXUIElementSetMessagingTimeout(el, 0.4)
        var out: CFTypeRef?
        guard AXUIElementCopyParameterizedAttributeValue(el, kAXBoundsForRangeParameterizedAttribute as CFString, v, &out) == .success,
              let o = out, CFGetTypeID(o) == AXValueGetTypeID() else { return nil }
        var rect = CGRect.zero
        guard AXValueGetValue(o as! AXValue, .cgRect, &rect), rect.width > 0, rect.height > 0 else { return nil }
        return rect
    }

    /// Climbs from a run of text to the paragraph it sits in, while the parent holds only inline text
    /// (text and links) and stays paragraph-sized; nil when it's on its own.
    private static func paragraph(around el: AXUIElement) -> CGRect? {
        var cur = el
        var found: CGRect?
        for _ in 0..<2 {
            guard let parent: AXUIElement = AXReader.attr(cur, kAXParentAttribute),
                  let kids: [AXUIElement] = AXReader.attr(parent, kAXChildrenAttribute), !kids.isEmpty,
                  kids.allSatisfy({ ["AXStaticText", "AXLink"].contains(AXReader.attr($0, kAXRoleAttribute) ?? "") }),
                  let f = AXReader.frame(parent), f.height <= 300 else { break }
            found = f
            cur = parent
        }
        return found ?? AXReader.frame(el)
    }
}
