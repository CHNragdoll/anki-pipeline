import Charts
import SwiftUI
private typealias WebsiteState<Value> = SwiftUI.State<Value>

private struct SiteReport: Decodable {
    struct Row: Decodable {
        let label: String
        let count, users: Int
    }
    let views, users, clicks, converted: Int
    let timezone: String?
    let daily, pages, sources, hosts: [Row]
}

private struct SiteResponse: Decodable {
    let website: SiteReport?
    let websiteError, analyticsError, error: String?
}

struct WebsiteView: View {
    let refreshID: Int
    @AppStorage("acquisitionGA4Property") private var property = ""
    @WebsiteState private var site = "anki-pipeline"
    @WebsiteState private var searchMode = false
    @WebsiteState private var customDomain = false
    @WebsiteState private var days = 28
    @WebsiteState private var report: SiteReport?
    @WebsiteState private var failure: String?
    @WebsiteState private var retry = 0

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 18) {
                HStack {
                    Text("官网访问").font(.title2.bold())
                    Spacer()
                    Picker("站点", selection: $site) {
                        Text("考研资料库").tag("anki-pipeline")
                        Text("研习室").tag("yanxishi")
                    }.pickerStyle(.segmented).labelsHidden().frame(width: 210)
                    Picker("范围", selection: $days) {
                        ForEach([7, 28, 90], id: \.self) { n in Text("近 \(n) 天").tag(n) }
                    }.labelsHidden().frame(width: 110)
                    Button { retry += 1 } label: { Image(systemName: "arrow.clockwise") }.help("刷新官网数据")
                }
                HStack {
                    Picker("报表", selection: $searchMode) {
                        Text("访问与下载").tag(false)
                        Text("Google 搜索").tag(true)
                    }.pickerStyle(.segmented).labelsHidden().frame(width: 230)
                    if searchMode && site == "anki-pipeline" {
                        Spacer()
                        Picker("域名", selection: $customDomain) {
                            Text("GitHub Pages").tag(false)
                            Text("kaoyan.dad.ac.cn").tag(true)
                        }.frame(width: 225)
                    }
                }
                if searchMode {
                    let source = site == "anki-pipeline" && customDomain ? "kaoyan" : site
                    SiteSearchView(source: source, days: days)
                        .id("\(source)-\(days)-\(refreshID)-\(retry)")
                } else if let failure {
                    ContentUnavailableView("无法读取 GA4", systemImage: "exclamationmark.triangle",
                        description: Text(failure + "\n请在「搜索与下载」检查授权和属性 ID。"))
                } else if let r = report {
                    Text("GA4 · \(r.timezone ?? "属性时区") · 含今天，数据可能延迟。仅统计同意的访问，跨域访客可能重复。")
                        .foregroundStyle(.secondary)
                    HStack {
                        metric("浏览量 PV", r.views.formatted())
                        metric("访客数 UV", r.users.formatted())
                        metric("下载点击", r.clicks.formatted())
                        metric("下载点击率", r.views == 0 ? "—" : (Double(r.converted) / Double(r.views)).formatted(.percent.precision(.fractionLength(1))))
                    }
                    Text("点击率按发生过下载点击的浏览次数计算。同一页多次点击只计一次转化，实际下载请看「下载」。").font(.callout).foregroundStyle(.secondary)
                    if r.daily.isEmpty {
                        ContentUnavailableView("暂无浏览记录", systemImage: "chart.bar", description: Text("官网启用统计后，访客同意的浏览才会计入。"))
                    } else {
                        GroupBox("每日浏览量 · 仅显示有记录的日期") {
                            Chart(r.daily, id: \.label) { row in
                                BarMark(x: .value("日期", String(row.label.suffix(4))), y: .value("浏览", row.count))
                            }.frame(height: 156).padding()
                        }
                        ranking("访问域名", r.hosts)
                        ranking("热门页面", r.pages)
                        ranking("会话来源", r.sources)
                    }
                } else {
                    ProgressView("正在读取 GA4…").frame(maxWidth: .infinity)
                }
            }.frame(maxWidth: 840, alignment: .leading).padding(28).frame(maxWidth: .infinity)
        }.task(id: "\(searchMode)-\(refreshID)-\(site)-\(days)-\(property)-\(retry)") {
            guard !searchMode else { return }
            report = nil
            failure = nil
            do {
                let bytes = try await GoogleReport.data(["report", "--source", site, "--days", String(days), "--property", property])
                let result = try JSONDecoder().decode(SiteResponse.self, from: bytes)
                guard !Task.isCancelled else { return }
                report = result.website
                if report == nil { failure = result.websiteError ?? result.analyticsError ?? result.error ?? "报表不可用" }
            } catch {
                if !Task.isCancelled { failure = error.localizedDescription }
            }
        }
    }

    private func metric(_ title: String, _ value: String) -> some View {
        GroupBox {
            VStack(alignment: .leading, spacing: 6) {
                Text(title).foregroundStyle(.secondary)
                Text(value).font(.title.bold()).monospacedDigit()
            }.padding(8).frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    private func ranking(_ title: String, _ rows: [SiteReport.Row]) -> some View {
        GroupBox(title) {
            ForEach(rows, id: \.label) { row in
                HStack {
                    Text(row.label).textSelection(.enabled)
                    Spacer()
                    Text("\(row.count) 次浏览 · \(row.users) 位访客").monospacedDigit().foregroundStyle(.secondary)
                }.padding(6)
            }
        }
    }
}

private struct SiteSearchResult: Decodable {
    struct Totals: Decodable {
        let impressions, clicks: Int
        let position, ctr: Double
    }
    struct Report: Decodable {
        let site, start, end: String
        let total: Totals?
        let queries: [GoogleReport.SearchRow]
    }
    let siteSearch: Report?
    let siteSearchError, searchError, error: String?
}

private struct SiteSearchView: View {
    let source: String
    let days: Int
    @WebsiteState private var report: SiteSearchResult.Report?
    @WebsiteState private var failure: String?
    @WebsiteState private var filter = ""
    @WebsiteState private var sort = "展示量"
    @WebsiteState private var page = 0
    private let size = 30

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            if let failure {
                ContentUnavailableView("无法读取 Search Console", systemImage: "exclamationmark.triangle",
                    description: Text(failure + "\n可在「搜索与下载」检查 Google 授权。"))
            } else if let report {
                HStack {
                    Text("Google Search Console").font(.headline)
                    Spacer()
                    Text(report.site).textSelection(.enabled).foregroundStyle(.secondary)
                }
                Text("\(report.start) 至 \(report.end) · 太平洋时间 · 仅显示 Google 已确定的网页搜索数据，最近几天可能有延迟。")
                    .font(.callout).foregroundStyle(.secondary)
                let total = report.total
                let hasViews = (total?.impressions ?? 0) > 0
                HStack {
                    metric("展示量", total?.impressions.formatted() ?? "—")
                    metric("点击量", total?.clicks.formatted() ?? "—")
                    metric("点击率", hasViews ? percent(total?.ctr ?? 0) : "—")
                    metric("平均排名", hasViews ? position(total?.position ?? 0) : "—")
                }
                if source == "kaoyan" {
                    Text("此域名与 GitHub Pages 共用内容，搜索数据可能归入 GitHub Pages 规范网址。")
                        .font(.callout).foregroundStyle(.secondary)
                }
                if report.queries.isEmpty {
                    ContentUnavailableView("暂无可显示的搜索关键词", systemImage: "magnifyingglass",
                        description: Text("当前时段没有关键词明细。新站数据可能延迟，低频搜索词也可能被隐藏。"))
                } else {
                    keywords(report.queries)
                }
            } else {
                ProgressView("正在读取 Search Console…").frame(maxWidth: .infinity)
            }
        }.task {
            do {
                let bytes = try await GoogleReport.data(["report", "--source", "gsc-" + source, "--days", String(days)])
                let data = try JSONDecoder().decode(SiteSearchResult.self, from: bytes)
                guard !Task.isCancelled else { return }
                report = data.siteSearch
                if report == nil { failure = data.siteSearchError ?? data.searchError ?? data.error ?? "报表不可用" }
            } catch {
                if !Task.isCancelled { failure = error.localizedDescription }
            }
        }
    }

    private func position(_ n: Double) -> String {
        n > 0 ? n.formatted(.number.precision(.fractionLength(1))) : "—"
    }

    private func percent(_ n: Double) -> String {
        n.formatted(.percent.precision(.fractionLength(2)))
    }

    private func metric(_ title: String, _ value: String) -> some View {
        GroupBox {
            VStack(alignment: .leading, spacing: 6) {
                Text(title).foregroundStyle(.secondary)
                Text(value).font(.title.bold()).monospacedDigit()
            }.padding(8).frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    private func keywords(_ rows: [GoogleReport.SearchRow]) -> some View {
        let term = filter.trimmingCharacters(in: .whitespacesAndNewlines)
        let filtered = rows.filter { term.isEmpty || ($0.keys.first ?? "").localizedCaseInsensitiveContains(term) }
        let ordered = filtered.sorted { a, b in
            switch sort {
            case "点击量": return a.clicks > b.clicks
            case "点击率": return a.ctr > b.ctr
            case "平均排名": return a.position < b.position
            default: return a.impressions > b.impressions
            }
        }
        let last = max(0, (ordered.count - 1) / size)
        let current = min(page, last)
        return GroupBox {
            VStack(alignment: .leading, spacing: 10) {
                HStack {
                    Text("搜索关键词 · \(ordered.count)").font(.headline)
                    Spacer()
                    TextField("筛选关键词", text: $filter).frame(width: 170)
                    Picker("排序", selection: $sort) {
                        ForEach(["展示量", "点击量", "点击率", "平均排名"], id: \.self) { Text($0) }
                    }.frame(width: 140)
                }
                Text("排名越小越靠前。Google 会隐藏部分低频词，顶部总数包含这些搜索，不随筛选变化。")
                    .font(.callout).foregroundStyle(.secondary)
                Grid(alignment: .trailing, horizontalSpacing: 20, verticalSpacing: 9) {
                    GridRow {
                        Text("关键词").frame(maxWidth: .infinity, alignment: .leading)
                        Text("展示量"); Text("点击量"); Text("点击率"); Text("平均排名")
                    }.foregroundStyle(.secondary)
                    Divider()
                    ForEach(ordered.dropFirst(current * size).prefix(size), id: \.keys) { row in
                        GridRow {
                            Text(row.keys.first ?? "—").textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading)
                            Text(row.impressions.formatted())
                            Text(row.clicks.formatted())
                            Text(percent(row.ctr))
                            Text(position(row.position))
                        }
                    }
                }.monospacedDigit()
                if ordered.isEmpty { Text("没有匹配的关键词").foregroundStyle(.secondary) }
                if last > 0 {
                    HStack {
                        Spacer()
                        Button("上一页") { page -= 1 }.disabled(current == 0)
                        Text("\(current + 1) / \(last + 1)").monospacedDigit()
                        Button("下一页") { page += 1 }.disabled(current == last)
                    }
                }
            }.padding(10)
        }.onChange(of: filter) { page = 0 }.onChange(of: sort) { page = 0 }
    }
}
