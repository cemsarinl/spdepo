// SP Denetim Mac uygulaması: sunucudaki programı kendi penceresinde açar. Veri bu Mac'te tutulmaz.
import Cocoa
import WebKit

let ayar = UserDefaults.standard

func adresDuzelt(_ ham: String) -> URL? {
    var s = ham.trimmingCharacters(in: .whitespacesAndNewlines)
    if s.isEmpty { return nil }
    if !s.contains("://") {
        // Alan adı HTTPS, yerel ad ya da IP düz HTTP kabul edilir.
        let ev = s.split(separator: "/")[0].split(separator: ":")[0]
        let yerel = ev.hasSuffix(".local") || !ev.contains(".") || ev.allSatisfy { $0.isNumber || $0 == "." }
        s = (yerel ? "http://" : "https://") + s
    }
    guard var c = URLComponents(string: s), let sema = c.scheme, ["http", "https"].contains(sema), let ev = c.host, !ev.isEmpty else { return nil }
    if sema == "http" && c.port == nil { c.port = 8600 }
    c.path = "/"; c.query = nil; c.fragment = nil
    return c.url
}

final class Uygulama: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler, WKDownloadDelegate, NSWindowDelegate {
    var pencere: NSWindow!
    var web: WKWebView!
    var ekler: [NSWindow] = []
    var deneme: String?

