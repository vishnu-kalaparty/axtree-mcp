import AppKit
import ScreenRules
import ApplicationServices
import ScreenCaptureKit
import Vision

/// Short names (e1, e2 …) for the buttons, links and fields in a read, so Claude can say "press e12". A name belongs
/// to one element for the whole chat, in outline and text reads alike: an unchanged window diffs to nothing, and a
/// name never moves to another element (a control the page draws anew gets a new name).
public final class RefTable: @unchecked Sendable {
    struct Key: Hashable {               // the same element however often it is fetched
        let el: AXUIElement
        static func == (a: Key, b: Key) -> Bool { CFEqual(a.el, b.el) }
        func hash(into h: inout Hasher) { h.combine(CFHash(el)) }
    }
    public init() {}
    private var ids: [Key: String] = [:]
    private var next = 1                         // never reset, so an old name can't come back on another element
    @_spi(Raw) public private(set) var elements: [String: AXUIElement] = [:]      // named in the last read
    private(set) var known: [String: AXUIElement] = [:]         // named in any read since the app came in front
    public private(set) var labels: [String: String] = [:]
    private(set) var pid: pid_t = 0

    func begin(pid: pid_t) {
        // shortcut: names are kept until another app is read; past 5,000 (an hour of feed scrolling) they start over
        if pid != self.pid || ids.count > 5000 { forget(); self.pid = pid }
        elements = [:]
    }

    func id(_ el: AXUIElement, kind: String, label: String) -> String {
        let key = Key(el: el)
        let id = ids[key] ?? { let v = "e\(next)"; next += 1; ids[key] = v; return v }()
        elements[id] = el
        known[id] = el
        labels[id] = "\(kind) “\(Safety.sanitize(label).prefix(60))”"
        return id
    }

    func forget() { ids = [:]; elements = [:]; known = [:]; labels = [:]; pid = 0 }
}
