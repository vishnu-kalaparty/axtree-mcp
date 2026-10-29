import AppKit
import ApplicationServices

/// Change notices from an app, for knowing when a page has stopped changing after an action. One observer per app
/// pid, made on first use and removed when the app quits; nothing runs at rest (the notices arrive on the main run loop).
@_spi(Raw) public final class ScreenEvents: @unchecked Sendable {
    public static let shared = ScreenEvents()
    private static let names = [kAXValueChangedNotification, kAXFocusedUIElementChangedNotification, "AXLayoutChanged",
                                kAXCreatedNotification, kAXUIElementDestroyedNotification, "AXLoadComplete"]
    private let lock = NSLock()
    private var observers: [pid_t: AXObserver] = [:]
    private var last: [pid_t: Double] = [:]
    private var quitWatch: NSObjectProtocol?

    /// Watching `pid` (started now if not yet); false when the app gives no observer.
    public func watch(_ pid: pid_t) -> Bool {
        lock.lock(); defer { lock.unlock() }
        if observers[pid] != nil { return true }
        var obs: AXObserver?
        let callback: AXObserverCallback = { _, _, _, refcon in
            ScreenEvents.shared.stamp(pid_t(Int(bitPattern: refcon)))
        }
        guard AXObserverCreate(pid, callback, &obs) == .success, let obs else { return false }
        let app = AXUIElementCreateApplication(pid), ref = UnsafeMutableRawPointer(bitPattern: Int(pid))
        let added = Self.names.filter { AXObserverAddNotification(obs, app, $0 as CFString, ref) == .success }
        guard !added.isEmpty else { return false }
        CFRunLoopAddSource(CFRunLoopGetMain(), AXObserverGetRunLoopSource(obs), .commonModes)
        observers[pid] = obs
        if quitWatch == nil {
            quitWatch = NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didTerminateApplicationNotification, object: nil, queue: .main) { n in
                if let app = n.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication { ScreenEvents.shared.drop(app.processIdentifier) }
            }
        }
        return true
    }

    /// When the last notice from `pid` came (system uptime seconds), 0 before any.
    public func lastEvent(_ pid: pid_t) -> Double { lock.lock(); defer { lock.unlock() }; return last[pid] ?? 0 }

    private func stamp(_ pid: pid_t) { lock.lock(); last[pid] = ProcessInfo.processInfo.systemUptime; lock.unlock() }

    private func drop(_ pid: pid_t) {
        lock.lock(); defer { lock.unlock() }
        if let obs = observers.removeValue(forKey: pid) { CFRunLoopRemoveSource(CFRunLoopGetMain(), AXObserverGetRunLoopSource(obs), .commonModes) }
        last[pid] = nil
    }
}
