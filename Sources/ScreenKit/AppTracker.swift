import AppKit
import ApplicationServices

/// The app the user worked in last, other than a terminal, Claude and the host app itself: what the "screen" add-on
/// works on when a Claude Code session in a terminal asks. Follows app switches (a notification, no polling).
@MainActor
public enum AppTracker {
    /// Where Claude Code itself runs: never the target.
    public static let hosts: Set<String> = [
        "com.googlecode.iterm2", "com.apple.Terminal", "dev.warp.Warp-Stable", "dev.warp.Warp", "com.mitchellh.ghostty",
        "net.kovidgoyal.kitty", "org.alacritty", "io.alacritty", "com.github.wez.wezterm", "co.zeit.hyper",
        "com.anthropic.claudefordesktop",
    ]
    private static var last: pid_t?
    private static var observer: NSObjectProtocol?

    public static func start() {
        guard observer == nil else { return }
        note(NSWorkspace.shared.frontmostApplication)
        observer = NSWorkspace.shared.notificationCenter.addObserver(
            forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main) { n in
            let a = n.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication
            MainActor.assumeIsolated { note(a) }
        }
    }

    private static func note(_ a: NSRunningApplication?) {
        guard let a, a.processIdentifier != getpid(), a.activationPolicy == .regular,
              !hosts.contains(a.bundleIdentifier ?? "") else { return }
        last = a.processIdentifier
    }

    /// The app called `name` (its name or bundle ID) if it's running, else the one used last. nil: neither.
    @_spi(Raw) public static func target(named name: String?) -> NSRunningApplication? {
        if let name {
            let n = name.lowercased()
            let apps = NSWorkspace.shared.runningApplications.filter { $0.activationPolicy == .regular && $0.processIdentifier != getpid() }
            return apps.first { $0.localizedName?.lowercased() == n || $0.bundleIdentifier?.lowercased() == n }
                ?? apps.first { ($0.localizedName?.lowercased() ?? "").hasPrefix(n) }
        }
        if let last, let a = NSRunningApplication(processIdentifier: last), !a.isTerminated { return a }
        return topWindowApp()          // no switch seen yet (just started) or it quit: the frontmost window's app
    }

    /// The app owning the frontmost normal window, terminals and the host app aside (window order needs no permission).
    private static func topWindowApp() -> NSRunningApplication? {
        guard let windows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]]
        else { return nil }
        for w in windows where (w[kCGWindowLayer as String] as? Int) == 0 {
            guard let pid = w[kCGWindowOwnerPID as String] as? pid_t, pid != getpid(),
                  let a = NSRunningApplication(processIdentifier: pid), a.activationPolicy == .regular,
                  !hosts.contains(a.bundleIdentifier ?? "") else { continue }
            return a
        }
        return nil
    }

    /// The names of the apps a session can name (for a helpful error).
    static func runningNames() -> String {
        NSWorkspace.shared.runningApplications
            .filter { $0.activationPolicy == .regular && $0.processIdentifier != getpid() }
            .compactMap(\.localizedName).sorted().prefix(20).joined(separator: ", ")
    }

    /// Brings the app forward (keys and the pointer must land in it, not in the terminal) and waits until it is.
    @_spi(Raw) public static func bringForward(_ a: NSRunningApplication) async {
        guard !a.isActive else { return }
        if !a.activate() {       // a background app may not be allowed to activate another: Accessibility can
            AXUIElementSetAttributeValue(AXUIElementCreateApplication(a.processIdentifier), kAXFrontmostAttribute as CFString, kCFBooleanTrue)
        }
        for _ in 0..<20 where !a.isActive { try? await Task.sleep(nanoseconds: 50_000_000) }
        try? await Task.sleep(nanoseconds: 150_000_000)        // its window comes up
    }
}
