import Foundation

enum ExportDataset: String, CaseIterable, Identifiable, Sendable {
    case summary = "project_summary"
    case traffic = "github_traffic"
    case downloads = "release_downloads"
    case slots = "download_slots"
    case calendar = "commit_calendar"
    case stars = "star_counts"
    case models = "star_forecasts"
    case roster = "star_roster"
    case reconciliation = "star_reconciliation"
    case forks = "forks"
    case git = "git_commits"
    case workflow = "metrics_workflow_runs"
    case search = "search_console"
    case analytics = "ga4_download_clicks"

    var id: Self { self }
    var label: String {
        switch self {
        case .summary: "项目总览"
        case .traffic: "浏览、克隆、来源和热门路径"
        case .downloads: "发行版与文件下载"
        case .slots: "下载栏目"
        case .calendar: "提交日历"
        case .stars: "Star 数量"
        case .models: "Star 预测模型"
        case .roster: "Star 名单与增减明细"
        case .reconciliation: "Star 每日净增核对"
        case .forks: "Fork 数量与名单"
        case .git: "Git 提交"
        case .workflow: "采集运行、步骤和结果"
        case .search: "Google Search Console"
        case .analytics: "GA4 下载点击"
        }
    }

    var fieldLayouts: [String: [String]] {
        switch self {
        case .downloads:
            ["assets.*": ["release_tag", "original_filename", "created_at", "digest"],
             "legacy.*.files.*": ["release_tag", "filename", "download_count"]]
        case .models:
            ["forecasts_by_target_date.*.estimated_inputs": ["page_views", "unique_visitors", "download_change"]]
        case .search:
            ["days.*.keys": ["date"], "pages.*.keys": ["date", "page"],
             "queries.*.keys": ["date", "page", "query"]]
        default: [:]
        }
    }

    var timeBasis: String {
        switch self {
        case .traffic: "逐日流量按 GitHub 的 UTC 日期，来源与路径榜单按采集时间。"
        case .calendar: "以 GitHub 提交日历的 UTC 日期为准。"
        case .models: "按预测的目标日期筛选，同时保留模型签发时间。"
        case .search: "按 Search Console 的太平洋时区日期筛选。返回 Google 提供的最终数据及可见查询。"
        case .analytics: "按 GA4 属性日期筛选。属性时区保留在 timezone 字段。"
        case .reconciliation: "按北京时间核对，每日保留区间开始前的上一日基线供计算净增。"
        case .roster: "快照按采集时间。增减明细按可确定的 Star 时间或检测时间。"
        case .forks: "数量和名单快照按采集时间。"
        case .stars, .slots: "逐日序列保留源时区。带时间的采样按所选时区筛选。"
        case .git: "按提交者时间筛选，范围为本地仓库所有已读取的 refs 和 HEAD 可达提交。"
        case .workflow: "按运行创建时间筛选，包括成功与失败、历次尝试、步骤、Annotations 和产物信息。"
        case .summary, .downloads: "带时间的记录按所选时区筛选。累计值是该采样时刻的累计值。"
        }
    }
}

enum MetricsExportFormat: String, CaseIterable, Identifiable, Sendable {
    case json, csv, markdown
    var id: Self { self }
    var label: String {
        switch self {
        case .json: "JSON（推荐）"
        case .csv: "CSV（字段路径表）"
        case .markdown: "Markdown（附完整 JSON）"
        }
    }
    var fileExtension: String { self == .markdown ? "md" : rawValue }
}

struct MetricsExportRange: Sendable {
    let first: String?
    let last: String
    let start: Date?
    let end: Date
    let zone: TimeZone

    init(first: String?, last: String, zone: TimeZone) throws {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.timeZone = zone
        formatter.calendar = Calendar(identifier: .gregorian)
        formatter.dateFormat = "yyyy-MM-dd"
        self.first = first
        self.last = last
        self.zone = zone
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = zone
        guard let lastDate = formatter.date(from: last),
              let end = calendar.date(byAdding: .day, value: 1, to: lastDate) else { throw ExportError.range }
        self.end = end
        self.start = first.flatMap { formatter.date(from: $0) }
        if let first, first > last || start == nil { throw ExportError.range }
    }

    func includesDay(_ day: String) -> Bool { (first.map { day >= $0 } ?? true) && day <= last }

    func includes(_ date: Date) -> Bool { (start.map { date >= $0 } ?? true) && date < end }

