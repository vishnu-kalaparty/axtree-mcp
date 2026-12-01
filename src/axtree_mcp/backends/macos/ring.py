# pyright: reportAttributeAccessIssue=false
"""The ring itself: a small program the server starts to draw one ring and then exit.

    python -m axtree_mcp.backends.macos.ring X Y W H SECONDS [WX WY WW WH]   draw it on screen

The window is borderless, transparent and click-through. It never becomes the key or main window
and the program is an accessory app, so it takes no focus and no keyboard and shows no Dock icon.
The ring is 3 points wide, in the system accent colour, with a 6 point corner radius, and its inner
edge is 4 points outside the element's frame. It fades in and out on an ease-in-out curve, over
RING_FADE, or over the shorter RING_FADE_PLAIN when Reduce Motion or Reduce Transparency is on.
Nothing appears or disappears in a single frame.

Behind the ring the window that holds the element (WX WY WW WH, when given) blurs for a
moment: a second window of the same kind, holding a public visual-effect view with a clear hole
around the element and the ring. Other windows, apps and screens are untouched. Without a window
frame there is no blur.
It fades in over BLUR_IN, holds for BLUR_HOLD and fades out over BLUR_OUT. With Reduce Motion or
Reduce Transparency on there is no blur. If the blur cannot be made, the ring still draws."""

import sys

import AppKit
import Foundation
import Quartz

GAP, LINE, RADIUS = 4.0, 3.0, 6.0
RING_FADE, RING_FADE_PLAIN = 0.25, 0.12  # seconds: the ring's fade, and with the blur switched off
OUT = GAP + LINE  # how far the window reaches beyond the element
BLUR_IN, BLUR_HOLD, BLUR_OUT = 0.3, 0.5, 0.4  # seconds: a slow fade in, a hold, a slow fade out
BLUR_PEAK = 1.0  # the blur window's opacity at its peak: the full blur, nothing sharp behind it
TINT, GLOSS = 0.38, 0.10  # how dark the grey over the blur is, and how bright its top sheen is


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


def fade(win: AppKit.NSWindow, to: float, seconds: float) -> None:
    def go(context) -> None:
        context.setDuration_(seconds)
        context.setTimingFunction_(
            Quartz.CAMediaTimingFunction.functionWithName_(
                Quartz.kCAMediaTimingFunctionEaseInEaseOut
            )
        )
        win.animator().setAlphaValue_(to)

    AppKit.NSAnimationContext.runAnimationGroup_completionHandler_(go, None)


Rect = tuple[float, float, float, float]


