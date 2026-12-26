import AppKit
import Foundation

let fm = FileManager.default
let diagramsDir = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
let items = try fm.contentsOfDirectory(at: diagramsDir, includingPropertiesForKeys: nil)

for svgURL in items where svgURL.pathExtension == "svg" {
    guard let img = NSImage(contentsOf: svgURL) else {
        fputs("Failed to load \(svgURL.lastPathComponent)\n", stderr)
        exit(1)
    }
    let scale: CGFloat = 2.0
    let targetSize = NSSize(width: img.size.width * scale, height: img.size.height * scale)
    guard let rep = NSBitmapImageRep(
        bitmapDataPlanes: nil,
        pixelsWide: Int(targetSize.width),
        pixelsHigh: Int(targetSize.height),
        bitsPerSample: 8,
        samplesPerPixel: 4,
        hasAlpha: true,
        isPlanar: false,
        colorSpaceName: .deviceRGB,
        bytesPerRow: 0,
        bitsPerPixel: 0
    ) else {
        fputs("Failed to allocate bitmap for \(svgURL.lastPathComponent)\n", stderr)
        exit(1)
    }
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    img.draw(in: NSRect(origin: .zero, size: targetSize))
    NSGraphicsContext.restoreGraphicsState()

    guard let pngData = rep.representation(using: .png, properties: [:]) else {
        fputs("Failed to encode PNG for \(svgURL.lastPathComponent)\n", stderr)
        exit(1)
    }
    let pngURL = svgURL.deletingPathExtension().appendingPathExtension("png")
    try pngData.write(to: pngURL)
    print("Rendered \(pngURL.lastPathComponent) (\(Int(targetSize.width))x\(Int(targetSize.height)), \(pngData.count) bytes)")
}
