import SwiftUI
import UniformTypeIdentifiers

// The State property wrapper is available on macOS 14.
typealias ExportState<Value> = SwiftUI.State<Value>

struct MetricsExportView: View {
    let timeZone: MetricsTimeZone
    @Environment(\.dismiss) private var dismiss
    @AppStorage("acquisitionGA4Property") private var ga4Property = ""
    @AppStorage("metricsExportFormat") private var format = MetricsExportFormat.json
    @AppStorage("metricsExportFolder") private var lastFolder = ""
    @ExportState private var first: Date
    @ExportState private var last: Date
    @ExportState private var allTime = false
    @ExportState private var datasets = Set(ExportDataset.allCases)
    @ExportState private var task: Task<Void, Never>?
    @ExportState private var progress = ""
    @ExportState private var error: String?
    @ExportState private var saved: URL?
    @ExportState private var sourceIssues: [ExportDataset: [String]] = [:]
    @ExportState private var authorizationRequired = false
    @ExportState private var reconnecting = false
    @ExportState private var reconnected = false
    @ExportState private var choosingLocation = false

    init(timeZone: MetricsTimeZone) {
        self.timeZone = timeZone
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = timeZone.value
        let today = calendar.startOfDay(for: .now)
        _last = ExportState(initialValue: today)
        _first = ExportState(initialValue: calendar.date(byAdding: .day, value: -29, to: today) ?? today)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("导出项目数据").font(.title2.weight(.semibold))
            Form {
                Section("日期范围 · \(timeZone.label)") {
                    Toggle("全部可用日期", isOn: $allTime)
                    if !allTime {
                        DatePicker("开始日期", selection: $first, displayedComponents: .date)
                        DatePicker("结束日期（含当天）", selection: $last, displayedComponents: .date)
                    }
                }
                Section("导出内容") {
                    HStack {
                        Text("已选 \(datasets.count) / \(ExportDataset.allCases.count)")
                            .foregroundStyle(.secondary)
                        Spacer()
                        Button("全选") { datasets = Set(ExportDataset.allCases) }.buttonStyle(.borderless)
                        Button("清空") { datasets.removeAll() }.buttonStyle(.borderless)
                    }
                    LazyVGrid(columns: [GridItem(.flexible(), alignment: .leading),
                                        GridItem(.flexible(), alignment: .leading)], spacing: 10) {
                        ForEach(ExportDataset.allCases) { item in
                            Toggle(item.label, isOn: Binding(
                                get: { datasets.contains(item) },
                                set: { enabled in
                                    if enabled { datasets.insert(item) } else { datasets.remove(item) }
                                }))
                            .help(item.timeBasis)
                            .accessibilityIdentifier("export-\(item.rawValue)")
                        }
                    }
                    .padding(.vertical, 5)
                }
                Section("文件") {
                    Picker("格式", selection: $format) {
                        ForEach(MetricsExportFormat.allCases) { value in Text(value.label).tag(value) }
                    }
                    LabeledContent("保存位置", value: lastFolder.isEmpty ? "保存时选择" : lastFolder)
                        .lineLimit(1)
                        .help(lastFolder)
                }
            }
            .formStyle(.grouped)
            .disabled(task != nil || choosingLocation || reconnecting)
            if task != nil {
                HStack(spacing: 8) {
                    ProgressView().controlSize(.small)
                    Text(progress)
                }
                .font(.callout)
                .accessibilityIdentifier("export-progress")
            }
            if reconnected {
                Text("Google 已重新连接。请重新导出以补齐所选来源。").foregroundStyle(.secondary)
            }
            if let error {
                Text(error).foregroundStyle(.red)
            }
            if let saved {
                let failed = ExportDataset.allCases.filter { !(sourceIssues[$0] ?? []).isEmpty }
                Text(failed.isEmpty ? "已保存 \(saved.lastPathComponent)" : "已保存部分数据 · 涉及来源：\(failed.map(\.label).joined(separator: "、"))")
                    .foregroundStyle(failed.isEmpty ? Color.secondary : Color.orange)
                    .accessibilityIdentifier("export-result")
                if !failed.isEmpty {
                    DisclosureGroup("查看来源问题") {
                        ScrollView {
                            VStack(alignment: .leading, spacing: 8) {
                                ForEach(failed) { dataset in
                                    Text(dataset.label).fontWeight(.semibold)
                                    ForEach(Array((sourceIssues[dataset] ?? []).enumerated()), id: \.offset) { _, issue in
                                        Text(issue)
                                    }
                                }
                            }
                            .frame(maxWidth: .infinity, alignment: .leading)
                        }
                        .frame(maxHeight: 110)
                        .font(.caption)
                    }
                }
                if authorizationRequired {
                    Button(reconnecting ? "等待 Google 授权…" : "重新连接 Google") {
                        Task { await reconnectGoogle() }
                    }
                    .disabled(reconnecting)
                }
                Button("在 Finder 中显示") { NSWorkspace.shared.activateFileViewerSelecting([saved]) }
                    .buttonStyle(.link)
            }
            HStack {
                Spacer()
                Button(task == nil ? "关闭" : "取消导出") {
                    if let task { task.cancel() } else { dismiss() }
                }
                .keyboardShortcut(.cancelAction)
                Button("选择位置并导出…", action: chooseLocation)
                    .keyboardShortcut(.defaultAction)
                    .accessibilityIdentifier("export-choose-location")
                    .disabled(datasets.isEmpty || (!allTime && first > last) || task != nil || choosingLocation || reconnecting)
            }
        }
        .padding(22)
        .frame(width: 620, height: 585)
        .environment(\.timeZone, timeZone.value)
        .interactiveDismissDisabled(task != nil || choosingLocation || reconnecting)
    }

    private func reconnectGoogle() async {
        reconnecting = true
        error = nil
        defer { reconnecting = false }
        do {
            let result = try await GoogleReport.read(["reconnect"])
            if result.ok == true {
                authorizationRequired = false
                reconnected = true
            } else {
                error = result.error ?? "Google 授权未完成。"
            }
        } catch {
            self.error = "无法启动 Google 授权。"
        }
    }

    private func chooseLocation() {
        let range: MetricsExportRange
        let end = (allTime ? Date.now : last).formatted(timeZone.day)
        do {
            range = try MetricsExportRange(first: allTime ? nil : first.formatted(timeZone.day), last: end,
                                           zone: timeZone.value)
        } catch {
            self.error = error.localizedDescription
            return
        }
        let panel = NSSavePanel()
        let choice = format
        panel.allowedContentTypes = [UTType(filenameExtension: choice.fileExtension) ?? .plainText]
        panel.canCreateDirectories = true
        panel.nameFieldStringValue = "star-roster-\(range.first ?? "all")-\(range.last).\(choice.fileExtension)"
        if !lastFolder.isEmpty { panel.directoryURL = URL(fileURLWithPath: lastFolder, isDirectory: true) }
        choosingLocation = true
        panel.begin { response in
            choosingLocation = false
            guard response == .OK, let url = panel.url else { return }
            save(range: range, format: choice, to: url)
        }
    }

    private func save(range: MetricsExportRange, format: MetricsExportFormat, to url: URL) {
        error = nil
        saved = nil
        sourceIssues = [:]
        reconnected = false
        authorizationRequired = false
        progress = "正在准备导出…"
        let exporter = MetricsExport(range: range, datasets: datasets, ga4Property: ga4Property,
                                     checkout: GitRepository.checkoutDirectory())
        task = Task {
            let worker = Task.detached(priority: .utility) {
                let (object, issues, auth) = try await exporter.collect { message in
                    await MainActor.run { progress = message }
                }
                await MainActor.run { progress = "正在写入文件…" }
                try MetricsExport.write(object, format: format, to: url)
                return (issues, auth)
            }
            defer { task = nil }
            do {
                let (issues, auth) = try await withTaskCancellationHandler {
                    try await worker.value
                } onCancel: {
                    worker.cancel()
                }
                sourceIssues = issues
                authorizationRequired = auth
                lastFolder = url.deletingLastPathComponent().path
                saved = url
            } catch is CancellationError {
                progress = ""
            } catch {
                self.error = error.localizedDescription
            }
        }
    }
}
