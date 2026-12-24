import Foundation
import OSLog
import Darwin

@main
struct StarMetricsSchedulerAgent {
    static func report(_ result: MetricsSchedulerOutcome) {
        print(result.message)
        if let id = result.runID { print("runID=\(id)") }
    }
    static func main() {
        let args = Array(CommandLine.arguments.dropFirst())
        do {
            if args == ["--tick"] {
                // No console output each 15-second tick. Persistent bounded log is shared with UI.
                _ = try MetricsScheduler().tick()
                return
            }
            if args == ["--diagnose"] {
                // This deliberately does not read production settings, authenticate, or dispatch.
                let p = try MetricsSchedulerLaunchAgent.propertyList(label: MetricsScheduler.label,
                    arguments: ["/diagnostic/StarMetricsScheduler", "--tick"])
                FileHandle.standardOutput.write(p)
                return
            }
            // Actual built helper test transport, explicitly isolated. The marker and fake CLI
            // must exist inside a scratch directory; no production settings/credentials accepted.
            guard args.count >= 4, args[0] == "--fixture" else { exit(64) }
            let root = URL(fileURLWithPath: args[1], isDirectory: true).resolvingSymlinksInPath()
            let gh = URL(fileURLWithPath: args[2]).resolvingSymlinksInPath()
            let tmp = URL(fileURLWithPath: NSTemporaryDirectory(), isDirectory: true).resolvingSymlinksInPath()
            let canonicalRoot = root.path.hasSuffix("/") ? root.path : root.path + "/"
            let canonicalTmp = tmp.path.hasSuffix("/") ? tmp.path : tmp.path + "/"
            guard canonicalRoot.hasPrefix(canonicalTmp), gh.path.hasPrefix(canonicalRoot),
                  (try? String(contentsOf: root.appendingPathComponent(".star-metrics-fixture"), encoding: .utf8)) == "fake-gh-only\n",
                  FileManager.default.isExecutableFile(atPath: gh.path) else { exit(64) }
            let clock = root.appendingPathComponent("clock")
            let scheduler = MetricsScheduler(root: root.appendingPathComponent("state", isDirectory: true),
                cli: .init(executable: gh, timeout: 2), now: {
                    guard let raw = try? String(contentsOf: clock, encoding: .utf8),
                          let epoch = TimeInterval(raw.trimmingCharacters(in: .whitespacesAndNewlines)) else {
                        fatalError("missing fixture clock")
                    }
                    return Date(timeIntervalSince1970: epoch)
                })
            switch args[3] {
            case "init":
                guard args.count >= 5, let enabled = Bool(args[4]) else { exit(64) }
                let legacy = args.count == 6 ? TimeInterval(args[5]).map { Date(timeIntervalSince1970: $0) } : nil
                _ = try scheduler.initialize(legacyEnabled: enabled, legacyHour: legacy)
            case "mode":
                guard args.count == 5, let m = MetricsCollectionMode(rawValue: args[4]) else { exit(64) }
                _ = try scheduler.setMode(m)
            case "mode-transaction":
                guard args.count == 6, let m = MetricsCollectionMode(rawValue: args[4]), let delay = TimeInterval(args[5]) else { exit(64) }
                try scheduler.configuration {
                    let settings = try scheduler.setMode(m)
                    try Data(settings.mode.rawValue.utf8).write(to: root.appendingPathComponent("config-entered"), options: .atomic)
                    Thread.sleep(forTimeInterval: delay)
                    try Data(settings.mode.rawValue.utf8).write(to: root.appendingPathComponent("fixture-agent-mode"), options: .atomic)
                }
            case "tick": report(try scheduler.tick())
            case "manual": report(try scheduler.tick(manual: true))
            case "status":
                guard let status = try scheduler.status() else { exit(1) }
                print(status.settings.mode.rawValue)
                if let id = status.latestRunID { print("runID=\(id)") }
                for item in status.state.events { print(item.message) }
            default: exit(64)
            }
        } catch {
            // Sanitized typed errors only. Never print gh output or credentials.
            let message = (error as? MetricsSchedulerFailure)?.localizedDescription ?? "后台采集组件异常退出，请检查状态文件权限或 launchctl 状态。"
            Logger(subsystem: "local.anki-pipeline.star-roster", category: "Metrics scheduler").error("\(message, privacy: .public)")
            fputs("后台采集：\(message)\n", stderr)
            exit(1)
        }
    }
}
