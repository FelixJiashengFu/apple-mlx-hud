import AppKit
import WebKit
import UniformTypeIdentifiers

final class HUDApp: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler, WKDownloadDelegate {
    private var window: NSWindow!
    private var web: WKWebView!
    private let service = Process()
    private var base: URL?
    private var previous: NSRect?
    private var ending = false
    private var compactItem: NSMenuItem!
    private var backing: NSView?
    private let shade = NSColor(srgbRed: 0.031, green: 0.043, blue: 0.067, alpha: 1)
    private let data = ProcessInfo.processInfo.environment["MLX_HUD_DATA"].map {
        URL(fileURLWithPath: $0, isDirectory: true)
    } ?? FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".mlx-hud")

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.appearance = NSAppearance(named: .darkAqua)
        buildMenu()
        let screen = NSScreen.main?.visibleFrame ?? NSRect(x:0,y:0,width:1300,height:850)
        let size = NSSize(width: min(1320, screen.width - 50), height: min(923, screen.height - 58))
        window = NSWindow(contentRect: NSRect(origin:.zero,size:size),
                          styleMask:[.titled,.closable,.resizable,.miniaturizable,.fullSizeContentView],
                          backing:.buffered, defer:false)
        window.title = "MLX HUD"
        window.titlebarAppearsTransparent = true
        window.titleVisibility = .hidden
        // An empty unified toolbar centers the window buttons on the page's glass bar.
        window.toolbar = NSToolbar()
        window.toolbarStyle = .unified
        window.titlebarSeparatorStyle = .none
        window.minSize = NSSize(width: 780, height: 565)
        window.backgroundColor = shade
        window.isReleasedWhenClosed = false
        let config = WKWebViewConfiguration()
        config.userContentController.add(self, name:"compact")
        config.userContentController.add(self, name:"chooseModelFolder")
        config.userContentController.add(self, name:"dragWindow")
        config.userContentController.addUserScript(WKUserScript(
            source:"document.documentElement.classList.add('native')",
            injectionTime:.atDocumentStart,forMainFrameOnly:true))
        web = WKWebView(frame:.zero,configuration:config)
        web.uiDelegate = self
        web.navigationDelegate = self
        web.underPageBackgroundColor = window.backgroundColor
        web.autoresizingMask = [.width,.height]
        let root = NSView(frame:NSRect(origin:.zero,size:size))
        web.frame = root.bounds
        root.addSubview(web)
        window.contentView = root
        let loading = NSTextField(labelWithString:"MLX HUD   ·   正在连接本机服务…")
        loading.identifier = .init("loading")
        loading.textColor = .secondaryLabelColor
        loading.font = .systemFont(ofSize:15,weight:.medium)
        loading.translatesAutoresizingMaskIntoConstraints = false
        web.addSubview(loading)
        NSLayoutConstraint.activate([loading.centerXAnchor.constraint(equalTo:web.centerXAnchor),
                                     loading.centerYAnchor.constraint(equalTo:web.centerYAnchor)])
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps:true)
        launch()
    }

    private func buildMenu() {
        let bar = NSMenu()
        NSApp.mainMenu = bar
        func group(_ title: String) -> NSMenu {
            let item = NSMenuItem()
            bar.addItem(item)
            let menu = NSMenu(title:title)
            item.submenu = menu
            return menu
        }
        let app = group("MLX HUD")
        app.addItem(withTitle:"关于 MLX HUD",action:#selector(NSApplication.orderFrontStandardAboutPanel(_:)),keyEquivalent:"")
        app.addItem(.separator())
        app.addItem(withTitle:"隐藏 MLX HUD",action:#selector(NSApplication.hide(_:)),keyEquivalent:"h")
        app.addItem(withTitle:"退出 MLX HUD",action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q")
        let edit = group("编辑")
        for (name, key, selector) in [("撤销","z","undo:"),("剪切","x","cut:"),("复制","c","copy:"),
                                       ("粘贴","v","paste:"),("全选","a","selectAll:")] {
            edit.addItem(withTitle:name,action:Selector(selector),keyEquivalent:key)
        }
        let view = group("窗口")
        for (index, title) in ["实时监控","对照实验","请求记录"].enumerated() {
            let item = view.addItem(withTitle:title, action:#selector(go(_:)), keyEquivalent:String(index + 1))
            item.tag = index
            item.target = self
        }
        view.addItem(.separator())
        compactItem = view.addItem(withTitle:"迷你置顶窗口", action:#selector(toggle), keyEquivalent:"l")
        compactItem.target = self
        view.addItem(withTitle:"在浏览器中打开", action:#selector(inBrowser), keyEquivalent:"b").target = self
        view.addItem(withTitle:"刷新",action:#selector(refreshPage),keyEquivalent:"r").target = self
        view.addItem(withTitle:"最小化",action:#selector(NSWindow.performMiniaturize(_:)),keyEquivalent:"m")
        view.addItem(withTitle:"关闭",action:#selector(NSWindow.performClose(_:)),keyEquivalent:"w")
    }

    @objc private func go(_ item:NSMenuItem) {
        let page = ["monitor","lab","history"][item.tag]
        web.evaluateJavaScript("location.hash = '\(page)'")
    }
    @objc private func toggle() {
        web.evaluateJavaScript("location.hash = location.hash === '#mini' ? '#monitor' : '#mini'")
    }
    @objc private func inBrowser() { if let url = base { NSWorkspace.shared.open(url) } }
    @objc private func refreshPage() { web.reload() }

    private func launch() {
        guard let resources = Bundle.main.resourceURL else { return }
        let pipe = Pipe()
        service.standardOutput = pipe
        service.currentDirectoryURL = resources
        service.executableURL = resources.appendingPathComponent("runtime/bin/python3.12")
        service.arguments = ["-s","-B","-u","-m","mlx_hud","serve","--parent",String(getpid()),
                             "--data",data.path,"--fallback"]
        var env = ProcessInfo.processInfo.environment
        for key in ["PYTHONHOME","PYTHONPATH","PYTHONSTARTUP","VIRTUAL_ENV"] { env.removeValue(forKey:key) }
        env["HF_HUB_OFFLINE"] = "1"
        service.environment = env
        pipe.fileHandleForReading.readabilityHandler = { [weak self] fh in
            let bytes = fh.availableData
            if bytes.isEmpty { fh.readabilityHandler = nil; return }
            guard let line = String(data:bytes,encoding:.utf8)?.split(separator:"\n").first,
                  let url = URL(string:String(line)),url.host=="127.0.0.1",url.scheme=="http",url.port != nil else {return}
            fh.readabilityHandler = nil
            DispatchQueue.main.async {
                self?.base = url
                self?.web.load(URLRequest(url:url))
            }
        }
        service.terminationHandler = { [weak self] process in
            DispatchQueue.main.async {
                guard let self, !self.ending else {return}
                self.failed("服务已停止，退出码 \(process.terminationStatus)。请重新打开应用。")
            }
        }
        do { try service.run() }
        catch { failed(error.localizedDescription) }
    }

    private func failed(_ text: String) {
        let panel = NSAlert()
        panel.messageText = "MLX HUD 本机服务未能运行"
        panel.informativeText = text
        panel.runModal()
        NSApp.terminate(nil)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
    func applicationWillTerminate(_ notification:Notification) {
        ending = true
        if service.isRunning { service.terminate() }
    }

    /// The page turns transparent in the compact view, so the system glass shows the desktop through it.
    private func glass(_ enabled: Bool) {
        backing?.removeFromSuperview()
        backing = nil
        web.setValue(!enabled, forKey:"drawsBackground")
        web.underPageBackgroundColor = enabled ? .clear : shade
        window.isOpaque = !enabled
        window.backgroundColor = enabled ? .clear : shade
        window.toolbar?.isVisible = !enabled
        guard enabled, let root = window.contentView else { return }
        let panel: NSView
        if #available(macOS 26.0, *) {
            let view = NSGlassEffectView(frame:root.bounds)
            view.cornerRadius = 18
            view.tintColor = shade.withAlphaComponent(0.55)
            panel = view
        } else {
            let view = NSVisualEffectView(frame:root.bounds)
            view.material = .hudWindow
            view.state = .active
            panel = view
        }
        panel.autoresizingMask = [.width,.height]
        root.addSubview(panel,positioned:.below,relativeTo:web)
        backing = panel
    }

    private func compact(_ enabled: Bool) {
        guard enabled != (previous != nil) else {return}
        if enabled {
            if window.styleMask.contains(.fullScreen) {
                window.toggleFullScreen(nil)
                DispatchQueue.main.asyncAfter(deadline:.now()+0.9) { self.compact(true) }
                return
            }
            previous = window.frame
            glass(true)
            window.minSize = NSSize(width:340,height:200)
            let screen = window.screen?.visibleFrame ?? window.frame
            let rect = NSRect(x:screen.maxX-400,y:screen.maxY-229,width:380,height:206)
            window.setFrame(rect,display:true,animate:true)
            window.level = .floating
            window.collectionBehavior = [.canJoinAllSpaces,.fullScreenAuxiliary]
            window.title = "MLX HUD · 置顶"
        } else if let old = previous {
            previous = nil
            glass(false)
            window.level = .normal
            window.collectionBehavior = [.fullScreenPrimary]
            window.minSize = NSSize(width:780,height:565)
            window.setFrame(old,display:true,animate:true)
            window.title = "MLX HUD"
        }
        compactItem.state = enabled ? .on : .off
    }

    private func trusted(_ url:URL?) -> Bool {
        guard let base, let url else { return false }
        return url.scheme==base.scheme && url.host==base.host && url.port==base.port
    }

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        guard frame.isMainFrame, trusted(frame.request.url) else {
            completionHandler(nil)
            return
        }
        let panel = NSOpenPanel()
        panel.allowedContentTypes = [.json]
        panel.canChooseFiles = true
        panel.canChooseDirectories = false
        panel.allowsMultipleSelection = false
        panel.beginSheetModal(for:window) { response in
            completionHandler(response == .OK ? panel.urls : nil)
        }
    }

    func userContentController(_ userContentController: WKUserContentController,
                               didReceive message: WKScriptMessage) {
        guard message.frameInfo.isMainFrame, trusted(message.frameInfo.request.url) else { return }
        if message.name=="compact", let on=message.body as? Bool {
            compact(on)
        } else if message.name=="dragWindow" {
            guard let event = NSApp.currentEvent else { return }
            if message.body as? Int == 2 { window.performZoom(nil) } else { window.performDrag(with:event) }
        } else if message.name=="chooseModelFolder" {
            let open = NSOpenPanel()
            open.canChooseFiles = false
            open.canChooseDirectories = true
            open.prompt = "添加模型文件夹"
            open.beginSheetModal(for:window) { [weak self] result in
                guard let self, result == .OK, let url=open.url else { return }
                let file = self.data.appendingPathComponent("model-folders.json")
                let decoder = JSONDecoder()
                var paths = (try? decoder.decode([String].self,from:Data(contentsOf:file))) ?? []
                if !paths.contains(url.path) { paths.append(url.path) }
                do {
                    try JSONEncoder().encode(paths).write(to:file,options:.atomic)
                    self.web.evaluateJavaScript("window.dispatchEvent(new Event('model-folder'))")
                } catch {
                    NSAlert(error:error).runModal()
                }
            }
        }
    }

    func webView(_ webView:WKWebView,decidePolicyFor action:WKNavigationAction,
                 decisionHandler:@escaping (WKNavigationActionPolicy)->Void) {
        if action.navigationType == .linkActivated, action.sourceFrame.isMainFrame,
           let url = action.request.url, url.absoluteString == "https://github.com/FelixJiashengFu/apple-mlx-hud" {
            decisionHandler(.cancel)
            NSWorkspace.shared.open(url)
            return
        }
        guard trusted(action.request.url) else {decisionHandler(.cancel);return}
        decisionHandler(action.shouldPerformDownload ? .download : .allow)
    }

    func webView(_ webView:WKWebView,decidePolicyFor response:WKNavigationResponse,
                 decisionHandler:@escaping (WKNavigationResponsePolicy)->Void) {
        let disposition = (response.response as? HTTPURLResponse)?.value(forHTTPHeaderField:"Content-Disposition")
        decisionHandler(disposition?.hasPrefix("attachment")==true ? .download : .allow)
    }

    func webView(_ webView:WKWebView,navigationAction:WKNavigationAction,didBecome download:WKDownload) {
        download.delegate=self
    }
    func webView(_ webView:WKWebView,navigationResponse:WKNavigationResponse,didBecome download:WKDownload) {
        download.delegate=self
    }
    func download(_ download:WKDownload,decideDestinationUsing response:URLResponse,suggestedFilename:String,
                  completionHandler:@escaping(URL?)->Void) {
        let save = NSSavePanel()
        save.nameFieldStringValue = suggestedFilename
        save.beginSheetModal(for:window) { result in completionHandler(result == .OK ? save.url : nil) }
    }
    func download(_ download:WKDownload,didFailWithError error:Error,resumeData:Data?) {
        if (error as NSError).code != NSURLErrorCancelled { NSAlert(error:error).runModal() }
    }
    func webView(_ webView:WKWebView, didFinish navigation:WKNavigation!) {
        webView.subviews.first(where:{$0.identifier?.rawValue=="loading"})?.removeFromSuperview()
    }
    func webView(_ webView:WKWebView,didFailProvisionalNavigation navigation:WKNavigation!,withError error:Error) {
        if (error as NSError).code != NSURLErrorCancelled { failed(error.localizedDescription) }
    }
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { webView.reload() }
}

let application = NSApplication.shared
let delegate = HUDApp()
application.delegate = delegate
application.setActivationPolicy(.regular)
application.run()
