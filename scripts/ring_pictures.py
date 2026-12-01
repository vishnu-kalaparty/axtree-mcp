# pyright: reportAttributeAccessIssue=false
"""Pictures of the ring, for looking at the design. Not part of the package.

uv run python scripts/ring_pictures.py ring PATH    the ring around a mock button
uv run python scripts/ring_pictures.py blur PATH    the blur at its peak over a busy page"""

import sys

import AppKit
import Quartz

from axtree_mcp.backends.macos.ring import BLUR_PEAK, OUT, RADIUS, RingView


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


class Busy(AppKit.NSView):
    """A busy sample background: stripes and small text, so the blur is easy to see."""

    def drawRect_(self, _rect):
        b = self.bounds()
        for i in range(0, int(b.size.width), 14):
            AppKit.NSColor.colorWithCalibratedHue_saturation_brightness_alpha_(
                (i / 7 % 100) / 100, 0.6, 0.9, 1.0
            ).setFill()
            AppKit.NSBezierPath.fillRect_(((i, 0), (7, b.size.height)))
        attrs = {AppKit.NSFontAttributeName: AppKit.NSFont.systemFontOfSize_(11)}
        for row in range(0, int(b.size.height), 16):
            AppKit.NSString.stringWithString_(
                "Quarterly totals 4,812.50 Pay invoice Send reply"
            ).drawAtPoint_withAttributes_((6, row), attrs)


def blur_png(path: str) -> None:
    """A picture of the effect at its peak over a busy background. The window server's own blur
    is not captured by the public screen-capture calls, so this draws what it does: inside one
    window only, the busy view blurred with Core Image, a pale veil at BLUR_PEAK, a sharp hole
    and the ring. Outside that window nothing changes."""
    AppKit.NSApplication.sharedApplication()
    w, h, el = 520.0, 300.0, (190.0, 130.0, 140.0, 40.0)
    box = ((60.0, 30.0), (400.0, 240.0))  # the window that holds the element; the rest is sharp
    busy = Busy.alloc().initWithFrame_(((0, 0), (w, h)))
    rep = busy.bitmapImageRepForCachingDisplayInRect_(busy.bounds())
    busy.cacheDisplayInRect_toBitmapImageRep_(busy.bounds(), rep)
    sharp = AppKit.NSImage.alloc().initWithSize_((w, h))
    sharp.addRepresentation_(rep)
    blur = Quartz.CIFilter.filterWithName_("CIGaussianBlur")
    blur.setValue_forKey_(Quartz.CIImage.alloc().initWithBitmapImageRep_(rep), "inputImage")
    blur.setValue_forKey_(6.0, "inputRadius")
    soft = AppKit.NSCIImageRep.imageRepWithCIImage_(blur.valueForKey_("outputImage"))
    full = ((0, 0), (w, h))
    out = AppKit.NSImage.alloc().initWithSize_((w, h))
    out.lockFocus()
    sharp.drawInRect_fromRect_operation_fraction_(
        full, full, AppKit.NSCompositingOperationSourceOver, 1.0
    )
    AppKit.NSGraphicsContext.saveGraphicsState()
    AppKit.NSBezierPath.bezierPathWithRect_(box).addClip()
    soft.drawInRect_(full)
    AppKit.NSColor.colorWithCalibratedWhite_alpha_(0.12, BLUR_PEAK * 0.6).setFill()
    AppKit.NSBezierPath.fillRect_(full)
    AppKit.NSGraphicsContext.restoreGraphicsState()
    hole = ((el[0] - OUT, el[1] - OUT), (el[2] + 2 * OUT, el[3] + 2 * OUT))
    AppKit.NSGraphicsContext.saveGraphicsState()
    AppKit.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(hole, RADIUS, RADIUS).addClip()
    sharp.drawInRect_fromRect_operation_fraction_(
        full, full, AppKit.NSCompositingOperationSourceOver, 1.0
    )
    AppKit.NSGraphicsContext.restoreGraphicsState()
    move = AppKit.NSAffineTransform.transform()
    move.translateXBy_yBy_(*hole[0])
    move.concat()
    ring = RingView.alloc().initWithFrame_(((0, 0), hole[1]))
    ring.drawRect_(ring.bounds())
    out.unlockFocus()
    png = AppKit.NSBitmapImageRep.alloc().initWithData_(out.TIFFRepresentation())
    png.representationUsingType_properties_(
        AppKit.NSBitmapImageFileTypePNG, {}
    ).writeToFile_atomically_(path, True)


if __name__ == "__main__":
    AppKit.NSApplication.sharedApplication()
    {"ring": sample_png, "blur": blur_png}[sys.argv[1]](sys.argv[2])
