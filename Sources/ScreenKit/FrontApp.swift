import AppKit
import ScreenRules
import ApplicationServices
import ScreenCaptureKit
import Vision

/// What the host knows about the app in front. Reading anything beyond the
/// window title needs the user's OK (asked in the host app); password fields are
/// never read, and private apps only ever share their name.
public struct FrontApp {
    public let pid: pid_t
    public let name: String
    public let bundleID: String
    public let icon: NSImage?
    public var title: String
    public var pageTitle = ""          // a browser's page title, read by `fresh` (the window title usually holds it too)

    static let privateBundles: Set<String> = [
        "com.apple.Passwords", "com.apple.keychainaccess", "com.apple.MobileSMS", "com.apple.mail",
        "com.1password.1password", "com.agilebits.onepassword7", "com.bitwarden.desktop",
        "com.apple.iBooksX", "com.apple.FaceTime",
        "org.keepassxc.keepassxc", "com.lastpass.LastPass", "com.dashlane.dashlanephonefinal", "me.proton.pass.electron",
        "org.whispersystems.signal-desktop", "net.whatsapp.WhatsApp",
    ]
    static let privateTitleWords = ["bank", "chase", "wells fargo", "capital one", "paypal", "venmo",
                                    "credit union", "amex", "american express", "discover card", "robinhood",
                                    "fidelity", "schwab", "password", "1password"]

    public var isPrivate: Bool {
        if Self.privateBundles.contains(bundleID) { return true }
        let t = (title + " " + pageTitle).lowercased()
        return Self.privateTitleWords.contains { t.contains($0) }
    }

    public static func current(excluding ownPID: pid_t = getpid()) -> FrontApp? {
        guard let app = NSWorkspace.shared.frontmostApplication, app.processIdentifier != ownPID else { return nil }
        return FrontApp(app)
    }

    public init(_ app: NSRunningApplication) {
        pid = app.processIdentifier
        name = Safety.sanitize(app.localizedName ?? "App")
        bundleID = app.bundleIdentifier ?? ""
        icon = app.icon
        title = Safety.sanitize(AXReader.windowTitle(pid: pid) ?? "")
    }

    /// The app as it is now, built again from its pid: window title and, in a browser, the page's own title.
    public static func fresh(_ app: NSRunningApplication) -> FrontApp {
        var f = FrontApp(app)
        if browsers.contains(f.bundleID), AXIsProcessTrusted() {
            let ax = AXUIElementCreateApplication(f.pid)
            AXUIElementSetMessagingTimeout(ax, 0.4)
            if let win: AXUIElement = AXReader.attr(ax, kAXFocusedWindowAttribute),
               let t: String = AXReader.webArea(in: win).flatMap({ AXReader.attr($0, kAXTitleAttribute) }) { f.pageTitle = Safety.sanitize(t) }
        }
        return f
    }
}

public enum ReadMode: String { case text, outline }

extension FrontApp {
    /// Browsers: their page address goes along with the title (scheme, host and path; no query).
    public static let browsers: Set<String> = ["company.thebrowser.dia", "company.thebrowser.Browser", "com.google.Chrome",
                                        "com.apple.Safari", "org.mozilla.firefox", "com.microsoft.edgemac",
                                        "com.brave.Browser", "com.operasoftware.Opera", "com.vivaldi.Vivaldi"]

    /// The address of the page in the focused browser window, from its web area (no screen read).
    public static func pageURL(pid: pid_t) -> String? {
        guard AXIsProcessTrusted() else { return nil }
        let app = AXUIElementCreateApplication(pid)
        AXUIElementSetMessagingTimeout(app, 0.4)
        guard let win: AXUIElement = AXReader.attr(app, kAXFocusedWindowAttribute) else { return nil }
        return AXReader.webArea(in: win).flatMap(address)
    }

    /// A web page's address without its query, fragment or login (they can carry tokens).
    static func address(_ page: AXUIElement) -> String? {
        guard let u: URL = AXReader.attr(page, kAXURLAttribute), var c = URLComponents(url: u, resolvingAgainstBaseURL: false),
              ["http", "https"].contains(c.scheme ?? "") else { return nil }
        c.query = nil; c.fragment = nil; c.user = nil; c.password = nil
        return c.string
    }
}
