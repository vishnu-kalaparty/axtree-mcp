"""A small AppKit window with known controls, for the macOS tests.

It never takes keyboard focus and never comes in front of the user's work: an accessory app,
ordered front without activating. Run it as a subprocess; stop it with terminate()."""

import AppKit
import objc
import WebKit
from Foundation import NSObject

ROWS = 500
PAGE_ROWS = 40
PAGE = """<html><body>
<h1>Guide</h1>
<p>The first paragraph of the article.</p>
<p>The second paragraph of the article.</p>
<a href="#more">Read more</a>
<input id="who" type="text" aria-label="Web name" placeholder="Web name">
<button onclick="bump()">Web send</button>
<button>Web pay now</button>
<p id="c">Web sent: 0</p>
<table>__ROWS__</table>
<script>var n = 0; function bump() { n += 1; c.textContent = 'Web sent: ' + n; }</script>
</body></html>""".replace(
    "__ROWS__", "".join(f"<tr><td>Cell {i}</td></tr>" for i in range(PAGE_ROWS))
)


class Rows(NSObject):
    def numberOfRowsInTableView_(self, table):
        return ROWS

    def tableView_objectValueForTableColumn_row_(self, table, column, row):
        return f"Row {row}"


class Controller(NSObject):
    counter = 0
    label = objc.ivar()
    menu_label = objc.ivar()

    @objc.IBAction
    def send_(self, sender):
        self.counter += 1
        self.label.setStringValue_(f"Sent: {self.counter}")

    @objc.IBAction
    def pay_(self, sender):
        pass

    @objc.IBAction
    def menu_(self, sender):
        self.menu_label.setStringValue_(f"Menu: {sender.title()}")

    @objc.IBAction
    def sheet_(self, sender):
        win = sender.window()
        sheet = AppKit.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            ((0, 0), (300, 140)),
            AppKit.NSWindowStyleMaskTitled,
            AppKit.NSBackingStoreBuffered,
            False,
        )
        box = sheet.contentView()
        box.addSubview_(text("Sheet message", (20, 70, 260, 24), label=True))
        box.addSubview_(text("Delete 3 files?", (20, 95, 260, 24), label=True))
        close = button("Close sheet", (20, 20, 120, 28), self, "closeSheet:")
        box.addSubview_(close)
        box.addSubview_(button("OK", (160, 20, 100, 28), self, "closeSheet:"))
        self.sheet = sheet
        win.beginSheet_completionHandler_(sheet, None)

    @objc.IBAction
    def closeSheet_(self, sender):
        self.sheet.sheetParent().endSheet_(self.sheet)


def text(value, frame, label=False, secure=False):
    cls = AppKit.NSSecureTextField if secure else AppKit.NSTextField
    f = cls.alloc().initWithFrame_(((frame[0], frame[1]), (frame[2], frame[3])))
    f.setStringValue_(value)
    if label:
        f.setEditable_(False)
        f.setBordered_(False)
        f.setDrawsBackground_(False)
    return f


def button(title, frame, target, action, kind=AppKit.NSButtonTypeMomentaryPushIn):
    b = AppKit.NSButton.alloc().initWithFrame_(((frame[0], frame[1]), (frame[2], frame[3])))
    b.setTitle_(title)
    b.setButtonType_(kind)
    b.setBezelStyle_(AppKit.NSBezelStyleRounded)
    if target is not None:
        b.setTarget_(target)
        b.setAction_(action)
    return b