    func includesTimestamp(_ timestamp: String) -> Bool {
        guard let date = MetricsExport.date(timestamp) else { return false }
        return includes(date)
    }
}

private enum ExportError: LocalizedError {
    case range, invalidSource
    var errorDescription: String? {
        switch self {
        case .range: "起止日期无效。"
        case .invalidSource: "数据源返回的格式无效。"
        }
    }
}

struct MetricsExport {
    typealias Object = [String: Any]
    typealias Progress = @Sendable (String) async -> Void
    let range: MetricsExportRange
    let datasets: Set<ExportDataset>
    let ga4Property: String
    let checkout: URL?

    private static let publicDatasets: Set<ExportDataset> = [.summary, .traffic, .downloads, .slots, .calendar, .stars, .models, .reconciliation, .forks]

    static func date(_ input: String) -> Date? {
        let formatter = ISO8601DateFormatter()
        if let date = formatter.date(from: input) { return date }
        formatter.formatOptions.insert(.withFractionalSeconds)
        return formatter.date(from: input)
    }

    static func object(_ data: Data) throws -> Object {
        guard let value = try JSONSerialization.jsonObject(with: data) as? Object else { throw ExportError.invalidSource }
        return value
    }

    private func filter(_ value: Any?, by test: (String) -> Bool) -> Object {
        (value as? Object ?? [:]).filter { test($0.key) }
    }

    private func keys(_ root: Object, _ keys: [String]) -> Object {
        var result: Object = [:]
        for key in keys { result[key] = root[key] }
        return result
    }

    // Point observations from an archived run exclude the rolling history required
    // to draw the dashboard. The dated series are exported once from the latest archive.
    func historicalSeries(_ root: Object) -> [ExportDataset: Object] {
        let history = root["history"] as? Object ?? [:]
        var traffic: Object = [:]
        for name in ["views", "clones"] { traffic[name] = filter(history[name], by: range.includesDay) }
        let popular = history["popular_traffic"] as? Object ?? [:]
        traffic["popular_traffic"] = popular.mapValues { filter($0, by: range.includesTimestamp) }

        let data = history["downloads"] as? Object ?? [:]
        var downloads = data
        for name in ["samples", "legacy"] { downloads[name] = filter(data[name], by: range.includesTimestamp) }
        // Asset IDs and slot IDs are dictionary keys from dated observations.
        let slots = (root["download_slots"] as? [Object] ?? []).map { slot in
            var result = slot
            for key in ["points", "utc_points"] {
                result[key] = (slot[key] as? [Object] ?? []).filter { row in
                    (row["day"] as? String).map(range.includesDay) ?? false
                }
            }
            return result
        }
        return [
            .traffic: traffic,
            .downloads: downloads,
            .slots: ["slots": slots, "release_tags": root["download_slot_releases"] ?? NSNull()],
            .calendar: ["commit_days_utc": filter(root["commit_days"], by: range.includesDay),
                        "coverage": keys(root, ["commit_coverage_start", "commit_coverage_end", "default_branch"])],
            .stars: ["daily_utc": filter(history["stars"], by: range.includesDay),
                     "daily_beijing": filter(history["stars_beijing"], by: range.includesDay)],
            .models: ["forecasts_by_target_date": filter(history["star_forecasts"], by: range.includesDay)],
        ]
    }

    private func observations(_ root: Object) -> [ExportDataset: Object] {
        let history = root["history"] as? Object ?? [:]
        var traffic = keys(root, ["traffic_sample", "traffic_unavailable"])
        traffic.merge(keys(history, ["views_window", "clones_window"])) { _, new in new }
        var summary = root
        for key in ["history", "traffic_sample", "traffic_unavailable", "download_slots",
                    "download_slot_releases", "commit_days", "current_stargazer_dates",
                    "star_roster_comparison", "current_assets", "release_totals",
                    "downloads_all_releases", "apkg_downloads_all_releases"] {
            summary.removeValue(forKey: key)
        }
        return [
            .summary: summary,
            .traffic: traffic,
            .downloads: keys(root, ["current_assets", "release_totals", "downloads_all_releases", "apkg_downloads_all_releases"]),
            .stars: keys(root, ["stars", "current_stargazer_dates", "star_roster_comparison"]),
            .forks: keys(root, ["forks"]),
        ]
    }

