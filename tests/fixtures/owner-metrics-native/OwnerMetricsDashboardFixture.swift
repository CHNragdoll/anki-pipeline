import SwiftUI

@MainActor final class OwnerRehearsalModel: ObservableObject {
    @Published var ready = false
    @Published var message = "正在验证授权密文…"
    private var attempted = false
    func load() async {
        guard !attempted else { return }
        attempted = true
        guard CommandLine.arguments.count == 3 else {
            message = "请用 --args 指定本机 pointer.json 与 artifact.zip。"
            return
        }
        do {
            try await OwnerMetricsArchive.shared.beginRehearsal(
                pointer: URL(fileURLWithPath: CommandLine.arguments[1]),
                zip: URL(fileURLWithPath: CommandLine.arguments[2]))
            message = "已验证真实密文 · 隔离验收 · 不写正式缓存，不启动自动采集"
            ready = true
        } catch {
            message = "密文验收失败：\(error.localizedDescription)"
        }
    }
}

struct OwnerRehearsalApp: App {
    @StateObject private var model = OwnerRehearsalModel()
    var body: some Scene {
        WindowGroup("Star 所有者统计隔离验收") {
            VStack(spacing: 0) {
                Text(model.message).padding()
                if model.ready {
                    ProjectDashboard(roster: nil, gitHistory: GitHistoryModel(), refreshID: 0, timeZone: .beijing)
                } else {
                    Spacer()
                }
            }.frame(minWidth: 1150, minHeight: 750)
              .task { await model.load() }
        }
    }
}
OwnerRehearsalApp.main()
