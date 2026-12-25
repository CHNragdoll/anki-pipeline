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
    // v1 reports before timestamp collection contain daily rows only. The
    // optional detail buckets are a subset of these authoritative totals.
    struct Event: Decodable {
        let occurredAt, source, release, asset: String
        let subject, coverage: String
        let requests: Int
    }
    struct Key: Hashable {
        let day, source, release, asset: String
        init(_ row: Row) {
            day = row.day; source = row.source; release = row.release; asset = row.asset
        }
        init(day: String, event: Event) {
            self.day = day; source = event.source; release = event.release; asset = event.asset
        }
    }
    struct Detail {
        let row: Row
        let occurredAt: Date?
        let requests: Int
        var key: Key { Key(row) }
    }
    struct Projection {
        let rows: [Detail]
        let inconsistent: Bool
    }
    let version: Int
    let zone, start, end, collectedAt: String
    let rows: [Row]
    let events: [Event]?
    let eventsTruncated: Bool?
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

    // Reconcile every included event against the daily row's Beijing day and
    // immutable file/source key. The archive can be truncated or concurrently
    // sampled; show a date-only remainder rather than assuming or inventing a
    // timestamp. If an event group exceeds its authoritative daily total, do
    // not display contradictory details for that group.
    func requestDetails() -> Projection {
        let beijing = DateFormatter()
        beijing.locale = Locale(identifier: "en_US_POSIX")
        beijing.calendar = Calendar(identifier: .gregorian)
        beijing.timeZone = TimeZone(identifier: "Asia/Shanghai")!
        beijing.dateFormat = "yyyy-MM-dd"
        let plain = ISO8601DateFormatter()
        let fractional = ISO8601DateFormatter()
        fractional.formatOptions.insert(.withFractionalSeconds)
        let grouped = Dictionary(grouping: rows, by: Key.init)
        var buckets: [Key: [Date: Int]] = [:]
        var rejected = Set<Key>()
        var inconsistent = false
        for event in events ?? [] {
            guard event.requests > 0,
                  let time = plain.date(from: event.occurredAt) ?? fractional.date(from: event.occurredAt) else {
                inconsistent = true; continue
            }
            let key = Key(day: beijing.string(from: time), event: event)
            guard let daily = grouped[key], daily.count == 1, !rejected.contains(key),
                  daily[0].requests > 0 else { inconsistent = true; continue }
            let (count, overflow) = (buckets[key]?[time] ?? 0).addingReportingOverflow(event.requests)
            guard !overflow, count <= daily[0].requests else {
                rejected.insert(key); buckets.removeValue(forKey: key); inconsistent = true
                continue
            }
            buckets[key, default: [:]][time] = count
        }
        var result: [Detail] = []
        for row in rows where row.requests > 0 {
            let key = Key(row)
            var count = 0
            let entries = rejected.contains(key) ? [:] : buckets[key] ?? [:]
            var overflow = false
            for amount in entries.values {
                let (sum, over) = count.addingReportingOverflow(amount)
                if over || sum > row.requests { overflow = true; break }
                count = sum
            }
            if overflow {
                inconsistent = true
                result.append(.init(row: row, occurredAt: nil, requests: row.requests))
                continue
            }
            for (time, amount) in entries {
                result.append(.init(row: row, occurredAt: time, requests: amount))
            }
            if row.requests > count {
                result.append(.init(row: row, occurredAt: nil, requests: row.requests - count))
            }
        }
        result.sort {
            if $0.row.day != $1.row.day { return $0.row.day > $1.row.day }
            if $0.occurredAt != $1.occurredAt {
                return ($0.occurredAt ?? .distantPast) > ($1.occurredAt ?? .distantPast)
            }
            return ($0.row.source, $0.row.release, $0.row.asset) < ($1.row.source, $1.row.release, $1.row.asset)
        }
        return Projection(rows: result, inconsistent: inconsistent)
    }

    static func date(_ value: String) -> Date? {
        let parser = ISO8601DateFormatter()
        if let date = parser.date(from: value) { return date }
        parser.formatOptions.insert(.withFractionalSeconds)
        return parser.date(from: value)
    }
}