    func collect(report: Progress) async throws -> (Object, [ExportDataset: [String]], Bool) {
        var payload: [ExportDataset: Object] = [:]
        var issues: [ExportDataset: [String]] = [:]
        var samples: [ExportDataset: [Object]] = [:]
        let publicSelected = datasets.intersection(Self.publicDatasets)
        let rosterSelected = datasets.intersection([.roster, .reconciliation])
        let archiveDatasets = publicSelected.intersection([.summary, .traffic, .downloads, .calendar, .stars, .forks])
        let publicRuns = !archiveDatasets.isEmpty
        let needsArchive = publicRuns || !rosterSelected.isEmpty || datasets.contains(.forks)
        var latest: Object?
        if !publicSelected.isEmpty {
            await report("正在读取项目历史…")
            do {
                let data = try await OwnerMetricsAccess.latestSnapshot()
                let source = try Self.object(data)
                latest = source
                for (dataset, series) in historicalSeries(source) where datasets.contains(dataset) {
                    payload[dataset] = series
                }
            } catch {
                for item in publicSelected { issues[item, default: []].append("项目统计历史：\(error.localizedDescription)") }
            }
        }

        var rosterRows: [Object] = []
        var rosterEventRows: [Object] = []
        var forks: [Object] = []
        var chartRoster: Roster?
        if needsArchive {
            let archive = Archive()
            do {
                let owner = try await OwnerMetricsAccess.useOwnerArchive()
                var names = ["snapshot.json", "owner-snapshot.json.gpg"]
                if !rosterSelected.isEmpty { names.append("stargazers.json.gpg") }
                if datasets.contains(.forks) { names.append("forks.json.gpg") }
                let paths = try await archive.recordedPaths(names)
                let starPaths = paths["stargazers.json.gpg"] ?? []
                let forkPaths = Set(paths["forks.json.gpg"] ?? [])
                // Roster removals have only detection timestamps. All Star archives
                // are needed to find dated additions and their previous observations.
                if !rosterSelected.isEmpty {
                    let result = try await batch(starPaths.sorted() + ["latest-stargazers.json.gpg"],
                                                 label: "正在读取 Star 名单", report: report) { path in
                        try await archive.encryptedExportRun(path: path)
                    }
                    var decoded: [Date: Snapshot] = [:]
                    for (path, data) in result.rows {
                        do {
                            let row = try Self.object(data)
                            let snapshot = try archive.decoder().decode(Snapshot.self, from: data)
                            if range.includes(snapshot.collectedAt) {
                                rosterRows.append(["source": path, "observation": row])
                            }
                            if snapshot.users != nil, decoded[snapshot.collectedAt]?.changes == nil {
                                decoded[snapshot.collectedAt] = snapshot
                            }
                        } catch {
                            for item in rosterSelected { issues[item, default: []].append("\(path)：\(error.localizedDescription)") }
                        }
                    }
                    for item in rosterSelected { issues[item, default: []] += result.errors }
                    let roster = Roster(snapshots: decoded.values.sorted { $0.collectedAt < $1.collectedAt },
                                        unavailable: result.errors.count, nonComparable: 0)
                    chartRoster = roster
                    rosterEventRows = roster.events.filter { range.includes($0.time) }.map(Self.event)
                }

                if publicRuns {
                    let selectedRuns = archive.metricsRunPaths(paths, owner: owner).sorted()
                    let unavailableLegacy = archive.uncachedLegacyRunCount(paths, owner: owner, selected: selectedRuns)
                    if unavailableLegacy > 0 {
                        for item in archiveDatasets {
                            issues[item, default: []].append("有 \(unavailableLegacy) 个历史采集尚未迁移或缓存在本机；未通过旧公开地址读取。")
                        }
                    }
                    let result = try await batch(selectedRuns,
                                                 label: "正在读取采集归档", report: report) { path in
                        let data = try await archive.metricsRun(path: path, owner: owner)
                        var row = try Self.object(data)
                        let history = row["history"] as? Object ?? [:]
                        row["history"] = history.filter { ["views_window", "clones_window"].contains($0.key) }
                        return try JSONSerialization.data(withJSONObject: row)
                    }
                    var archivedCalendar: [String: (Date, Any)] = [:]
                    for (path, data) in result.rows {
                        do {
                            let row = try Self.object(data)
                            guard let time = row["collected_at"] as? String, let collectedAt = Self.date(time) else { throw ExportError.invalidSource }
                            if datasets.contains(.calendar) {
                                for (day, count) in filter(row["commit_days"], by: range.includesDay) {
                                    if (archivedCalendar[day]?.0 ?? .distantPast) < collectedAt {
                                        archivedCalendar[day] = (collectedAt, count)
                                    }
                                }
                            }
                            guard range.includes(collectedAt) else { continue }
                            record(row, time, path, into: &samples)
                        } catch {
                            for item in publicSelected { issues[item, default: []].append("\(path)：\(error.localizedDescription)") }
                        }
                    }
                    if datasets.contains(.calendar) {
                        let latestDays = payload[.calendar]?["commit_days_utc"] as? Object ?? [:]
                        payload[.calendar, default: [:]]["commit_days_utc"] = archivedCalendar.mapValues { $0.1 }
                            .merging(latestDays) { _, latest in latest }
                    }
                    for item in archiveDatasets { issues[item, default: []] += result.errors }
                    if datasets.contains(.forks) {
                        let result = try await batch(forkPaths.sorted() + ["latest-forks.json.gpg"], label: "正在读取 Fork 名单", report: report) { path in
                            try await archive.encryptedExportRun(path: path)
                        }
                        for (path, data) in result.rows {
                            do {
                                let row = try Self.object(data)
                                guard let time = row["collected_at"] as? String, Self.date(time) != nil else { throw ExportError.invalidSource }
                                if range.includesTimestamp(time) { forks.append(["source": path, "observation": row]) }
                            } catch {
                                issues[.forks, default: []].append("\(path)：\(error.localizedDescription)")
                            }
                        }
                        issues[.forks, default: []] += result.errors
                    }
                }
            } catch is CancellationError {
                throw CancellationError()
            } catch {
                for item in archiveDatasets.union(rosterSelected) {
                    issues[item, default: []].append("采集归档：\(error.localizedDescription)")
                }
            }
        }
        if publicRuns, let latest, let time = latest["collected_at"] as? String, range.includesTimestamp(time),
           !(samples[.summary] ?? samples[.stars] ?? samples[.downloads] ?? samples[.traffic] ?? samples[.forks] ?? [])
                .contains(where: { $0["collected_at"] as? String == time }) {
            record(latest, time, OwnerMetricsArchive.required ? "owner-bundle" : "snapshot.json", into: &samples)
        }
        for (item, points) in samples {
            payload[item, default: [:]]["collection_samples"] = points.sorted {
                ($0["collected_at"] as? String ?? "", $0["source"] as? String ?? "") <
                ($1["collected_at"] as? String ?? "", $1["source"] as? String ?? "")
            }
        }
        for item in archiveDatasets.intersection([.summary, .traffic, .downloads, .stars, .forks]) {
            if payload[item]?["collection_samples"] == nil {
                payload[item, default: [:]]["collection_samples"] = [Object]()
            }
        }
        if datasets.contains(.roster) {
            payload[.roster] = ["snapshots": rosterRows, "events": rosterEventRows]
        }
        if datasets.contains(.forks) {
            payload[.forks, default: [:]]["roster_snapshots"] = forks
        }
        if datasets.contains(.reconciliation), let latest {
            do {
                let data = try JSONSerialization.data(withJSONObject: latest)
                let metrics = try Archive().decoder().decode(ProjectMetrics.self, from: data)
                payload[.reconciliation] = ["days": metrics.reconciliation(with: chartRoster)
                    .filter { range.includesDay($0.date) }.map(Self.reconciliation)]
            } catch {
                issues[.reconciliation, default: []].append(error.localizedDescription)
            }
        }
        if datasets.contains(.git) {
            await report("正在读取 Git 提交…")
            do {
                let commits = try GitRepository(directory: checkout).exportCommits(from: range.start, through: range.end)
                payload[.git] = ["commits": commits]
            } catch { issues[.git, default: []].append(error.localizedDescription) }
        }
        if datasets.contains(.workflow) {
            await report("正在读取采集运行记录…")
            do {
                let history = try await MetricsWorkflow.exportRuns(in: range, report: report)
                payload[.workflow] = ["runs": history.runs]
                issues[.workflow, default: []] += history.errors
            } catch is CancellationError { throw CancellationError() }
            catch { issues[.workflow, default: []].append(error.localizedDescription) }
        }
        var authorizationRequired = false
        let google = datasets.intersection([.search, .analytics])
        if !google.isEmpty {
            await report("正在读取 Google 报表…")
            do {
                var args = ["report", "--start", range.first ?? "2015-01-01", "--end", range.last,
                            "--property", ga4Property.trimmingCharacters(in: .whitespacesAndNewlines)]
                for item in ExportDataset.allCases where google.contains(item) {
                    args += ["--source", item == .search ? "search" : "analytics"]
                }
                let result = try Self.object(await GoogleReport.data(args))
                authorizationRequired = result["authorizationRequired"] as? Bool == true
                for item in google {
                    let key = item == .search ? "search" : "analytics"
                    if let rows = result[key] as? Object { payload[item] = rows }
                    else { issues[item, default: []].append((result[key + "Error"] ?? result["error"]) as? String ?? "来源未返回数据。") }
                }
            } catch {
                for item in google { issues[item, default: []].append(error.localizedDescription) }
            }
        }
        try Task.checkCancellation()
        let result = ExportDataset.allCases.filter(datasets.contains).map { item -> Object in
            let data = payload[item] ?? [:]
            let errors = issues[item] ?? []
            return ["id": item.rawValue, "label": item.label, "time_basis": item.timeBasis,
                    "status": errors.isEmpty ? "ok" : data.isEmpty ? "unavailable" : "partial",
                    "issues": errors, "array_field_names": item.fieldLayouts, "data": data]
        }
        let issueCount = issues.values.reduce(0) { $0 + $1.count }
        return (["schema_version": 1, "sources_read_without_errors": issueCount == 0, "repository": "CHNragdoll/anki-pipeline",
                 "exported_at": ISO8601DateFormatter().string(from: .now),
                 "range": ["first_date_inclusive": range.first.map { $0 as Any } ?? NSNull(),
                           "last_date_inclusive": range.last, "timezone": range.zone.identifier],
                 "notes": ["dates": "ISO 8601. Date-only series use their source time zone.",
                           "counts": "Counts are occurrences. 'uniques' is the source's distinct count for its period.",
                           "downloads": "Downloads and GA4 clicks measure different events. Archived cumulative observations are not summed.",
                           "history": "Rolling histories are from the latest published snapshot. Collection samples preserve per-run observations. The commit calendar also includes older dates from available archived runs.",
                           "metadata": "Asset dictionaries may include reference metadata from outside the range."],
                 "datasets": result], issues, authorizationRequired)
    }