    func applicationDidFinishLaunching(_ n: Notification) {
        menuKur()
        let y = WKWebViewConfiguration()
        // WKWebView window.print() çağrısını yok sayar; yazdırma penceresini biz açarız.
        y.userContentController.addUserScript(WKUserScript(source: "window.print = () => webkit.messageHandlers.yazdir.postMessage(1)", injectionTime: .atDocumentStart, forMainFrameOnly: true))
        y.userContentController.add(self, name: "yazdir")
        web = gorunum(y)
        pencere = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1440, height: 900), styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        pencere.title = "SP Denetim"
        pencere.minSize = NSSize(width: 480, height: 400)
        pencere.contentView = web
        pencere.isReleasedWhenClosed = false
        pencere.center()
        pencere.setFrameAutosaveName("ana")
        pencere.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        let a = CommandLine.arguments
        if let i = a.firstIndex(of: "--deneme"), a.count > i + 2 {  // kurulum sınaması: adresi aç, görüntüsünü kaydet, çık
            deneme = a[i + 2]
            web.load(URLRequest(url: adresDuzelt(a[i + 1])!))
        } else { ac() }
    }

    func gorunum(_ y: WKWebViewConfiguration) -> WKWebView {
        let w = WKWebView(frame: .zero, configuration: y)
        w.navigationDelegate = self
        w.uiDelegate = self
        w.allowsMagnification = true
        return w
    }

    func ac() {
        guard let s = ayar.string(forKey: "adres"), let u = URL(string: s) else { adresSor(nil); return }
        web.load(URLRequest(url: u, timeoutInterval: 15))
    }

    @objc func adresDegistir(_ s: Any?) { adresSor(nil) }

    func adresSor(_ sorun: String?) {
        let p = NSAlert()
        p.messageText = sorun ?? "Sunucunun adresi nedir?"
        p.informativeText = "Sunucu bilgisayarda Yönetici > Ayarlar ekranında yazar. Örnek: 192.168.1.20"
        let k = NSTextField(frame: NSRect(x: 0, y: 0, width: 300, height: 24))
        k.stringValue = ayar.string(forKey: "adres") ?? ""
        k.placeholderString = "192.168.1.20"
        p.accessoryView = k
        p.addButton(withTitle: "Bağlan")
        p.addButton(withTitle: "Vazgeç")
        p.window.initialFirstResponder = k
        p.beginSheetModal(for: pencere) { c in
            guard c == .alertFirstButtonReturn else { return }
            guard let u = adresDuzelt(k.stringValue) else { DispatchQueue.main.async { self.adresSor("Bu adres anlaşılamadı.") }; return }
            self.sina(u)
        }
    }

    /// Adreste gerçekten SP Denetim var mı, kaydetmeden önce bakar.
    func sina(_ u: URL) {
        var r = URLRequest(url: u.appendingPathComponent("saglik"), timeoutInterval: 10)
        r.cachePolicy = .reloadIgnoringLocalCacheData
        URLSession.shared.dataTask(with: r) { v, c, _ in
            let j = v.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
            let tamam = (c as? HTTPURLResponse)?.statusCode == 200 && j?["surum"] != nil
            DispatchQueue.main.async {
                if tamam { ayar.set(u.absoluteString, forKey: "adres"); self.ac() }
                else { self.adresSor("\(u.host ?? "") adresinde SP Denetim bulunamadı.") }
            }
        }.resume()
    }

    func baglanamadi(_ e: Error) {
        let n = e as NSError
        if n.code == NSURLErrorCancelled || n.domain == "WebKitErrorDomain" { return }  // yeni sayfaya geçiş ya da indirme
        if deneme != nil { FileHandle.standardError.write("açılmadı: \(n)\n".data(using: .utf8)!); exit(1) }
        let p = NSAlert()
        p.messageText = "Sunucuya bağlanılamadı"
        p.informativeText = "Sunucu bilgisayarın açık olduğundan ve aynı ağda (ya da VPN'de) olduğunuzdan emin olun.\n\n\(n.localizedDescription)"
        p.addButton(withTitle: "Yeniden dene")
        p.addButton(withTitle: "Adresi değiştir")
        p.beginSheetModal(for: pencere) { c in DispatchQueue.main.async { c == .alertFirstButtonReturn ? self.ac() : self.adresSor(nil) } }
    }

    // MARK: gezinme
    func webView(_ w: WKWebView, didFail n: WKNavigation!, withError e: Error) { baglanamadi(e) }
    func webView(_ w: WKWebView, didFailProvisionalNavigation n: WKNavigation!, withError e: Error) { baglanamadi(e) }

    func webView(_ w: WKWebView, didFinish n: WKNavigation!) {
        guard let yol = deneme else { return }
        DispatchQueue.main.asyncAfter(deadline: .now() + 3) {
            w.takeSnapshot(with: nil) { g, _ in
                w.evaluateJavaScript("document.body.innerText.slice(0, 400)") { m, _ in
                    guard let t = g?.tiffRepresentation, let b = NSBitmapImageRep(data: t)?.representation(using: .png, properties: [:]) else { exit(1) }
                    try? b.write(to: URL(fileURLWithPath: yol))
                    print(m ?? "")
                    exit(0)
                }
            }
        }
    }

    func webView(_ w: WKWebView, decidePolicyFor a: WKNavigationAction, decisionHandler k: @escaping (WKNavigationActionPolicy) -> Void) {
        if a.shouldPerformDownload { return k(.download) }
        if let u = a.request.url, ["http", "https", "mailto"].contains(u.scheme ?? ""), u.host != w.url?.host, w.url?.host != nil {
            NSWorkspace.shared.open(u)  // dış bağlantı tarayıcıda açılır
            return k(.cancel)
        }
        k(.allow)
    }

    func webView(_ w: WKWebView, decidePolicyFor r: WKNavigationResponse, decisionHandler k: @escaping (WKNavigationResponsePolicy) -> Void) {
        let ek = (r.response as? HTTPURLResponse)?.value(forHTTPHeaderField: "Content-Disposition")?.hasPrefix("attachment") ?? false
        k(ek || !r.canShowMIMEType ? .download : .allow)
    }

    func webView(_ w: WKWebView, createWebViewWith y: WKWebViewConfiguration, for a: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        let w2 = gorunum(y)
        let p = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 900, height: 1000), styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        p.title = "Belge"
        p.contentView = w2
        p.isReleasedWhenClosed = false
        p.delegate = self
        p.center()
        p.makeKeyAndOrderFront(nil)
        ekler.append(p)
        return w2
    }

    func webViewDidClose(_ w: WKWebView) { w.window?.close() }
    func windowWillClose(_ n: Notification) { ekler.removeAll { $0 === n.object as? NSWindow } }

    // MARK: indirme
    func webView(_ w: WKWebView, navigationAction: WKNavigationAction, didBecome d: WKDownload) { d.delegate = self }
    func webView(_ w: WKWebView, navigationResponse: WKNavigationResponse, didBecome d: WKDownload) {
        d.delegate = self
        if let p = w.window, ekler.contains(where: { $0 === p }) { p.close() }  // yalnızca indirme için açılan boş pencere
    }

    func download(_ d: WKDownload, decideDestinationUsing r: URLResponse, suggestedFilename ad: String, completionHandler k: @escaping (URL?) -> Void) {
        let p = NSSavePanel()
        p.nameFieldStringValue = ad
        p.directoryURL = FileManager.default.urls(for: .downloadsDirectory, in: .userDomainMask).first
        p.beginSheetModal(for: pencere) { c in
            guard c == .OK, let u = p.url else { return k(nil) }
            try? FileManager.default.removeItem(at: u)  // üzerine yazmayı kaydetme penceresi sordu
            k(u)
        }
    }

    func download(_ d: WKDownload, didFailWithError e: Error, resumeData: Data?) {
        if (e as NSError).code != NSURLErrorCancelled { uyar("Dosya indirilemedi. \(e.localizedDescription)") }
    }

    // MARK: sayfanın istediği pencereler
    func webView(_ w: WKWebView, runOpenPanelWith o: WKOpenPanelParameters, initiatedByFrame f: WKFrameInfo, completionHandler k: @escaping ([URL]?) -> Void) {
        let p = NSOpenPanel()
        p.allowsMultipleSelection = o.allowsMultipleSelection
        p.beginSheetModal(for: w.window ?? pencere) { c in k(c == .OK ? p.urls : nil) }
    }

    func webView(_ w: WKWebView, runJavaScriptAlertPanelWithMessage m: String, initiatedByFrame f: WKFrameInfo, completionHandler k: @escaping () -> Void) { uyar(m); k() }

    func webView(_ w: WKWebView, runJavaScriptConfirmPanelWithMessage m: String, initiatedByFrame f: WKFrameInfo, completionHandler k: @escaping (Bool) -> Void) {
        let p = NSAlert(); p.messageText = m; p.addButton(withTitle: "Tamam"); p.addButton(withTitle: "Vazgeç"); k(p.runModal() == .alertFirstButtonReturn)
    }

    func uyar(_ m: String) { let p = NSAlert(); p.messageText = m; p.runModal() }

    func userContentController(_ u: WKUserContentController, didReceive m: WKScriptMessage) { yazdir(nil) }

    @objc func yazdir(_ s: Any?) {
        let w = NSApp.keyWindow?.contentView as? WKWebView ?? web!
        // Tablo ekranda yalnızca görünen satırları çizer; bu haberle yazdırma için hepsini çizer.
        w.evaluateJavaScript("dispatchEvent(new Event('beforeprint'))") { _, _ in self.yazdirmaPenceresi(w) }
    }

    @objc func yazdirildi(_ i: NSPrintOperation, tamam: Bool, baglam: UnsafeMutableRawPointer?) {
        web.evaluateJavaScript("dispatchEvent(new Event('afterprint'))")
    }

    func yazdirmaPenceresi(_ w: WKWebView) {
        let b = NSPrintInfo.shared.copy() as! NSPrintInfo
        b.orientation = .landscape
        b.horizontalPagination = .fit
        let i = w.printOperation(with: b)
        i.view?.frame = w.bounds
        i.runModal(for: w.window ?? pencere, delegate: self, didRun: #selector(yazdirildi(_:tamam:baglam:)), contextInfo: nil)
    }

    @objc func yenile(_ s: Any?) { if web.url == nil { ac() } else { web.reloadFromOrigin() } }
    @objc func buyut(_ s: Any?) { web.pageZoom = min(web.pageZoom + 0.1, 2) }
    @objc func kucult(_ s: Any?) { web.pageZoom = max(web.pageZoom - 0.1, 0.6) }
    @objc func gercek(_ s: Any?) { web.pageZoom = 1 }

    func applicationShouldTerminateAfterLastWindowClosed(_ a: NSApplication) -> Bool { true }

    func menuKur() {
        let ana = NSMenu()
        func ekle(_ ad: String, _ L: [(String, Selector?, String)]) {
            let m = NSMenu(title: ad), i = NSMenuItem()
            for (b, s, t) in L { m.addItem(b == "-" ? .separator() : NSMenuItem(title: b, action: s, keyEquivalent: t)) }
            i.submenu = m
            ana.addItem(i)
        }
        ekle("SP Denetim", [("SP Denetim Hakkında", #selector(NSApplication.orderFrontStandardAboutPanel(_:)), ""), ("-", nil, ""), ("Sunucu Adresini Değiştir…", #selector(adresDegistir(_:)), ","), ("-", nil, ""), ("Gizle", #selector(NSApplication.hide(_:)), "h"), ("SP Denetim'den Çık", #selector(NSApplication.terminate(_:)), "q")])
        ekle("Dosya", [("Yazdır…", #selector(yazdir(_:)), "p"), ("Pencereyi Kapat", #selector(NSWindow.performClose(_:)), "w")])
        ekle("Düzen", [("Geri Al", Selector(("undo:")), "z"), ("Yinele", Selector(("redo:")), "Z"), ("-", nil, ""), ("Kes", #selector(NSText.cut(_:)), "x"), ("Kopyala", #selector(NSText.copy(_:)), "c"), ("Yapıştır", #selector(NSText.paste(_:)), "v"), ("Tümünü Seç", #selector(NSText.selectAll(_:)), "a")])
        ekle("Görünüm", [("Yenile", #selector(yenile(_:)), "r"), ("-", nil, ""), ("Büyüt", #selector(buyut(_:)), "+"), ("Küçült", #selector(kucult(_:)), "-"), ("Gerçek Boyut", #selector(gercek(_:)), "0")])
        NSApp.mainMenu = ana
    }
}

let u = NSApplication.shared
let temsilci = Uygulama()
u.delegate = temsilci
u.setActivationPolicy(.regular)
u.run()
