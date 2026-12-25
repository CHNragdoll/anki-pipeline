import Foundation
import SwiftUI

private typealias SourceViewState<Value> = SwiftUI.State<Value>

// The owner-only encrypted snapshot is separate from GitHub Release counts.
struct DownloadSourceReport: Decodable {
    struct Row: Decodable {
        let day, source, release, asset: String
        let subject, coverage: String
        let requests: Int
        var format: String { (asset as NSString).pathExtension.uppercased() }
    }
    let version: Int
    let zone, start, end, collectedAt: String
    let rows: [Row]
    static let sources = [("website", "官网"), ("legacy", "旧 .github.io"), ("readme", "主 README")]
    func selected(days: Int, release: String, format: String, subject: String = "", coverage: String = "") -> [Row] {
        var cal = Calendar(identifier: .gregorian)
        cal.timeZone = TimeZone(secondsFromGMT: 8 * 3600)!
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX"); f.calendar = cal; f.timeZone = cal.timeZone
        f.dateFormat = "yyyy-MM-dd"
        guard let last = f.date(from: end), let first = cal.date(byAdding: .day, value: 1-days, to: last) else { return [] }
        let lower = max(start, f.string(from: first))
        return rows.filter { $0.day >= lower && $0.day <= end &&
            (release.isEmpty || $0.release == release) && (format.isEmpty || $0.format == format) &&
            (subject.isEmpty || $0.subject == subject) && (coverage.isEmpty || $0.coverage == coverage) }
    }
}

struct DownloadSourcesView: View {
    let refreshID: Int
    @SourceViewState private var report: DownloadSourceReport?
    @SourceViewState private var loading = false
    @SourceViewState private var error = false
    @SourceViewState private var days = 7
    @SourceViewState private var release = ""
    @SourceViewState private var format = ""
    @SourceViewState private var subject = ""
    @SourceViewState private var coverage = ""
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                Text("下载来源").font(.title2.bold())
                Text("按入口统计请求次数，不是独立人数、传输完成次数或 GitHub Release 下载量。未经过统计的直接下载没有来源。")
                    .foregroundStyle(.secondary)
                if loading { ProgressView("正在读取加密归档…") }
                if error {
                    Text(report == nil ? "未取得来源归档：可能尚未启用采集，或网络、解密密钥不可用。没有数据不代表零次。" : "刷新失败，保留上次归档。")
                        .foregroundStyle(.secondary)
                }
                if let report { details(report) }
            }.frame(maxWidth: .infinity, alignment: .leading).padding(20)
        }.task(id: refreshID) {
            loading = true; error = false
            defer { if !Task.isCancelled { loading = false } }
            do {
                let data = try await Archive().encryptedExportRun(path: "latest-download-sources.json.gpg")
                let updated = try JSONDecoder().decode(DownloadSourceReport.self, from: data)
                guard updated.version == 1, updated.zone == "Asia/Shanghai" else { throw CocoaError(.coderInvalidValue) }
                if !Task.isCancelled { report = updated }
            } catch { if !Task.isCancelled { self.error = true } }
        }
    }
    @ViewBuilder private func details(_ report: DownloadSourceReport) -> some View {
        let rows = report.selected(days: days, release: release, format: format, subject: subject, coverage: coverage)
        let total = rows.reduce(0) { $0 + $1.requests }
        Text("统计日截止 \(report.end)（北京时间） · 归档 \(report.collectedAt)").font(.caption)
        Picker("统计窗口", selection: $days) {
            Text("当日").tag(1); Text("近 7 天").tag(7); Text("近 30 天").tag(30)
        }.pickerStyle(.segmented)
        HStack {
            Picker("资料类别", selection: $release) {
                Text("全部 Release").tag("")
                ForEach(Set(report.rows.map(\.release)).sorted(), id: \.self) { Text($0).tag($0) }
            }
            Picker("文件类型", selection: $format) {
                Text("全部").tag("")
                ForEach(Set(report.rows.map(\.format)).sorted(), id: \.self) { Text($0).tag($0) }
            }
        }
        HStack {
            Picker("科目", selection: $subject) {
                Text("全部").tag("")
                ForEach(Set(report.rows.map(\.subject)).sorted(), id: \.self) { Text($0).tag($0) }
            }
            Picker("覆盖年份／版次", selection: $coverage) {
                Text("全部").tag("")
                ForEach(Set(report.rows.map(\.coverage)).sorted(), id: \.self) { Text($0).tag($0) }
            }
        }
        Text("已归因 \(total) 次").font(.headline)
        ForEach(DownloadSourceReport.sources, id: \.0) { source, label in
            let count = rows.filter { $0.source == source }.reduce(0) { $0 + $1.requests }
            let share = total > 0 ? Double(count) / Double(total) : 0
            HStack {
                Text(label).frame(width: 110, alignment: .leading)
                ProgressView(value: share)
                Text(total > 0 ? String(format:"%d 次 · %.1f%%", count, share*100) : "0 次 · —")
                    .monospacedDigit().frame(minWidth: 105, alignment: .trailing)
            }
        }
        Divider()
        Text("每日来源与文件").font(.headline)
        LazyVStack(alignment: .leading, spacing: 4) {
            ForEach(Array(rows.reversed().enumerated()), id: \.offset) { _, row in
                HStack {
                    Text(row.day).monospacedDigit()
                    Text(DownloadSourceReport.sources.first { $0.0 == row.source }?.1 ?? row.source)
                    Text(row.asset).textSelection(.enabled)
                    Spacer(); Text("\(row.requests) 次").monospacedDigit()
                }.font(.caption)
            }
        }
    }
}
