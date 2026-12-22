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
                if let failure {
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
        }.task(id: "\(refreshID)-\(site)-\(days)-\(property)-\(retry)") {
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
