import AppKit
let S: CGFloat = 1024
let img = NSImage(size: NSSize(width: S, height: S))
img.lockFocus()
let ctx = NSGraphicsContext.current!.cgContext
// Hintergrund: abgerundetes Quadrat, Blau-Violett-Verlauf
let bg = NSBezierPath(roundedRect: NSRect(x: 100, y: 100, width: 824, height: 824), xRadius: 185, yRadius: 185)
NSGradient(starting: NSColor(calibratedRed: 0.16, green: 0.36, blue: 0.95, alpha: 1),
           ending: NSColor(calibratedRed: 0.52, green: 0.22, blue: 0.85, alpha: 1))!.draw(in: bg, angle: -60)
// Drei gestapelte Karten (Sitzungen)
let cards: [(CGFloat, CGFloat, CGFloat)] = [(250, 560, 0.35), (215, 480, 0.6), (180, 400, 1.0)]
for (x, y, a) in cards {
  let r = NSRect(x: x, y: y - 160, width: 560, height: 330)
  let p = NSBezierPath(roundedRect: r, xRadius: 40, yRadius: 40)
  NSColor(white: 1, alpha: a).setFill(); p.fill()
}
// Vorderste Karte: Prompt-Zeichen
let attrs: [NSAttributedString.Key: Any] = [
  .font: NSFont.monospacedSystemFont(ofSize: 150, weight: .heavy),
  .foregroundColor: NSColor(calibratedRed: 0.20, green: 0.28, blue: 0.75, alpha: 1)]
NSAttributedString(string: ">_", attributes: attrs).draw(at: NSPoint(x: 230, y: 285))
// Wiederherstellen-Pfeil (Kreis)
let c = NSPoint(x: 690, y: 330)
ctx.setLineWidth(46); ctx.setLineCap(.round)
ctx.setStrokeColor(NSColor(calibratedRed: 1, green: 0.72, blue: 0.15, alpha: 1).cgColor)
ctx.addArc(center: c, radius: 110, startAngle: .pi * 0.15, endAngle: .pi * 1.75, clockwise: false)
ctx.strokePath()
let tip = NSBezierPath()
let ang = CGFloat.pi * 0.15
let e = NSPoint(x: c.x + 110 * cos(ang), y: c.y + 110 * sin(ang))
tip.move(to: NSPoint(x: e.x - 60, y: e.y + 35)); tip.line(to: NSPoint(x: e.x + 55, y: e.y + 40)); tip.line(to: NSPoint(x: e.x + 20, y: e.y - 75)); tip.close()
NSColor(calibratedRed: 1, green: 0.72, blue: 0.15, alpha: 1).setFill(); tip.fill()
img.unlockFocus()
let rep = NSBitmapImageRep(data: img.tiffRepresentation!)!
try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
