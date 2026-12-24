import SwiftUI
import AppKit

struct MetricsCollectionPicker: View {
    @Binding var selection: MetricsCollectionMode
    let configured: Bool
    let changing: Bool
    let explanation: String

    var body: some View {
        Picker("自动采集", selection: $selection) {
            ForEach(MetricsCollectionMode.allCases) { mode in Text(mode.label).tag(mode) }
        }
        .labelsHidden()
        .accessibilityLabel("自动采集")
        .accessibilityIdentifier("metrics-hourly-collection")
        .fixedSize()
        .disabled(!configured || changing)
        .help(explanation)
    }
}

struct MetricsCollectionStatusStrip: View {
    let status: String
    let configured: Bool
    let healthy: Bool
    let changing: Bool
    let next: Date?
    let last: Date?
    let retry: () -> Void

    var body: some View {
        HStack(spacing: 8) {
            Image(systemName: "clock.arrow.circlepath")
            Text(status)
            if changing { ProgressView().controlSize(.small) }
            if configured && !changing && !healthy {
                Button("重试后台", action: retry)
            }
            if let next {
                Text("下次槽 \(next.formatted(MetricsTimeZone.beijing.clock)) 北京时间")
            }
            if let last {
                Text("最近核对 \(last.formatted(MetricsTimeZone.beijing.clock))")
            }
            Spacer()
        }
        .font(.caption)
        .foregroundStyle(.secondary)
        .padding(.horizontal, 24)
        .padding(.vertical, 6)
        .accessibilityIdentifier("metrics-background-status")
    }
}

// Explicit isolated GUI acceptance entry point. It instantiates precisely the production
// picker/status components and actual scheduler settings but never initializes RosterModel,
// UserDefaults, real LaunchAgent, Archive, GitHub or any auth source.
@MainActor
enum MetricsSchedulerUIFixture {
    final class Model: ObservableObject {
        @Published var mode: MetricsCollectionMode
        let scheduler: MetricsScheduler
        init(scheduler: MetricsScheduler, initial: MetricsCollectionMode) {
            self.scheduler = scheduler; mode = initial
        }
        func choose(_ mode: MetricsCollectionMode) throws {
            let settings = try scheduler.configuration { try scheduler.setMode(mode) }
            self.mode = settings.mode
        }
    }
    struct FixtureView: View {
        @ObservedObject var model: Model
        let at: Date
        var body: some View {
            VStack(alignment: .leading, spacing: 12) {
                Text("Star 记录 · 自动采集隔离验证").font(.title2.bold())
                    .padding(.horizontal, 24)
                MetricsCollectionPicker(selection: Binding(get: { model.mode }, set: { try? model.choose($0) }),
                                        configured: true, changing: false,
                                        explanation: "隔离测试，不连接 GitHub")
                    .padding(.horizontal, 24)
                MetricsCollectionStatusStrip(status: model.mode == .off ? "后台自动采集已关闭。" : "用户后台任务已登记；退出 App 后仍可采集（隔离验证）",
                    configured: true, healthy: true, changing: false,
                    next: model.mode == .off ? nil : model.mode.slot(at: at).next, last: at, retry: {})
            }
            .padding(.vertical, 16)
            .frame(width: 720, height: 160, alignment: .topLeading)
            .background(Color(nsColor: .windowBackgroundColor))
        }
    }
    static func run(_ path: String) throws {
        let root = URL(fileURLWithPath: path, isDirectory: true).resolvingSymlinksInPath()
        let temp = URL(fileURLWithPath: NSTemporaryDirectory(), isDirectory: true).resolvingSymlinksInPath()
        let tmpPrefix = temp.path.hasSuffix("/") ? temp.path : temp.path + "/"
        guard root.path.hasPrefix(tmpPrefix),
              (try? String(contentsOf: root.appendingPathComponent(".star-metrics-ui-fixture"), encoding: .utf8)) == "no-live-services\n"
        else { throw MetricsSchedulerFailure.storage }
        let now = ISO8601DateFormatter().date(from: "2026-12-24T11:29:00Z")!
        let scheduler = MetricsScheduler(root: root.appendingPathComponent("state"), cli: .init(executable: nil), now: { now })
        let settings = try scheduler.initialize(legacyEnabled: true, legacyHour: nil)
        let model = Model(scheduler: scheduler, initial: settings.mode)
        let app = NSApplication.shared
        app.setActivationPolicy(.prohibited)
        var rows: [[String: String]] = []
        // Real AppKit hosted controls, actual separate settings files, snapshots for three modes.
        // The programmatic model choice uses the same selection handler as the live picker.
        for mode in [MetricsCollectionMode.hourly, .halfHourly, .off] {
            try model.choose(mode)
            guard try scheduler.status()?.settings.mode == mode else { throw MetricsSchedulerFailure.storage }
            let hosting = NSHostingView(rootView: FixtureView(model: model, at: now))
            hosting.frame = CGRect(x: 0, y: 0, width: 720, height: 160)
            let window = NSWindow(contentRect: hosting.frame, styleMask: [.borderless], backing: .buffered, defer: false)
            window.contentView = hosting
            hosting.needsLayout = true
            hosting.layoutSubtreeIfNeeded()
            hosting.displayIfNeeded()
            guard let bitmap = hosting.bitmapImageRepForCachingDisplay(in: hosting.bounds) else { throw MetricsSchedulerFailure.storage }
            hosting.cacheDisplay(in: hosting.bounds, to: bitmap)
            guard let png = bitmap.representation(using: .png, properties: [:]) else { throw MetricsSchedulerFailure.storage }
            let name = mode.rawValue + ".png"
            try png.write(to: root.appendingPathComponent(name), options: .atomic)
            rows.append(["mode": mode.rawValue, "label": mode.label, "nextBeijingSlotUTC": mode == .off ? "" : mode.slot(at: now).next.ISO8601Format(), "nativeViewSnapshot": name])
            window.close()
        }
        let result = try JSONSerialization.data(withJSONObject: ["fixture": true, "productionAccess": false,
            "nativeAppKitHostedViews": rows, "actualSettingsModePersisted": true, "noGH": true], options: [.prettyPrinted, .sortedKeys])
        try result.write(to: root.appendingPathComponent("ui-receipt.json"), options: .atomic)
        print(String(decoding: result, as: UTF8.self))
    }
}