    private func record(_ row: Object, _ time: String, _ path: String, into samples: inout [ExportDataset: [Object]]) {
        for (item, data) in observations(row) where datasets.contains(item) && !data.isEmpty {
            samples[item, default: []].append(["collected_at": time, "source": path, "observation": data])
        }
    }

    private static func event(_ event: StarEvent) -> Object {
        let iso = ISO8601DateFormatter()
        return ["user_id": event.star.id, "login": event.star.login,
                "kind": event.added ? "added" : "removed", "baseline": event.baseline,
                "time": iso.string(from: event.time), "detected_at": iso.string(from: event.detectedAt),
                "previous_at": iso.string(from: event.previousAt), "time_is_exact": event.exactTime != nil]
    }

    private static func reconciliation(_ row: DayReconciliation) -> Object {
        let iso = ISO8601DateFormatter()
        func reading(_ point: ProjectMetrics.Reading?) -> Any {
            guard let point else { return NSNull() }
            return ["count": point.count, "collected_at": iso.string(from: point.collectedAt)]
        }
        return ["day_beijing": row.date, "before": reading(row.before), "after": reading(row.after),
                "net": row.net.map { $0 as Any } ?? NSNull(), "has_roster": row.hasRoster,
                "sampled_net": row.sampledNetChange.map { $0 as Any } ?? NSNull(),
                "corrected_before_count": row.beforeCorrection.map { $0 as Any } ?? NSNull(),
                "corrected_after_count": row.afterCorrection.map { $0 as Any } ?? NSNull(),
                "baseline_at": row.baseline.map { iso.string(from: $0.collectedAt) as Any } ?? NSNull(),
                "sample_times": row.samples.map { iso.string(from: $0.collectedAt) },
                "additions": row.additions.map(event), "removals": row.removals.map(event)]
    }

