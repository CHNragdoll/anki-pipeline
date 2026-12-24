import SwiftUI

@MainActor
final class ActivityLog: ObservableObject {
    struct Entry: Codable, Identifiable {
        var id = UUID()
        var time = Date.now
        let category: String
        let message: String
    }

    static let shared = ActivityLog()
    private static let key = "starActivityLog"
    private let defaults: UserDefaults
    @Published private(set) var entries: [Entry]

    init(defaults: UserDefaults = .standard) {
        self.defaults = defaults
        let stored = defaults.data(forKey: Self.key)
        entries = stored.flatMap { try? JSONDecoder().decode([Entry].self, from: $0) } ?? []
    }

    func record(_ category: String, _ message: String) {
        let updated = [Entry(category: category, message: message)] + entries.prefix(249)
        entries = updated
        if let data = try? JSONEncoder().encode(updated) {
            defaults.set(data, forKey: Self.key)
        }
    }
}

@MainActor
struct ActivityLogView: View {
    let timeZone: MetricsTimeZone
    let schedulerEntries: [MetricsSchedulerState.Entry]
    @ObservedObject private var log = ActivityLog.shared
    @Environment(\.dismiss) private var dismiss

    private func timestamp(_ entry: ActivityLog.Entry) -> String {
        "\(entry.time.formatted(timeZone.day)) \(entry.time.formatted(timeZone.clock))"
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("应用日志").font(.title2.bold())
            Text("最近 250 条 · \(timeZone.label) · 仅保存在本机")
                .font(.subheadline)
                .foregroundStyle(.secondary)
            if !schedulerEntries.isEmpty {
                Text("后台采集日志 · 最近 250 条 · 退出 App 后仍记录").font(.headline)
                List(schedulerEntries) { event in
                    VStack(alignment: .leading, spacing: 3) {
                        Text("\(event.at.formatted(timeZone.day)) \(event.at.formatted(timeZone.clock)) · 后台采集")
                            .font(.caption.monospacedDigit()).foregroundStyle(.secondary)
                        Text(event.message).textSelection(.enabled)
                    }
                }
                .frame(minHeight: 100, idealHeight: 160)
            }
            if log.entries.isEmpty {
                ContentUnavailableView("暂无日志", systemImage: "list.bullet.rectangle")
            } else {
                List(log.entries) { entry in
                    VStack(alignment: .leading, spacing: 3) {
                        Text("\(timestamp(entry)) · \(entry.category)")
                            .font(.caption.monospacedDigit())
                            .foregroundStyle(.secondary)
                        Text(entry.message)
                    }
                    .textSelection(.enabled)
                    .padding(.vertical, 4)
                }
            }
            HStack {
                Button("复制日志") {
                    let lines = schedulerEntries.map { "\($0.at.formatted(timeZone.day)) \($0.at.formatted(timeZone.clock)) [后台采集] \($0.message)" }
                        + log.entries.map { "\(timestamp($0)) [\($0.category)] \($0.message)" }
                    NSPasteboard.general.clearContents()
                    NSPasteboard.general.setString(lines.joined(separator: "\n"), forType: .string)
                }
                .disabled(log.entries.isEmpty && schedulerEntries.isEmpty)
                Spacer()
                Button("关闭") { dismiss() }
                    .keyboardShortcut(.cancelAction)
            }
        }
        .padding(20)
        .frame(minWidth: 500, idealWidth: 640, minHeight: 350, idealHeight: 440)
    }
}
