import AppKit
import ApplicationServices
import ScreenCaptureKit
import Vision

/// Window capture for the OCR fallback and for an explicit "look at this".
enum WindowShot {
    static var allowed: Bool { CGPreflightScreenCaptureAccess() }
    static func askForPermission() { _ = CGRequestScreenCaptureAccess() }

    static func capture(pid: pid_t, maxWidth: CGFloat = 1280) async -> CGImage? {
        guard let content = try? await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: true) else { return nil }
        let wins = content.windows.filter { $0.owningApplication?.processID == pid && $0.windowLayer == 0 && $0.frame.width > 80 }
        guard let win = wins.max(by: { $0.frame.width * $0.frame.height < $1.frame.width * $1.frame.height }) else { return nil }
        let cfg = SCStreamConfiguration()
        let scale = min(2.0, maxWidth / win.frame.width * 2)
        cfg.width = Int(win.frame.width * scale / 2 * 2)
        cfg.height = Int(win.frame.height * scale / 2 * 2)
        cfg.showsCursor = false
        return try? await SCScreenshotManager.captureImage(contentFilter: SCContentFilter(desktopIndependentWindow: win), configuration: cfg)
    }

    static func ocr(_ img: CGImage) -> String {
        let req = VNRecognizeTextRequest()
        req.recognitionLevel = .accurate
        req.usesLanguageCorrection = true
        try? VNImageRequestHandler(cgImage: img).perform([req])
        let obs = (req.results ?? []).sorted {
            abs($0.boundingBox.midY - $1.boundingBox.midY) > 0.01 ? $0.boundingBox.midY > $1.boundingBox.midY : $0.boundingBox.minX < $1.boundingBox.minX
        }
        return obs.compactMap { $0.topCandidates(1).first?.string }.joined(separator: "\n")
    }

    static func jpegBase64(_ img: CGImage, maxWidth: Int = 1280) -> String? {
        let rep = NSBitmapImageRep(cgImage: img)
        var data = rep.representation(using: .jpeg, properties: [.compressionFactor: 0.7])
        if img.width > maxWidth {
            let h = Int(Double(img.height) * Double(maxWidth) / Double(img.width))
            let small = NSImage(size: NSSize(width: maxWidth, height: h))
            small.lockFocus()
            NSImage(cgImage: img, size: .zero).draw(in: NSRect(x: 0, y: 0, width: maxWidth, height: h))
            small.unlockFocus()
            if let t = small.tiffRepresentation, let r = NSBitmapImageRep(data: t) {
                data = r.representation(using: .jpeg, properties: [.compressionFactor: 0.7])
            }
        }
        return data?.base64EncodedString()
    }
}
