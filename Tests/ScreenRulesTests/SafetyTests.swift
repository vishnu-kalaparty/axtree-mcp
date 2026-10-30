import Foundation
import Testing
import ScreenRules

private let long = String(repeating: "x", count: 70) + " submit"

@Suite struct SafetyTests {
    @Test(arguments: ["Send", "Sub\u{200B}mit", "Sub\u{00AD}mit", "Ѕend", "\u{FF33}end", "Submit application", long,
                      "送信", "メール送信", "发送", "提交", "Enviar", "Senden", "Envoyer", "Löschen",
                      "Eliminar", "Supprimer", "Authorize", "Allow", "Approve", "Accept", "Subscribe", "Donate", "Install",
                      "Finish", "Move to Trash", "Empty Trash", "Erase", "Don't Save", "Don’t Save", "Confirm", "Order", "Delete"])
    func finalLabelsAsk(label: String) {
        #expect(Safety.isFinal(label))
    }

    @Test(arguments: ["Pay", "Pay now", "Buy", "BUY NOW", "Purchase", "Checkout", "Check  out", "Place order", "Complete order", "Transfer",
                      "Send money", "Trade", "Sell", "Withdraw", "Pay\u{2060}ment pay", "Ѕell", "付款", "支付", "Payer", "Pagar", "Bezahlen", "Kaufen", "Comprar",
                      "Place your order", "Payment", "payments", "Make payment", "Submit payment", "購入", "お支払い", "결제", "구매하기"])
    func moneyLabelsAreDenied(label: String) {
        #expect(Safety.isMoney(label))
    }

    @Test(arguments: ["Send", "Submit", "Apply", "Delete", "Next", "Payment history", "Payments settings", "Make a note", "Trader Joe's", "Order", "Cancel", "Sending…"])
    func otherLabelsAreNotMoney(label: String) {
        #expect(!Safety.isMoney(label))
    }

    @Test(arguments: [("a", true), ("A", true), ("shift+a", true), ("1", true), ("cmd+v", true), ("space", false), ("tab", false), ("return", false),
                      ("cmd+c", false), ("cmd+a", false), ("ctrl+a", false), ("shift+tab", false), ("escape", false)])
    func keysThatTypeText(combo: String, types: Bool) {
        #expect(Safety.keyTypesText(combo) == types)
    }

    @Test(arguments: ["Next", "Cancel", "Done", "Sending…", "Submitted", "Back", "Disconnect"])
    func otherLabelsDoNotAsk(label: String) {
        #expect(!Safety.isFinal(label))
    }

    @Test(arguments: [("cmd+return", true), ("shift+enter", true), ("ctrl+j", true), ("ctrl+m", true), ("cmd+backspace", true),
                      ("cmd+delete", true), ("a", false), ("cmd+a", false), ("ctrl+a", false), ("delete", false), ("tab", false)])
    func keysThatAlwaysAsk(combo: String, always: Bool) {
        #expect((Safety.keyRisk(combo) == .always) == always)
    }

    @Test(arguments: ["return", "enter", "space"])
    func bareKeysAskByFocus(combo: String) {
        #expect(Safety.keyRisk(combo) == .byFocus)
    }

    @Test(arguments: [("https://example.com/a?b=1", true), ("https://example.com/a#x", true), ("http://localhost:3000/", true),
                      ("http://127.0.0.1/", true), ("http://192.168.1.5/", true), ("http://10.0.0.2/", true),
                      ("http://172.20.0.1/", true), ("http://169.254.169.254/", true), ("http://[::1]/", true),
                      ("http://2130706433/", true), ("http://printer.local/", true), ("https://other.com/", true),
                      ("https://example.com/a/b", false), ("http://172.32.0.1/", true),
                      ("https://example.com/" + String(repeating: "a/", count: 31), true),
                      ("https://example.com/docs/how-to-build-a-secure-system-today", false),
                      ("https://example.com/r/aGVsbG8gd29ybGQgc2VjcmV0IGRhdGE", true),
                      ("https://example.com/x/9f86d081884c7d659a2feaa0c55ad015a3bf4f1b", true),
                      ("https://example.com/u/123e4567-e89b-12d3-a456-426614174000", true),
                      ("https://example.com/p/xkcdqwrtpzmnbvcxzlkjh", true),
                      ("https://example.com/blog/internationalization", false)])
    func linksThatAsk(url: String, asks: Bool) {
        #expect((Safety.urlRisk(URL(string: url)!, pageHost: "example.com") != nil) == asks)
    }

    @Test func linkWithNoPageInFrontAsks() {
        #expect(Safety.urlRisk(URL(string: "https://example.com/")!, pageHost: nil) != nil)
    }

    @Test func sanitizeDropsHiddenCharactersAndTagMarks() {
        #expect(Safety.sanitize("a\u{200B}b\u{E0041}\"<c>") == "ab'‹c›")
    }

    @Test func controlsEscAndEndOfPasteGo() { #expect(Safety.stripControls("a\u{1b}[201~b\u{1b}c") == "a[201~bc") }
    @Test func controlsNewlineAndTabStay() { #expect(Safety.stripControls("a\nb\tc") == "a\nb\tc") }
    @Test func controlsC0DelAndC1Go() { #expect(Safety.stripControls("a\u{0}\u{7}\u{8}\r\u{7F}\u{9B}b") == "ab") }
    @Test func controlsTextAndEmojiStay() { #expect(Safety.stripControls("héllo 日本 👍") == "héllo 日本 👍") }
    @Test func controlsNoneKeptOnACard() { #expect(Safety.stripControls("a\nb", keep: []) == "ab") }
}