def blur_window(x: float, y: float, w: float, h: float, win: Rect) -> AppKit.NSWindow:
    """A click-through window over the window `win` that holds the element (x, y, w, h), both
    measured from the top left of the main screen. A visual-effect view blurs what is behind it,
    and its mask leaves a clear hole around the element and the ring, with the ring's corner
    radius."""
    top = AppKit.NSScreen.screens()[0].frame().size.height
    frame = ((win[0], top - (win[1] + win[3])), (win[2], win[3]))
    hole = (
        (x - OUT - win[0], (win[1] + win[3]) - (y + h) - OUT),
        (w + 2 * OUT, h + 2 * OUT),
    )
    size = frame[1]

    def draw(_rect) -> bool:
        AppKit.NSColor.blackColor().setFill()
        AppKit.NSBezierPath.fillRect_(((0, 0), size))
        AppKit.NSGraphicsContext.currentContext().setCompositingOperation_(
            AppKit.NSCompositingOperationClear
        )
        AppKit.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(hole, RADIUS, RADIUS).fill()
        return True

    win = RingWindow.alloc().initWithContentRect_styleMask_backing_defer_(
        frame,
        AppKit.NSWindowStyleMaskBorderless | AppKit.NSWindowStyleMaskNonactivatingPanel,
        AppKit.NSBackingStoreBuffered,
        False,
    )
    win.setOpaque_(False)
    win.setBackgroundColor_(AppKit.NSColor.clearColor())
    win.setHasShadow_(False)
    win.setIgnoresMouseEvents_(True)
    win.setLevel_(AppKit.NSFloatingWindowLevel)  # under the ring, over ordinary windows
    win.setReleasedWhenClosed_(False)
    win.setCollectionBehavior_(
        AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces
        | AppKit.NSWindowCollectionBehaviorStationary
        | AppKit.NSWindowCollectionBehaviorIgnoresCycle
        | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary
    )
    view = AppKit.NSVisualEffectView.alloc().initWithFrame_(((0, 0), size))
    view.setBlendingMode_(AppKit.NSVisualEffectBlendingModeBehindWindow)
    view.setMaterial_(AppKit.NSVisualEffectMaterialHUDWindow)  # a dark grey blur, never a white one
    view.setState_(AppKit.NSVisualEffectStateActive)
    view.setAppearance_(AppKit.NSAppearance.appearanceNamed_(AppKit.NSAppearanceNameVibrantDark))
    view.setMaskImage_(AppKit.NSImage.imageWithSize_flipped_drawingHandler_(size, False, draw))

    def shade(_rect) -> bool:
        """A dark grey over the blur with a faint sheen at the top, and the same clear hole."""
        AppKit.NSColor.colorWithCalibratedWhite_alpha_(0.06, TINT).setFill()
        AppKit.NSBezierPath.fillRect_(((0, 0), size))
        sheen = AppKit.NSGradient.alloc().initWithStartingColor_endingColor_(
            AppKit.NSColor.colorWithCalibratedWhite_alpha_(1.0, 0.0),
            AppKit.NSColor.colorWithCalibratedWhite_alpha_(1.0, GLOSS),
        )
        sheen.drawInRect_angle_(((0, size[1] * 0.55), (size[0], size[1] * 0.45)), 90.0)
        AppKit.NSGraphicsContext.currentContext().setCompositingOperation_(
            AppKit.NSCompositingOperationClear
        )
        AppKit.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(hole, RADIUS, RADIUS).fill()
        return True

    over = AppKit.NSImageView.alloc().initWithFrame_(((0, 0), size))
    over.setImageScaling_(AppKit.NSImageScaleNone)
    over.setImage_(AppKit.NSImage.imageWithSize_flipped_drawingHandler_(size, False, shade))
    view.addSubview_(over)
    win.setContentView_(view)
    return win


def reduced() -> bool:
    """Reduce Motion or Reduce Transparency is on: no blur, and a short plain fade."""
    workspace = AppKit.NSWorkspace.sharedWorkspace()
    return bool(
        workspace.accessibilityDisplayShouldReduceMotion()
        or workspace.accessibilityDisplayShouldReduceTransparency()
    )


def show_blur(x: float, y: float, w: float, h: float, win: Rect | None) -> AppKit.NSWindow | None:
    """Start the blur over the element's window; None when there is no window frame, when it is
    off (Reduce Motion or Reduce Transparency) or when it failed."""
    if win is None or reduced():
        return None
    try:
        veil = blur_window(x, y, w, h, win)
        veil.setAlphaValue_(0.0)
        veil.orderFrontRegardless()
        fade(veil, BLUR_PEAK, BLUR_IN)

        def leave(_timer) -> None:
            fade(veil, 0.0, BLUR_OUT)

        Foundation.NSTimer.scheduledTimerWithTimeInterval_repeats_block_(
            BLUR_IN + BLUR_HOLD, False, leave
        )
        return veil
    except Exception:  # noqa: BLE001 - the blur is a courtesy; the ring still draws
        return None


def show(x: float, y: float, w: float, h: float, seconds: float, window: Rect | None) -> None:
    app = AppKit.NSApplication.sharedApplication()
    app.setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)
    blur = show_blur(x, y, w, h, window)  # keeps the window alive while the program runs
    win = window_for(x, y, w, h)
    speed = RING_FADE_PLAIN if reduced() else RING_FADE
    win.setAlphaValue_(0.0)
    win.orderFrontRegardless()  # in front of the other windows, without activating anything
    fade(win, 1.0, speed)

    def start_leaving(_timer) -> None:
        fade(win, 0.0, speed)
        Foundation.NSTimer.scheduledTimerWithTimeInterval_repeats_block_(
            speed + 0.05, False, lambda _t: app.terminate_(None)
        )

    Foundation.NSTimer.scheduledTimerWithTimeInterval_repeats_block_(
        max(0.2, seconds), False, start_leaving
    )
    print("ready", flush=True)
    app.run()
    del blur


if __name__ == "__main__":
    nums = [float(a) for a in sys.argv[1:]]
    show(*nums[:5], tuple(nums[5:9]) if len(nums) >= 9 else None)  # type: ignore[arg-type]