    private struct ArchiveRead: Sendable {
        let path: String
        let data: Data?
        let issue: String?
    }

    private func batch(_ paths: [String], label: String, report: Progress,
                       read: @escaping @Sendable (String) async throws -> Data) async throws -> (rows: [(String, Data)], errors: [String]) {
        var rows: [(String, Data)] = []
        var errors: [String] = []
        await report("\(label) 0 / \(paths.count)…")
        for start in stride(from: 0, to: paths.count, by: 8) {
            try Task.checkCancellation()
            let end = min(start + 8, paths.count)
            await withTaskGroup(of: ArchiveRead.self) { group in
                for path in paths[start..<end] {
                    group.addTask {
                        do { return ArchiveRead(path: path, data: try await read(path), issue: nil) }
                        catch { return ArchiveRead(path: path, data: nil, issue: error.localizedDescription) }
                    }
                }
                for await result in group {
                    if let data = result.data { rows.append((result.path, data)) }
                    if let issue = result.issue { errors.append("\(result.path)：\(issue)") }
                    let completed = rows.count + errors.count
                    if completed.isMultiple(of: 2) || completed == paths.count {
                        await report("\(label) \(completed) / \(paths.count)…")
                    }
                }
            }
        }
        try Task.checkCancellation()
        return (rows.sorted { $0.0 < $1.0 }, errors.sorted())
    }