struct DownloadSourcesView: View {
    let refreshID: Int
    let timeZone: MetricsTimeZone
    @SourceViewState private var report: DownloadSourceReport?
    @SourceViewState private var loading = false
    @SourceViewState private var error = false
    @SourceViewState private var days = 7
    @SourceViewState private var release = ""
    @SourceViewState private var format = ""
    @SourceViewState private var subject = ""
    @SourceViewState private var coverage = ""
    @SourceViewState private var projection: DownloadSourceReport.Projection?
    @SourceViewState private var detailPage = 0
    private let pageSize = 100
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
                // A complete 30-day detail archive may contain tens of thousands
                // of seconds. Decode and reconcile off the main/UI actor once.
                let (updated, details) = try await Task.detached(priority: .utility) {
                    let decoded = try JSONDecoder().decode(DownloadSourceReport.self, from: data)
                    guard decoded.version == 1, decoded.zone == "Asia/Shanghai",
                          decoded.rows.allSatisfy({ $0.requests >= 0 }) else { throw CocoaError(.coderInvalidValue) }
                    return (decoded, decoded.requestDetails())
                }.value
                if !Task.isCancelled { report = updated; projection = details; detailPage = 0 }
            } catch { if !Task.isCancelled { self.error = true } }
        }
        .onChange(of: days) { _, _ in detailPage = 0 }
        .onChange(of: release) { _, _ in detailPage = 0 }
        .onChange(of: format) { _, _ in detailPage = 0 }
        .onChange(of: subject) { _, _ in detailPage = 0 }
        .onChange(of: coverage) { _, _ in detailPage = 0 }
    }
    @ViewBuilder private func details(_ report: DownloadSourceReport) -> some View {
        let rows = report.selected(days: days, release: release, format: format, subject: subject, coverage: coverage)
        let total = rows.reduce(0) { $0 + $1.requests }
        let stamp = DownloadSourceReport.date(report.collectedAt).map {
            "\($0.formatted(timeZone.day)) \($0.formatted(timeZone.clock))（\(timeZone.label)）"
        } ?? report.collectedAt
        Text("统计日截止 \(report.end)（北京时间） · 归档 \(stamp)").font(.caption)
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
        requestHistory(rows: rows, truncated: report.eventsTruncated == true)
    }

    @ViewBuilder private func requestHistory(rows: [DownloadSourceReport.Row], truncated: Bool) -> some View {
        let selected = Set(rows.map(DownloadSourceReport.Key.init))
        let detail = (projection?.rows ?? []).filter { selected.contains($0.key) }
        let timed = detail.reduce(0) { $0 + ($1.occurredAt == nil ? 0 : $1.requests) }
        let untimed = detail.reduce(0) { $0 + ($1.occurredAt == nil ? $1.requests : 0) }
        let pageCount = max(1, (detail.count + pageSize - 1) / pageSize)
        let page = min(detailPage, pageCount - 1)
        let visible = Array(detail.dropFirst(page * pageSize).prefix(pageSize))
        Text("下载请求时刻与每日来源").font(.headline)
        Text("精确时刻按\(timeZone.label)显示，统计日仍按北京时间；已知时刻 \(timed) 次，时刻未知 \(untimed) 次。旧记录或未收录时刻的剩余请求仅展示日期，不推测时间，也不与汇总重复计数。")
            .font(.caption).foregroundStyle(.secondary)
        if truncated {
            Text("服务端时刻明细已截断，未包含的请求保留为日期汇总。").font(.caption).foregroundStyle(.secondary)
        }
        if projection?.inconsistent == true {
            Text("部分时刻明细无效或与汇总不一致；保留原日期统计。").font(.caption).foregroundStyle(.secondary)
        }
        if detail.isEmpty {
            Text("当前条件暂无来源记录。").font(.callout).foregroundStyle(.secondary)
        } else {
            HStack {
                Text("第 \(page + 1) / \(pageCount) 页 · 共 \(detail.count) 条明细").font(.caption)
                Spacer()
                Button("上一页") { detailPage = max(0, page - 1) }.disabled(page == 0)
                Button("下一页") { detailPage = min(pageCount - 1, page + 1) }.disabled(page + 1 == pageCount)
            }
            LazyVStack(alignment: .leading, spacing: 6) {
                ForEach(Array(visible.enumerated()), id: \.offset) { _, item in
                    HStack {
                        VStack(alignment: .leading, spacing: 1) {
                            if let time = item.occurredAt {
                                Text("\(time.formatted(timeZone.day)) \(time.formatted(timeZone.clock))").monospacedDigit()
                                Text(timeZone.label).font(.caption2).foregroundStyle(.secondary)
                            } else {
                                Text(item.row.day).monospacedDigit()
                                Text("日期汇总 · 时刻未知（北京时间）").font(.caption2).foregroundStyle(.secondary)
                            }
                        }.frame(minWidth: 165, alignment: .leading)
                        Text(DownloadSourceReport.sources.first { $0.0 == item.row.source }?.1 ?? item.row.source)
                            .frame(minWidth: 80, alignment: .leading)
                        Text(item.row.asset).textSelection(.enabled)
                        Spacer()
                        Text("\(item.requests) 次").monospacedDigit()
                    }.font(.caption)
                }
            }
        }
    }
}
