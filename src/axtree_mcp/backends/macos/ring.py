# pyright: reportAttributeAccessIssue=false
"""The ring itself: a small program the server starts to draw one ring and then exit.

    python -m axtree_mcp.backends.macos.ring X Y W H SECONDS     draw it on screen
    python -m axtree_mcp.backends.macos.ring --png PATH          draw a sample into a PNG file

The window is borderless, transparent and click-through. It never becomes the key or main window
and the program is an accessory app, so it takes no focus and no keyboard and shows no Dock icon.
The ring is 3 points wide, in the system accent colour, with a 6 point corner radius, and its inner
edge is 4 points outside the element's frame. It fades in and out over 150 ms unless Reduce Motion
is on."""

import sys

import AppKit
import Foundation

GAP, LINE, RADIUS, FADE = 4.0, 3.0, 6.0, 0.15
OUT = GAP + LINE  # how far the window reaches beyond the element


class RingView(AppKit.NSView):
    def isOpaque(self):
        return False

    def drawRect_(self, _rect):
        inset = LINE / 2  # the stroke is centred on the path, so keep it inside the window
        box = Foundation.NSInsetRect(self.bounds(), inset, inset)
        path = AppKit.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(box, RADIUS, RADIUS)
        path.setLineWidth_(LINE)
        AppKit.NSColor.controlAccentColor().setStroke()
        path.stroke()


class RingWindow(AppKit.NSPanel):
    def canBecomeKeyWindow(self):
        return False

    def canBecomeMainWindow(self):
        return False


def window_for(x: float, y: float, w: float, h: float) -> AppKit.NSWindow:
    """A window around the screen frame (x, y, w, h), measured from the top left of the main
    screen as the accessibility API does."""
    top = AppKit.NSScreen.screens()[0].frame().size.height
    rect = ((x - OUT, top - (y + h) - OUT), (w + 2 * OUT, h + 2 * OUT))
    style = AppKit.NSWindowStyleMaskBorderless | AppKit.NSWindowStyleMaskNonactivatingPanel
    win = RingWindow.alloc().initWithContentRect_styleMask_backing_defer_(
        rect, style, AppKit.NSBackingStoreBuffered, False
    )
    win.setOpaque_(False)
    win.setBackgroundColor_(AppKit.NSColor.clearColor())
    win.setHasShadow_(False)
    win.setIgnoresMouseEvents_(True)
    win.setLevel_(AppKit.NSStatusWindowLevel)
    win.setReleasedWhenClosed_(False)
    win.setCollectionBehavior_(
        AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces
        | AppKit.NSWindowCollectionBehaviorStationary
        | AppKit.NSWindowCollectionBehaviorIgnoresCycle
        | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary
    )
    win.setContentView_(RingView.alloc().initWithFrame_(((0, 0), rect[1])))
    return win


def fade(win: AppKit.NSWindow, to: float) -> None:
    def go(context) -> None:
        context.setDuration_(FADE)
        win.animator().setAlphaValue_(to)

    AppKit.NSAnimationContext.runAnimationGroup_completionHandler_(go, None)


def show(x: float, y: float, w: float, h: float, seconds: float) -> None:
    app = AppKit.NSApplication.sharedApplication()
    app.setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)
    win = window_for(x, y, w, h)
    still = AppKit.NSWorkspace.sharedWorkspace().accessibilityDisplayShouldReduceMotion()
    win.setAlphaValue_(1.0 if still else 0.0)
    win.orderFrontRegardless()  # in front of the other windows, without activating anything
    if not still:
        fade(win, 1.0)

    def leave(_timer) -> None:
        app.terminate_(None)

    def start_leaving(_timer) -> None:
        if still:
            leave(None)
            return
        fade(win, 0.0)
        Foundation.NSTimer.scheduledTimerWithTimeInterval_repeats_block_(FADE + 0.05, False, leave)

    Foundation.NSTimer.scheduledTimerWithTimeInterval_repeats_block_(
        max(0.2, seconds), False, start_leaving
    )
    print("ready", flush=True)
    app.run()


def sample_png(path: str) -> None:
    """The ring around a mock button on a plain background, for looking at."""
    w, h, b = 240.0, 130.0, (70.0, 50.0, 100.0, 30.0)
    holder = AppKit.NSView.alloc().initWithFrame_(((0, 0), (w, h)))
    base = AppKit.NSBox.alloc().initWithFrame_(((0, 0), (w, h)))
    base.setBoxType_(AppKit.NSBoxCustom)
    base.setBorderWidth_(0)
    base.setFillColor_(AppKit.NSColor.windowBackgroundColor())
    button = AppKit.NSButton.alloc().initWithFrame_(((b[0], b[1]), (b[2], b[3])))
    button.setTitle_("Pay now")
    button.setBezelStyle_(AppKit.NSBezelStyleRounded)
    ring = RingView.alloc().initWithFrame_(
        ((b[0] - OUT, b[1] - OUT), (b[2] + 2 * OUT, b[3] + 2 * OUT))
    )
    for view in (base, button, ring):
        holder.addSubview_(view)
    rep = holder.bitmapImageRepForCachingDisplayInRect_(holder.bounds())
    holder.cacheDisplayInRect_toBitmapImageRep_(holder.bounds(), rep)
    data = rep.representationUsingType_properties_(AppKit.NSBitmapImageFileTypePNG, {})
    data.writeToFile_atomically_(path, True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--png"]:
        AppKit.NSApplication.sharedApplication()
        sample_png(sys.argv[2])
    else:
        x, y, w, h, seconds = (float(a) for a in sys.argv[1:6])
        show(x, y, w, h, seconds)