    static func write(_ object: Object, format: MetricsExportFormat, to url: URL) throws {
        try Task.checkCancellation()
        switch format {
        case .json:
            let data = try JSONSerialization.data(withJSONObject: object, options: [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes])
            try data.write(to: url, options: .atomic)
        case .markdown:
            let data = try JSONSerialization.data(withJSONObject: object, options: [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes])
            let json = String(decoding: data, as: UTF8.self)
            let indented = json.split(separator: "\n", omittingEmptySubsequences: false).map { "    " + $0 }.joined(separator: "\n")
            let output = "# Star 记录 · 数据导出\n\n完整数据以 JSON 附在下方。日期、时间口径和来源状态见字段说明。\n\n" + indented + "\n"
            try Data(output.utf8).write(to: url, options: .atomic)
        case .csv:
            let staging = url.deletingLastPathComponent().appendingPathComponent(".star-export-\(UUID().uuidString).tmp")
            defer { try? FileManager.default.removeItem(at: staging) }
            _ = FileManager.default.createFile(atPath: staging.path, contents: nil)
            let handle = try FileHandle(forWritingTo: staging)
            do {
                try handle.write(contentsOf: Data("\u{feff}json_pointer,node_type,value_json\r\n".utf8))
                var buffer = Data()
                func add(_ value: Any, at path: String) throws {
                    try Task.checkCancellation()
                    let kind: String
                    let scalar: String
                    if value is Object {
                        kind = "object"; scalar = ""
                    } else if value is [Any] {
                        kind = "array"; scalar = ""
                    } else {
                        scalar = String(decoding: try JSONSerialization.data(withJSONObject: value,
                                        options: [.fragmentsAllowed, .withoutEscapingSlashes]), as: UTF8.self)
                        kind = value is NSNull ? "null" : value is String ? "string" :
                            (scalar == "true" || scalar == "false" ? "boolean" : "number")
                    }
                    func cell(_ text: String) -> String { "\"" + text.replacingOccurrences(of: "\"", with: "\"\"") + "\"" }
                    buffer.append(contentsOf: ("\(cell(path)),\(kind),\(cell(scalar))\r\n").utf8)
                    if buffer.count >= 65536 { try handle.write(contentsOf: buffer); buffer.removeAll(keepingCapacity: true) }
                    if let rows = value as? [Any] {
                        for (index, row) in rows.enumerated() { try add(row, at: path + "/\(index)") }
                    } else if let fields = value as? Object {
                        for key in fields.keys.sorted() {
                            let escaped = key.replacingOccurrences(of: "~", with: "~0").replacingOccurrences(of: "/", with: "~1")
                            try add(fields[key]!, at: path + "/" + escaped)
                        }
                    }
                }
                try add(object, at: "")
                try handle.write(contentsOf: buffer)
                try handle.close()
            } catch {
                try? handle.close()
                throw error
            }
            if FileManager.default.fileExists(atPath: url.path) {
                _ = try FileManager.default.replaceItemAt(url, withItemAt: staging)
            } else { try FileManager.default.moveItem(at: staging, to: url) }
        }
    }
}
