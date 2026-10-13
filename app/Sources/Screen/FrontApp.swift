import AppKit
import ApplicationServices
import ScreenCaptureKit
import Vision

/// What the host knows about the app in front. Reading anything beyond the
/// window title needs the user's OK (asked in the host app); password fields are
/// never read, and private apps only ever share their name.
struct FrontApp {
    let pid: pid_t
    let name: String
    let bundleID: String
    let icon: NSImage?
    var title: String

    static let privateBundles: Set<String> = [
        "com.apple.Passwords", "com.apple.keychainaccess", "com.apple.MobileSMS", "com.apple.mail",
        "com.1password.1password", "com.agilebits.onepassword7", "com.bitwarden.desktop",
        "com.apple.iBooksX", "com.apple.FaceTime",
    ]
    static let privateTitleWords = ["bank", "chase", "wells fargo", "capital one", "paypal", "venmo",
                                    "credit union", "amex", "american express", "discover card", "robinhood",
                                    "fidelity", "schwab", "password", "1password"]

    var isPrivate: Bool {
        if Self.privateBundles.contains(bundleID) { return true }
        let t = title.lowercased()
        return Self.privateTitleWords.contains { t.contains($0) }
    }

    static func current(excluding ownPID: pid_t = getpid()) -> FrontApp? {
        guard let app = NSWorkspace.shared.frontmostApplication, app.processIdentifier != ownPID else { return nil }
        return FrontApp(app)
    }

    init(_ app: NSRunningApplication) {
        pid = app.processIdentifier
        name = app.localizedName ?? "App"
        bundleID = app.bundleIdentifier ?? ""
        icon = app.icon
        title = AXReader.windowTitle(pid: pid) ?? ""
    }
}

enum ReadMode: String { case text, outline }
