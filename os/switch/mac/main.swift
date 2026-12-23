// The Mac's window around SwitchToDoodleOS. The work is done by "helper" (switch/app, written in Go): it prints the address of its
// page, which is shown here. It stops when this window closes, because its input ends.
import AppKit
import WebKit

final class App: NSObject, NSApplicationDelegate, NSWindowDelegate, WKUIDelegate, WKNavigationDelegate {
    var window: NSWindow!
    var web: WKWebView!
    let helper = Process()
    let input = Pipe()

    func applicationDidFinishLaunching(_ n: Notification) {
        web = WKWebView(frame: .zero)
        web.uiDelegate = self
        web.navigationDelegate = self
        web.setValue(false, forKey: "drawsBackground")
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 760, height: 720), styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.title = "SwitchToDoodleOS"
        window.backgroundColor = NSColor(name: nil) { $0.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua ? NSColor(srgbRed: 0.11, green: 0.10, blue: 0.05, alpha: 1) : NSColor(srgbRed: 0.95, green: 0.945, blue: 0.90, alpha: 1) }
        window.minSize = NSSize(width: 480, height: 520)
        window.contentView = web
        window.delegate = self
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        start()
    }

    func start() {
        let output = Pipe()
        helper.executableURL = Bundle.main.bundleURL.appendingPathComponent("Contents/MacOS/helper")
        var env = ProcessInfo.processInfo.environment
        env["SWITCH_WINDOW"] = "1"
        if let s = NSScreen.main, let u = NSWorkspace.shared.desktopImageURL(for: s), u.isFileURL { env["SWITCH_WALLPAPER"] = u.path }
        helper.environment = env
        helper.standardInput = input
        helper.standardOutput = output
        helper.terminationHandler = { _ in DispatchQueue.main.async { NSApp.terminate(nil) } }
        do { try helper.run() } catch { return fail(error.localizedDescription) }
        DispatchQueue.global().async {
            var text = Data()
            while !text.contains(10) {
                let d = output.fileHandleForReading.availableData
                if d.isEmpty { return }
                text.append(d)
            }
            let line = String(decoding: text, as: UTF8.self).split(separator: "\n").first.map(String.init) ?? ""
            DispatchQueue.main.async { if let u = URL(string: line), u.host == "127.0.0.1" { self.web.load(URLRequest(url: u)) } }
        }
    }

    func fail(_ why: String) {
        let a = NSAlert()
        a.messageText = "SwitchToDoodleOS couldn’t start"
        a.informativeText = why
        a.runModal()
        NSApp.terminate(nil)
    }

    // Only our own page, nothing from the internet
    func webView(_ v: WKWebView, decidePolicyFor a: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        decisionHandler(a.request.url?.host == "127.0.0.1" ? .allow : .cancel)
    }
    func webViewDidClose(_ v: WKWebView) { NSApp.terminate(nil) }

    func windowShouldClose(_ w: NSWindow) -> Bool {
        web.evaluateJavaScript("copying()") { r, _ in
            guard (r as? Bool) == true else { return NSApp.terminate(nil) }
            let a = NSAlert()
            a.messageText = "Stop copying?"
            a.informativeText = "What has been copied stays there. Doing it again only copies the rest."
            a.addButton(withTitle: "Go On Copying")
            a.addButton(withTitle: "Stop")
            a.beginSheetModal(for: w) { if $0 == .alertSecondButtonReturn { NSApp.terminate(nil) } }
        }
        return false
    }
    func applicationWillTerminate(_ n: Notification) { try? input.fileHandleForWriting.close() }
}

let app = NSApplication.shared, me = App()
app.setActivationPolicy(.regular)
let bar = NSMenu(), first = NSMenuItem(), edit = NSMenuItem(), m1 = NSMenu(), m2 = NSMenu(title: "Edit")
m1.addItem(withTitle: "Hide SwitchToDoodleOS", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
m1.addItem(withTitle: "Quit SwitchToDoodleOS", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "q")
for (t, s, k) in [("Cut", #selector(NSText.cut(_:)), "x"), ("Copy", #selector(NSText.copy(_:)), "c"), ("Paste", #selector(NSText.paste(_:)), "v"), ("Select All", #selector(NSText.selectAll(_:)), "a")] { m2.addItem(withTitle: t, action: s, keyEquivalent: k) }
first.submenu = m1
edit.submenu = m2
bar.addItem(first)
bar.addItem(edit)
app.mainMenu = bar
app.delegate = me
app.run()
