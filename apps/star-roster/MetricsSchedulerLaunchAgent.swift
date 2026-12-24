import Foundation
import Darwin

struct MetricsSchedulerLaunchAgent {
    static let label = MetricsScheduler.label
    let root: URL
    let home: URL
    let bundledHelper: URL

    init(root: URL = MetricsScheduler.root,
         home: URL = FileManager.default.homeDirectoryForCurrentUser,
         helper: URL? = nil) {
        self.root = root
        self.home = home
        self.bundledHelper = helper ?? Bundle.main.bundleURL
            .appendingPathComponent("Contents/Helpers/StarMetricsScheduler")
    }

    var directory: URL { home.appendingPathComponent("Library/LaunchAgents", isDirectory: true) }
    var plist: URL { directory.appendingPathComponent(Self.label + ".plist") }
    var helper: URL { root.appendingPathComponent("StarMetricsScheduler") }
    static var domain: String { "gui/\(getuid())" }

    static func propertyList(label: String, arguments: [String]) throws -> Data {
        // Calendar wake events coalesce after sleep. The short interval also retries the
        // current Shanghai slot even if the system uses a fractional-offset time zone.
        let plist: [String: Any] = [
            "Label": label,
            "ProgramArguments": arguments,
            "RunAtLoad": true,
            "StartInterval": 15,
            "StartCalendarInterval": [["Minute": 0], ["Minute": 30]],
            "ProcessType": "Background",
        ]
        return try PropertyListSerialization.data(fromPropertyList: plist, format: .xml, options: 0)
    }

    private func launchctl(_ args: [String]) throws -> Int32 {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/launchctl")
        p.arguments = args
        p.standardOutput = FileHandle.nullDevice
        p.standardError = FileHandle.nullDevice
        p.standardInput = FileHandle.nullDevice
        try p.run()
        let timer = DispatchWorkItem { if p.isRunning { p.terminate() } }
        DispatchQueue.global(qos: .utility).asyncAfter(deadline: .now() + 10, execute: timer)
        p.waitUntilExit()
        timer.cancel()
        return p.terminationStatus
    }

    func isLoaded() -> Bool { (try? launchctl(["print", Self.domain + "/" + Self.label])) == 0 }

    // This owns only its uniquely named user agent, never a system daemon or another app.
    // App exit and window close do not unregister it.
    func reconcile(mode: MetricsCollectionMode) throws -> String {
        if mode == .off {
            if isLoaded(), try launchctl(["bootout", Self.domain + "/" + Self.label]) != 0 {
                // Settings are already off, so a surviving helper still refuses automatic dispatch.
                throw MetricsSchedulerFailure.agent("自动采集已关闭，但后台任务未能卸载；请重试。")
            }
            if FileManager.default.fileExists(atPath: plist.path) { try FileManager.default.removeItem(at: plist) }
            return "后台自动采集已关闭。"
        }
        let fm = FileManager.default
        guard fm.isExecutableFile(atPath: bundledHelper.path) else {
            throw MetricsSchedulerFailure.agent("应用缺少后台采集组件，无法启动定时采集。")
        }
        try fm.createDirectory(at: root, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
        try fm.createDirectory(at: directory, withIntermediateDirectories: true)
        let data = try Data(contentsOf: bundledHelper)
        let changedHelper = (try? Data(contentsOf: helper)) != data || !fm.isExecutableFile(atPath: helper.path)
        let plistData = try Self.propertyList(label: Self.label, arguments: [helper.path, "--tick"])
        let changedPlist = (try? Data(contentsOf: plist)) != plistData
        // Replacing the helper is safe for a running process (atomic rename), but reload the
        // launchd registration only when changed. A pending POST survives a killed process.
        if changedPlist || changedHelper {
            if isLoaded(), try launchctl(["bootout", Self.domain + "/" + Self.label]) != 0 {
                throw MetricsSchedulerFailure.agent("无法停止旧后台采集组件，未覆盖。")
            }
            if changedHelper {
                try data.write(to: helper, options: .atomic)
                try fm.setAttributes([.posixPermissions: 0o700], ofItemAtPath: helper.path)
            }
            if changedPlist {
                try plistData.write(to: plist, options: .atomic)
                try fm.setAttributes([.posixPermissions: 0o600], ofItemAtPath: plist.path)
            }
        }
        if !isLoaded() {
            // A formerly disabled per-user job can retain its launchctl disabled override.
            guard try launchctl(["enable", Self.domain + "/" + Self.label]) == 0,
                  try launchctl(["bootstrap", Self.domain, plist.path]) == 0 || isLoaded()
            else { throw MetricsSchedulerFailure.agent("无法登记后台采集任务；请在已登录 macOS 用户会话中重试。") }
        } else {
            // Already loaded: wake/check now without killing a running request.
            _ = try? launchctl(["kickstart", Self.domain + "/" + Self.label])
        }
        guard isLoaded() else { throw MetricsSchedulerFailure.agent("后台采集任务未注册成功。") }
        return "用户后台任务已登记；退出 App 后仍可采集。"
    }
}