def main() -> None:
    app = AppKit.NSApplication.sharedApplication()
    app.setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)
    ctl = Controller.alloc().init()
    rows = Rows.alloc().init()
    win = AppKit.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
        ((200, 200), (1040, 640)),
        AppKit.NSWindowStyleMaskTitled | AppKit.NSWindowStyleMaskClosable,
        AppKit.NSBackingStoreBuffered,
        False,
    )
    win.setTitle_("Fixture")
    v = win.contentView()
    ctl.label = text("Sent: 0", (20, 600, 200, 24), label=True)
    ctl.label.setAccessibilityIdentifier_("counter")
    v.addSubview_(ctl.label)
    ctl.menu_label = text("Menu: none", (240, 600, 200, 24), label=True)
    ctl.menu_label.setAccessibilityIdentifier_("menu")
    v.addSubview_(ctl.menu_label)
    menubar = AppKit.NSMenu.alloc().init()
    for title, entries in (("Fixture", ["About Fixture"]), ("File", ["Do thing", "Pay now"])):
        top = AppKit.NSMenuItem.alloc().init()
        sub = AppKit.NSMenu.alloc().initWithTitle_(title)
        for entry in entries:
            item = sub.addItemWithTitle_action_keyEquivalent_(entry, "menu:", "")
            item.setTarget_(ctl)
            if entry == "Do thing":  # a shortcut, for the tests that rate it
                item.setKeyEquivalent_("d")
                item.setKeyEquivalentModifierMask_(
                    AppKit.NSEventModifierFlagShift | AppKit.NSEventModifierFlagCommand
                )
        top.setSubmenu_(sub)
        menubar.addItem_(top)
    app.setMainMenu_(menubar)
    first = text("", (20, 565, 220, 24))
    first.setPlaceholderString_("Name")
    first.setAccessibilityLabel_("Name")
    second = text("", (260, 565, 220, 24))
    second.setAccessibilityLabel_("Notes")
    secret = text("hunter2", (20, 530, 220, 24), secure=True)
    secret.setAccessibilityLabel_("Password")
    card = text("4111111111111111", (260, 530, 220, 24))
    card.setAccessibilityLabel_("Card number")
    v.addSubview_(card)
    for view in (first, second, secret):
        v.addSubview_(view)
    check = button("Wrap", (20, 495, 120, 24), None, None, AppKit.NSButtonTypeSwitch)
    v.addSubview_(check)
    slider = AppKit.NSSlider.alloc().initWithFrame_(((160, 495), (200, 24)))
    slider.setMinValue_(0)
    slider.setMaxValue_(100)
    slider.setDoubleValue_(20)
    slider.setAccessibilityLabel_("Quality")
    v.addSubview_(slider)
    popup = AppKit.NSPopUpButton.alloc().initWithFrame_pullsDown_(((380, 495), (120, 26)), False)
    popup.addItemsWithTitles_(["PDF", "PNG"])
    popup.setAccessibilityLabel_("Format")
    v.addSubview_(popup)
    for title, x, act in (
        ("Send", 20, "send:"),
        ("Pay now", 130, "pay:"),
        ("Open sheet", 260, "sheet:"),
    ):
        v.addSubview_(button(title, (x, 455, 110, 28), ctl, act))
    scroll = AppKit.NSScrollView.alloc().initWithFrame_(((20, 20), (480, 420)))
    scroll.setHasVerticalScroller_(True)
    table = AppKit.NSTableView.alloc().initWithFrame_(((0, 0), (480, 420)))
    col = AppKit.NSTableColumn.alloc().initWithIdentifier_("c")
    col.setWidth_(440)
    table.addTableColumn_(col)
    table.setDataSource_(rows)
    table.setAccessibilityLabel_("Rows")
    context = AppKit.NSMenu.alloc().initWithTitle_("Row")
    for entry in ("Rename row", "Delete row"):
        context.addItemWithTitle_action_keyEquivalent_(entry, "menu:", "").setTarget_(ctl)
    table.setMenu_(context)  # the menu a right click on a row opens
    scroll.setDocumentView_(table)
    v.addSubview_(scroll)
    web = WebKit.WKWebView.alloc().initWithFrame_configuration_(
        ((520, 20), (500, 600)), WebKit.WKWebViewConfiguration.alloc().init()
    )
    web.loadHTMLString_baseURL_(PAGE, None)
    v.addSubview_(web)
    win.setReleasedWhenClosed_(False)
    win.orderFrontRegardless()
    print("ready", flush=True)
    app.run()


if __name__ == "__main__":
    main()
