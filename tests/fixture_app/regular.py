"""A bare regular app with one window, for the test that an app opened late is seen. It is put in
front of nothing and takes no focus. Stop it with terminate()."""

import AppKit

app = AppKit.NSApplication.sharedApplication()
app.setActivationPolicy_(AppKit.NSApplicationActivationPolicyRegular)
win = AppKit.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
    ((100, 100), (240, 120)), AppKit.NSWindowStyleMaskTitled, AppKit.NSBackingStoreBuffered, False
)
win.orderFront_(None)
print("ready", flush=True)
app.run()
