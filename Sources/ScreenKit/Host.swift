import AppKit
import ScreenRules

/// A question the tools put to the person before they act: a title, the words under it and the answers to pick from.
public struct ScreenAsk {
    public var title: String
    public var detail: String
    public var options: [(key: String, label: String)]
    public var enterKey: String
    public var mono = false        // the detail is text from the model or a session: monospaced, whole, scrolling
    public init(title: String, detail: String, options: [(key: String, label: String)], enterKey: String, mono: Bool = false) {
        self.title = title; self.detail = detail; self.options = options; self.enterKey = enterKey; self.mono = mono
    }
}

/// What one tool call came to: the text for the model, whether it failed, and a screenshot (base64 JPEG) when it took one.
public struct ToolResult {
    public var text: String
    public var isError = false
    public var imageBase64: String? = nil
    public init(text: String, isError: Bool = false, imageBase64: String? = nil) {
        self.text = text; self.isError = isError; self.imageBase64 = imageBase64
    }
}

/// How a guided wait ended: the user clicked the element, skipped the step, or stopped the guide.
public enum ClickWait { case clicked, skipped, stopped }

/// What the screen tools need from whoever hosts them: cards and their answers, notes, the status text, the navigate
/// spotlight, and the spoken explain. The tools decide when to ask (`ScreenRules.Safety`); the host only shows the card
/// and returns the key picked, so it has no way to skip a check.
@MainActor
public protocol ScreenHost: AnyObject {
    func ask(_ card: ScreenAsk) async -> String        // a card, queued; the key of the option picked
    func note(_ text: String)                          // a note line in the chat
    func setStatus(_ state: String, _ kind: String)    // the read meter's text
    func setBusy(_ busy: Bool)
    func spotlight(_ frame: CGRect) -> Bool            // false when nothing showed (host closed)
    func pointer(_ on: Bool)                           // a pointer gesture runs: the host lets clicks through
    func waitStep() async                              // stop after each point (spoken output)
    func blip()                                        // a soft blip: the answer was no
    var spokenTurn: Bool { get }                         // the turn in progress is spoken
    func explain(_ index: TextIndex)                   // a spoken read's text, for the explain frame
    func didRead(_ mode: String, tokens: Int, ms: Int) // what the turn's last read cost, for the metrics
    func screenSize(containing cg: CGRect) -> CGSize?  // the size of the screen holding most of an Accessibility (CG) frame; nil: none
    var guided: Bool { get }                           // Guided mode: a press or click is the user's, not the tool's
    func waitForClick(on cgFrame: CGRect, what: String) async -> ClickWait    // rings the frame and waits for the user's own click in it
}

public extension ScreenHost {
    var guided: Bool { false }
    func waitForClick(on cgFrame: CGRect, what: String) async -> ClickWait { .clicked }
}
