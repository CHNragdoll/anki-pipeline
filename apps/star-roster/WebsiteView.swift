import Charts
import SwiftUI
import Security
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
    @AppStorage("metricsTimeZone") private var timeZone = MetricsTimeZone.beijing
    @WebsiteState private var site = "anki-pipeline"
    @WebsiteState private var reportMode = 0
    private var searchMode: Bool { reportMode == 2 }
    @WebsiteState private var customDomain = false
    @WebsiteState private var days = 28
    @WebsiteState private var report: SiteReport?
    @WebsiteState private var failure: String?
    @WebsiteState private var retry = 0
    @StateObject private var cloudflareStore = CloudflareLiveStore()
    @WebsiteState private var showingCloudflareConfig = false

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
                        ForEach(reportMode == 0 ? [0, 7, 28, 30, 90] : [7, 28, 90], id: \.self) { n in Text(n == 0 ? "近 24 小时" : "近 \(n) 天").tag(n) }
                    }.labelsHidden().frame(width: 110)
                    Button {
                        if reportMode == 0 { Task { await cloudflareStore.refresh(window:days==0 ? "24h" : String(days)) } }
                        else { retry += 1 }
                    } label: {
                        if reportMode == 0 && cloudflareStore.busy { ProgressView().controlSize(.small) }
                        else { Image(systemName:"arrow.clockwise") }
                    }.disabled(reportMode == 0 && cloudflareStore.busy)
                        .help(reportMode == 0 && cloudflareStore.configured ? "直接读取 Cloudflare 最新聚合数据" : "刷新官网归档")
                    if reportMode == 0 {
                        Button { showingCloudflareConfig=true } label: { Image(systemName:"gearshape") }
                            .help("本地实时配置")
                            .accessibilityLabel("本地实时配置")
                    }
                }
                HStack {
                    Picker("报表", selection: $reportMode) {
                        Text("Cloudflare 流量").tag(0)
                        Text("GA4 访问与下载").tag(1)
                        Text("Google 搜索").tag(2)
                    }.pickerStyle(.segmented).labelsHidden().frame(width: 380)
                    if searchMode && site == "anki-pipeline" {
                        Spacer()
                        Picker("域名", selection: $customDomain) {
                            Text("GitHub Pages").tag(false)
                            Text("kaoyan.dad.ac.cn").tag(true)
                        }.frame(width: 225)
                    }
                }
                if reportMode == 0 {
                    CloudflareSiteView(host: site == "anki-pipeline" ? "kaoyan.dad.ac.cn" : "yanxishi.dad.ac.cn", days:days,timeZone:timeZone,store:cloudflareStore)
                        .id("\(site)-\(days)-\(refreshID)")
                } else if searchMode {
                    let source = site == "anki-pipeline" && customDomain ? "kaoyan" : site
                    SiteSearchView(source: source, days: days)
                        .id("\(source)-\(days)-\(refreshID)-\(retry)")
                } else if let failure {
                    ContentUnavailableView("无法读取 GA4", systemImage: "exclamationmark.triangle",
                        description: Text(failure + "\n请在「搜索与下载」检查授权和属性 ID。"))
                } else if let r = report {
                    Text("GA4 · \(r.timezone ?? "属性时区") · 含今天，数据可能延迟。GA4 统计受隐私选项和浏览器限制，跨域访客可能重复。")
                        .foregroundStyle(.secondary)
                    HStack {
                        metric("浏览量 PV", r.views.formatted())
                        metric("访客数 UV", r.users.formatted())
                        metric("下载点击", r.clicks.formatted())
                        metric("下载点击率", r.views == 0 ? "—" : (Double(r.converted) / Double(r.views)).formatted(.percent.precision(.fractionLength(1))))
                    }
                    Text("点击率按发生过下载点击的浏览次数计算。同一页多次点击只计一次转化，实际下载请看「下载」。").font(.callout).foregroundStyle(.secondary)
                    if r.daily.isEmpty {
                        ContentUnavailableView("暂无浏览记录", systemImage: "chart.bar", description: Text("GA4 尚无此时段可读取的记录。请参照 Cloudflare 服务端统计。"))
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
        }.sheet(isPresented:$showingCloudflareConfig){CloudflareConfigSheet(store:cloudflareStore)}
        .onChange(of: reportMode) { _, mode in
            if mode != 0 && ![7,28,90].contains(days) { days = 28 }
        }.task(id: "\(reportMode)-\(refreshID)-\(site)-\(days)-\(property)-\(retry)") {
            guard reportMode == 1 else { return }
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

private struct CloudflareReport: Decodable {
    struct Day: Decodable, Identifiable {
        let host, date: String
        let requests, views, visits, sampleInterval: Int?
        let collectedAt: String
        var id: String { host + date }
    }
    let schemaVersion: Int
    let timezone, collectedAt: String
    struct UniqueDay: Decodable, Identifiable {
        let scope, date, collectedAt: String
        let visitors: Int
        var id: String { scope + date }
    }
    let days: [Day]
    let uvDays: [UniqueDay]?
    let uvStatus: [String: String]?
    struct Detail: Decodable {
        struct Row: Decodable {
            let host, label: String
            let count, visits: Int
        }
        let kind, window, start, end, collectedAt, status: String
        let rows: [Row]
    }
    let detailSets: [Detail]?
    let hourly: [Day]?
    let hourlyStatus: String?
}

// MARK: - Optional local Cloudflare analytics access
private enum CloudflareLocalError: Error { case keychain, credentials, helper, response }

private enum CloudflareKeychain {
    static let service="local.anki-pipeline.star-roster.cloudflare"
    static let account="zone-analytics-read"
    static let zonePreference="cloudflare.live.zoneID"
    static var query:[String:Any] {
        [kSecClass as String:kSecClassGenericPassword,
         kSecAttrService as String:service,
         kSecAttrAccount as String:account,
         kSecAttrSynchronizable as String:kCFBooleanFalse as Any]
    }
    static var zone:String {UserDefaults.standard.string(forKey:zonePreference) ?? ""}
    static func validZone(_ value:String)->Bool {value.range(of:"^[A-Fa-f0-9]{32}$",options:.regularExpression) != nil}
    static func validToken(_ value:String)->Bool {value.range(of:"^[A-Za-z0-9_-]{10,512}$",options:.regularExpression) != nil}
    static var configured:Bool {
        validZone(zone) && SecItemCopyMatching(query as CFDictionary,nil)==errSecSuccess
    }
    static func save(token:String,zone:String)throws {
        guard validToken(token),validZone(zone) else{throw CloudflareLocalError.credentials}
        let data=Data(token.utf8)
        let update=[kSecValueData as String:data]
        let status=SecItemUpdate(query as CFDictionary,update as CFDictionary)
        if status==errSecItemNotFound {
            var item=query;item[kSecValueData as String]=data
            guard SecItemAdd(item as CFDictionary,nil)==errSecSuccess else{throw CloudflareLocalError.keychain}
        } else if status != errSecSuccess {throw CloudflareLocalError.keychain}
        UserDefaults.standard.set(zone,forKey:zonePreference)
    }
    static func token()throws->String {
        var request=query;request[kSecReturnData as String]=true;request[kSecMatchLimit as String]=kSecMatchLimitOne
        var result:CFTypeRef?
        guard SecItemCopyMatching(request as CFDictionary,&result)==errSecSuccess,
              let data=result as? Data,let value=String(data:data,encoding:.utf8),validToken(value)
        else {throw CloudflareLocalError.keychain}
        return value
    }
    static func remove()throws {
        let status=SecItemDelete(query as CFDictionary)
        guard status==errSecSuccess || status==errSecItemNotFound else{throw CloudflareLocalError.keychain}
        UserDefaults.standard.removeObject(forKey:zonePreference)
    }
}

private enum CloudflareLocalHelper {
    static func collect(token:String,zone:String,window:String,previous:Data?) async throws->Data {
        // The credential and previous private aggregate are transmitted solely
        // through the child stdin pipe. No file, argv or environment secret.
        let input=try JSONSerialization.data(withJSONObject:[
            "token":token,"zone":zone,"window":window,
            "previous":try previous.map{try JSONSerialization.jsonObject(with:$0)} ?? NSNull()
        ])
        return try await Task.detached(priority:.utility){
            guard let helper=Bundle.main.url(forResource:"cloudflare_metrics",withExtension:"py"),
                  FileManager.default.isExecutableFile(atPath:"/usr/bin/python3") else{throw CloudflareLocalError.helper}
            let process=Process(),stdin=Pipe(),stdout=Pipe()
            process.executableURL=URL(fileURLWithPath:"/usr/bin/python3")
            process.arguments=[helper.path,"--local-json"]
            process.standardInput=stdin;process.standardOutput=stdout;process.standardError=FileHandle.nullDevice
            try process.run()
            let timeout=DispatchWorkItem{if process.isRunning{process.terminate()}}
            DispatchQueue.global(qos:.utility).asyncAfter(deadline:.now()+180,execute:timeout)
            defer{timeout.cancel()}
            DispatchQueue.global(qos:.utility).async {
                do{try stdin.fileHandleForWriting.write(contentsOf:input)}catch{}
                try? stdin.fileHandleForWriting.close()
            }
            let output=stdout.fileHandleForReading.readDataToEndOfFile()
            process.waitUntilExit()
            guard process.terminationStatus==0,!output.isEmpty else{throw CloudflareLocalError.response}
            return output
        }.value
    }
}

@MainActor
private final class CloudflareLiveStore:ObservableObject {
    @Published private(set)var configured=CloudflareKeychain.configured
    @Published private(set)var report:CloudflareReport?
    @Published private(set)var busy=false
    @Published private(set)var source="GitHub 加密归档"
    @Published private(set)var failure:String?
    @Published private(set)var status:String?
    private var currentBytes:Data?
    private var lastAttempt:Date?
    private func decode(_ bytes:Data)throws->CloudflareReport {
        let model=try Archive().decoder().decode(CloudflareReport.self,from:bytes)
        guard model.schemaVersion==1,model.timezone=="UTC",!model.days.isEmpty else{throw CloudflareLocalError.response}
        return model
    }
    func loadArchive(force:Bool=false) async {
        guard !busy else{return}
        busy=true;defer{busy=false}
        do {
            let bytes=try await Archive().encryptedExportRun(path:"latest-cloudflare.json.gpg")
            let value=try decode(bytes)
            if force || report==nil || value.collectedAt >= (report?.collectedAt ?? "") {
                currentBytes=bytes;report=value;source="GitHub 加密归档"
            }
            failure=nil;status=nil
        }catch{
            if report==nil {failure="无法读取加密归档，请检查网络和本机名单解密文件。"}
            else {status="云归档暂不可读，已保留已有数据。"}
        }
    }
    func refresh(window:String) async {
        guard !busy else{return}
        configured=CloudflareKeychain.configured
        guard configured else{await loadArchive(force:true);return}
        if let lastAttempt,Date().timeIntervalSince(lastAttempt)<30 {
            status="本地直连限频：两次请求间隔至少 30 秒，已保留最后成功数据。";return
        }
        if currentBytes==nil {await loadArchive()}
        guard !busy else{return}
        busy=true;lastAttempt=Date();status="正在直连 Cloudflare 读取最新聚合（所选时间范围）…"
        defer{busy=false}
        do {
            let secret=try CloudflareKeychain.token()
            let bytes=try await CloudflareLocalHelper.collect(token:secret,zone:CloudflareKeychain.zone,window:window,previous:currentBytes)
            let value=try decode(bytes)
            currentBytes=bytes;report=value;source="本地直连 Cloudflare"
            failure=nil;status=nil
        }catch{
            status="本地直连失败或不可用；未覆盖最后成功数据，仍可读取 GitHub 加密归档。请检查只读令牌、网络及 Zone ID。"
            if report==nil{failure="本地直连和云归档均不可用。"}
        }
    }
    func save(token:String,zone:String)throws{
        try CloudflareKeychain.save(token:token,zone:zone)
        configured=CloudflareKeychain.configured;status=nil;lastAttempt=nil
    }
    func remove()throws{
        try CloudflareKeychain.remove();configured=false;lastAttempt=nil;status=nil
    }
}

private struct CloudflareConfigSheet:View {
    @ObservedObject var store:CloudflareLiveStore
    @Environment(\.dismiss) private var dismiss
    @WebsiteState private var zone=CloudflareKeychain.zone
    @WebsiteState private var token=""
    @WebsiteState private var errorMessage:String?
    @WebsiteState private var confirmRemoval=false
    var body:some View {
        VStack(alignment:.leading,spacing:13) {
            Text("本地实时配置").font(.title2.bold())
            Text("仅使用 dad.ac.cn 的 Zone Analytics: Read 只读令牌。保存到 macOS 系统钥匙串，不上传 GitHub、不会显示已保存令牌。").foregroundStyle(.secondary)
            Label(store.configured ? "已保存本机直连配置" : "未配置：刷新仍读取 GitHub 加密归档",systemImage:store.configured ? "checkmark.shield.fill" : "lock")
            TextField("Cloudflare Zone ID（32位）",text:$zone).textFieldStyle(.roundedBorder)
            SecureField(store.configured ? "新令牌（仅替换时填写）" : "Cloudflare API Token",text:$token).textFieldStyle(.roundedBorder)
            if let errorMessage{Text(errorMessage).foregroundStyle(.red)}
            Text("直连仅在点击刷新时请求当前范围；不触发 GitHub Actions，不增加访客跟踪。Cloudflare 边缘聚合本身仍有延迟，失败保留已有报表。").font(.callout).foregroundStyle(.secondary)
            HStack {
                if store.configured {Button("移除本机配置",role:.destructive){confirmRemoval=true}}
                Spacer()
                Button("取消"){token="";dismiss()}
                Button("保存到钥匙串"){
                    do {try store.save(token:token.trimmingCharacters(in:.whitespacesAndNewlines),zone:zone.trimmingCharacters(in:.whitespacesAndNewlines));token="";dismiss()}
                    catch{errorMessage="无法保存。请检查 Zone ID、令牌格式和系统钥匙串权限。"}
                }.buttonStyle(.borderedProminent)
                    .disabled(!CloudflareKeychain.validZone(zone.trimmingCharacters(in:.whitespacesAndNewlines)) || !CloudflareKeychain.validToken(token.trimmingCharacters(in:.whitespacesAndNewlines)))
            }
        }.padding(24).frame(width:470)
        .confirmationDialog("移除本机 Cloudflare 令牌？",isPresented:$confirmRemoval){
            Button("移除本机配置",role:.destructive){
                do{try store.remove();token="";dismiss()}catch{errorMessage="无法移除本机钥匙串配置。"}
            }
        }message:{Text("仅删除本机保存的凭据，保留 GitHub Actions 的令牌和已采集归档。")}
    }
}

// Cloudflare maintains calendar-day buckets in UTC. Display the bucket's
// actual UTC boundaries converted to the user's chosen zone, never relabel
// an UTC total as a local-midnight daily total.
private struct VisitorTimeLabels {
    let zone: MetricsTimeZone
    func date(_ raw:String)->Date? {
        let iso = ISO8601DateFormatter()
        if let d=iso.date(from:raw) { return d }
        let f=DateFormatter()
        f.locale=Locale(identifier:"en_US_POSIX"); f.timeZone=TimeZone(secondsFromGMT:0)
        f.dateFormat="yyyy-MM-dd"
        return f.date(from:raw)
    }
    func format(_ raw:String,short:Bool=false,dayBucket:Bool=false)->String {
        guard let d=date(raw) else { return raw }
        let f=DateFormatter()
        f.locale=Locale(identifier:"en_US_POSIX"); f.timeZone=zone.value
        f.dateFormat=short ? (dayBucket ? "MM-dd" : "MM-dd HH:mm") : "yyyy-MM-dd HH:mm"
        if short || !dayBucket { return f.string(from:d) }
        let end=d.addingTimeInterval(86400)
        return f.string(from:d)+" → "+f.string(from:end)
    }
    func instant(_ raw:String)->String { format(raw) }
    var dayNote:String { zone == .beijing ? "日桶按官方 UTC 划分，显示为北京时间每日 08:00 至次日 08:00。" : "日桶按官方 UTC 00:00 至次日 00:00 划分。" }
}

private struct CloudflareSiteView: View {
    let host: String
    let days: Int
    let timeZone: MetricsTimeZone
    @ObservedObject var store:CloudflareLiveStore
    @WebsiteState private var trendMetric: VisitorMetric = .views
    @WebsiteState private var compare = false
    private var labels:VisitorTimeLabels { .init(zone:timeZone) }

    private func cutoff(for range:Int)->String {
        var calendar=Calendar(identifier:.gregorian)
        calendar.timeZone=TimeZone(secondsFromGMT:0)!
        let start=calendar.date(byAdding:.day,value:-(max(range,1)-1),to:calendar.startOfDay(for:Date())) ?? Date()
        let formatter=DateFormatter()
        formatter.locale=Locale(identifier:"en_US_POSIX"); formatter.timeZone=calendar.timeZone; formatter.dateFormat="yyyy-MM-dd"
        return formatter.string(from:start)
    }

    var body: some View {
        VStack(alignment:.leading,spacing:14) {
            if let report=store.report {
                let allRows=days == 0 ? (report.hourly ?? []) : report.days.filter{$0.date >= cutoff(for:days)}
                let rows=allRows.filter{$0.host==host}.sorted{$0.date<$1.date}
                let uvRows=(report.uvDays ?? []).filter{$0.scope=="dad.ac.cn" && $0.date>=cutoff(for:days == 0 ? 8 : days)}
                let latestUV=(report.uvDays ?? []).filter{$0.scope=="dad.ac.cn"}.max{$0.date<$1.date}
                HStack {
                    Text("Cloudflare 边缘统计").font(.headline)
                    Spacer()
                    Text(host).textSelection(.enabled).foregroundStyle(.secondary)
                }
                HStack {
                    Label(store.source,systemImage:store.source=="本地直连 Cloudflare" ? "bolt.horizontal" : "lock.shield")
                        .font(.caption.bold()).foregroundStyle(store.source=="本地直连 Cloudflare" ? Color.green : Color.secondary)
                    Text("\(timeZone.label) · 最近成功采集：\(labels.instant(report.collectedAt))").font(.callout).foregroundStyle(.secondary)
                    Spacer()
                    if store.configured { Button("读取云归档"){Task{await store.loadArchive(force:true)}}.buttonStyle(.link).disabled(store.busy) }
                }
                if let status=store.status { Text(status).font(.callout).foregroundStyle(store.busy ? Color.secondary : Color.orange) }
                Text("Cloudflare 聚合数据可能延迟、采样或修订；本地直连不等于逐个访客的即时事件。").font(.caption).foregroundStyle(.secondary)
                HStack {
                    metric("页面浏览 PV",rows.compactMap(\.views))
                    metric("访问次数 Visits",rows.compactMap(\.visits))
                    metric("HTTP 请求",rows.compactMap(\.requests))
                    GroupBox {
                        VStack(alignment:.leading,spacing:5) {
                            Text("全域 UV（最近完整日）").foregroundStyle(.secondary)
                            Text(latestUV?.visitors.formatted() ?? "—").font(.title.bold()).monospacedDigit()
                            Text(latestUV.map{labels.format($0.date,short:true,dayBucket:true)} ?? "无记录").font(.caption).foregroundStyle(.secondary)
                        }.padding(8).frame(maxWidth:.infinity,alignment:.leading)
                    }
                }
                Text("PV 是成功 HTML 浏览；Visits 是外站或直接进入；Requests 含静态资源；UV 是独立 IP 估算，仅全 dad.ac.cn 完整 UTC 日可得，不是站点或区间独立人数。").font(.callout).foregroundStyle(.secondary)
                Text("当前范围有 \(rows.count) 个\(days==0 ? "小时" : "日期")的站点记录；未记录不填零。"+labels.dayNote).font(.callout).foregroundStyle(.secondary)
                if days == 0 && report.hourlyStatus != "available" {
                    Text("本次小时数据未成功刷新；上次采集："+(rows.first.map{labels.instant($0.collectedAt)} ?? "无")).font(.callout).foregroundStyle(.secondary)
                }
                VisitorTrendChart(rows:allRows,uvRows:uvRows,selectedHost:host,hourly:days==0,labels:labels,metric:$trendMetric,compare:$compare)
                HostComparison(rows:allRows)
                VisitorDetailTable(rows:allRows.filter{compare || $0.host==host}, uvRows:uvRows, labels:labels, hourly:days==0)
                VisitorDetails(report:report,host:host,window:days==0 ? "24h" : String(days),labels:labels)
            } else if let failure=store.failure {
                ContentUnavailableView("无法读取 Cloudflare 私密统计",systemImage:"exclamationmark.triangle",description:Text(failure+"\n请确认工作流已成功采集及本机名单解密文件可用。"))
            } else { ProgressView("正在读取 Cloudflare 报表…").frame(maxWidth:.infinity) }
        }.task { await store.loadArchive() }
    }

    private func metric(_ title:String,_ values:[Int])->some View {
        GroupBox {
            VStack(alignment:.leading,spacing:6) {
                Text(title).foregroundStyle(.secondary)
                Text(values.isEmpty ? "—" : values.reduce(0,+).formatted()).font(.title.bold()).monospacedDigit()
            }.padding(8).frame(maxWidth:.infinity,alignment:.leading)
        }
    }
}

private struct VisitorDetailTable:View {
    let rows:[CloudflareReport.Day]
    let uvRows:[CloudflareReport.UniqueDay]
    let labels:VisitorTimeLabels
    let hourly:Bool
    @WebsiteState private var showAll=false
    private func number(_ n:Int?)->String { n?.formatted() ?? "—" }
    var body:some View {
        GroupBox("统一统计明细 · "+labels.zone.label) {
            VStack(alignment:.leading,spacing:8) {
                Grid(alignment:.leading,horizontalSpacing:14,verticalSpacing:7) {
                    GridRow { Text("主机 / 范围"); Text(hourly ? "小时 / 日" : "日桶起止"); Text("PV"); Text("Visits"); Text("Requests"); Text("UV") }.font(.callout.bold())
                    ForEach(Array(rows.sorted{ $0.date==$1.date ? $0.host<$1.host : $0.date>$1.date }.prefix(showAll ? rows.count : 12))) { row in
                        GridRow {
                            Text(row.host).lineLimit(1)
                            Text(labels.format(row.date,dayBucket:!hourly)).font(.caption)
                            Text(number(row.views)); Text(number(row.visits)); Text(number(row.requests)); Text("—")
                        }.monospacedDigit()
                    }
                    Divider().gridCellColumns(6)
                    ForEach(Array(uvRows.sorted{$0.date>$1.date}.prefix(showAll ? uvRows.count : 5))) { row in
                        GridRow {
                            Text("全域 dad.ac.cn").font(.callout.bold())
                            Text(labels.format(row.date,dayBucket:true)).font(.caption)
                            Text("—");Text("—");Text("—");Text(row.visitors.formatted()).foregroundStyle(.purple)
                        }.monospacedDigit()
                    }
                }.frame(maxWidth:.infinity,alignment:.leading)
                if rows.count>12 || uvRows.count>5 { Button(showAll ? "收起明细" : "查看全部明细") { showAll.toggle() }.buttonStyle(.link) }
                Text("子域 UV 当前 API 不提供；全域日 UV 独立列出，不能与 PV、Visits、Requests 或小时统计合并。"+(hourly ? "近24小时视图的全域UV展示近7个UTC整日记录。" : labels.dayNote)).font(.caption).foregroundStyle(.secondary)
            }.padding(6)
        }
    }
}

private enum VisitorMetric:String,CaseIterable,Identifiable {
    case views="PV",visits="Visits",requests="Requests",uv="UV"
    var id:String {rawValue}
    func value(_ row:CloudflareReport.Day)->Int? {
        switch self {case .views:row.views; case .visits:row.visits; case .requests:row.requests; case .uv:nil}
    }
}

private struct VisitorTrendChart: View {
    let rows:[CloudflareReport.Day]
    let uvRows:[CloudflareReport.UniqueDay]
    let selectedHost:String
    let hourly:Bool
    let labels:VisitorTimeLabels
    @Binding var metric:VisitorMetric
    @Binding var compare:Bool
    @WebsiteState private var hover:Int?
    @WebsiteState private var pinned:Int?
    @WebsiteState private var zoom:ClosedRange<Int>?
    @WebsiteState private var dragStart:Int?
    @WebsiteState private var dragEnd:Int?
    private var isUV:Bool {metric == .uv}
    private var times:[String] {Array(Set(isUV ? uvRows.map(\.date) : rows.map(\.date))).sorted()}
    private var points:[CloudflareReport.Day] {rows.filter{compare || $0.host==selectedHost}}
    private var chartRange:ClosedRange<Double>{
        if let zoom{return Double(zoom.lowerBound)...Double(max(zoom.lowerBound+1,zoom.upperBound))}
        return 0...Double(max(1,times.count-1))
    }
    private var axisTicks:[Double] {
        let lo=max(0,Int(chartRange.lowerBound)),hi=min(max(0,times.count-1),Int(chartRange.upperBound))
        return stride(from:lo,through:max(lo,hi),by:max(1,(hi-lo+5)/6)).map(Double.init)
    }
    private func index(_ date:String)->Int {times.firstIndex(of:date) ?? 0}
    private func dateLabel(_ i:Int)->String {
        guard times.indices.contains(i) else{return ""}
        return labels.format(times[i],short:true,dayBucket:isUV || !hourly)
    }
    private func color(_ host:String)->Color {host=="kaoyan.dad.ac.cn" ? .blue : (host=="dad.ac.cn" ? .purple : .orange)}
    private var hasData:Bool {isUV ? !uvRows.isEmpty : !points.compactMap(metric.value).isEmpty}
    private func reset(){zoom=nil;pinned=nil;hover=nil;dragStart=nil;dragEnd=nil}
    private func formatValue(_ x:Int?)->String{x?.formatted() ?? "—"}
    private func tooltip(_ pos:Int)->some View {
        let time=times[pos]
        return VStack(alignment:.leading,spacing:7) {
            Text(labels.format(time,dayBucket:isUV || !hourly)).font(.caption.bold())
            if isUV {
                if let row=uvRows.first(where:{$0.date==time}) {
                    HStack {Circle().fill(.purple).frame(width:8,height:8);Text("dad.ac.cn 全域 UV");Spacer();Text(row.visitors.formatted()).font(.callout.bold())}
                }
                Text("全域独立 IP 日估算").font(.caption2).foregroundStyle(.secondary)
            } else {
                ForEach(points.filter{$0.date==time}){row in
                    VStack(alignment:.leading,spacing:3) {
                        HStack { Circle().fill(color(row.host)).frame(width:8,height:8);Text(row.host).font(.caption.bold()) }
                        HStack(spacing:8) {
                            Text("PV "+formatValue(row.views))
                            Text("Visits "+formatValue(row.visits))
                            Text("Req "+formatValue(row.requests))
                        }.font(.caption.monospacedDigit())
                    }
                }
            }
        }.padding(9).frame(width:280,alignment:.leading)
            .background(.regularMaterial,in:RoundedRectangle(cornerRadius:9))
            .overlay(RoundedRectangle(cornerRadius:9).stroke(Color.secondary.opacity(0.3)))
            .shadow(color:.black.opacity(0.18),radius:5,y:2)
            .allowsHitTesting(false)
    }
    private func anchorValue(_ pos:Int)->Int {
        let time=times[pos]
        if isUV{return uvRows.first{$0.date==time}?.visitors ?? 0}
        return points.first{$0.host==selectedHost && $0.date==time}.flatMap(metric.value) ?? points.first{$0.date==time}.flatMap(metric.value) ?? 0
    }
    var body:some View {
        GroupBox {
            VStack(alignment:.leading,spacing:10) {
                HStack {
                    Text("访客趋势").font(.headline); Spacer()
                    Picker("指标",selection:$metric){ForEach(VisitorMetric.allCases){Text($0.rawValue).tag($0)}}.pickerStyle(.segmented).labelsHidden().frame(width:285)
                    Toggle("双站对照",isOn:$compare).toggleStyle(.switch).disabled(isUV)
                    Button("重置"){reset()}.disabled(zoom==nil && pinned==nil)
                }
                HStack(spacing:14){
                    if isUV {
                        Circle().fill(.purple).frame(width:8,height:8);Text("全域 dad.ac.cn · 完整 UTC 日去重").font(.caption)
                    } else {
                        Circle().fill(color(selectedHost)).frame(width:8,height:8);Text(selectedHost).font(.caption)
                        if compare {let other=selectedHost=="kaoyan.dad.ac.cn" ? "yanxishi.dad.ac.cn":"kaoyan.dad.ac.cn";Circle().fill(color(other)).frame(width:8,height:8);Text(other).font(.caption)}
                    }
                    Spacer();Text("拖拽缩放 · 点击固定 · 悬停预览").font(.caption).foregroundStyle(.secondary)
                }
                if isUV {
                    Text(hourly ? "小时 UV 不可得；此处切换至全域最近 7 个 UTC 完整日的单日 UV。" : "全域日 UV 不能按站拆分，也不能相加为多日独立访客。").font(.callout).foregroundStyle(.secondary)
                }
                if !hasData {Text("此范围未取得该指标").foregroundStyle(.secondary)}
                else{
                    Chart {
                        if isUV {
                            ForEach(uvRows){row in
                                LineMark(x:.value("时间",Double(index(row.date))),y:.value("UV",row.visitors)).foregroundStyle(Color.purple)
                                PointMark(x:.value("时间",Double(index(row.date))),y:.value("UV",row.visitors)).foregroundStyle(Color.purple).symbolSize(28)
                            }
                        }else{
                            ForEach(points){row in
                                if let value=metric.value(row){
                                    LineMark(x:.value("时间",Double(index(row.date))),y:.value(metric.rawValue,value)).foregroundStyle(by:.value("站点",row.host))
                                    PointMark(x:.value("时间",Double(index(row.date))),y:.value(metric.rawValue,value)).foregroundStyle(by:.value("站点",row.host)).symbolSize(24)
                                }
                            }
                        }
                        if let pos=pinned ?? hover {RuleMark(x:.value("选中",Double(pos))).foregroundStyle(.secondary.opacity(0.7)).lineStyle(.init(lineWidth:1,dash:[4,3]))}
                        if let start=dragStart,let end=dragEnd{RectangleMark(xStart:.value("起点",Double(min(start,end))),xEnd:.value("终点",Double(max(start,end)))).foregroundStyle(.blue.opacity(0.12))}
                    }
                    .chartForegroundStyleScale(["kaoyan.dad.ac.cn":Color.blue,"yanxishi.dad.ac.cn":Color.orange])
                    .chartLegend(.hidden)
                    .chartXScale(domain:chartRange)
                    .chartPlotStyle{$0.clipped()}
                    .chartXAxis {AxisMarks(values:axisTicks){v in AxisGridLine().foregroundStyle(.quaternary);AxisTick();AxisValueLabel{if let x=v.as(Double.self){Text(dateLabel(Int(x.rounded()))).font(.caption2)}}}}
                    .chartYAxis{AxisMarks(position:.leading)}
                    .frame(height:265)
                    .chartOverlay{proxy in
                        GeometryReader{geometry in
                            ZStack(alignment:.topLeading){
                                Rectangle().fill(.clear).contentShape(Rectangle())
                                    .onContinuousHover{phase in
                                        switch phase {
                                        case .active(let point):
                                            guard let frame=proxy.plotFrame.map({geometry[$0]}) else{return}
                                            if let value:Double=proxy.value(atX:point.x-frame.origin.x){hover=min(max(Int(value.rounded()),0),max(0,times.count-1))}
                                        case .ended:hover=nil
                                        }
                                    }
                                    .gesture(DragGesture(minimumDistance:0)
                                        .onChanged{g in
                                            guard let frame=proxy.plotFrame.map({geometry[$0]}),let a:Double=proxy.value(atX:g.startLocation.x-frame.origin.x),let b:Double=proxy.value(atX:g.location.x-frame.origin.x) else{return}
                                            dragStart=min(max(Int(a.rounded()),0),max(0,times.count-1));dragEnd=min(max(Int(b.rounded()),0),max(0,times.count-1))
                                        }
                                        .onEnded{_ in if let a=dragStart,let b=dragEnd{if abs(a-b)>0{zoom=min(a,b)...max(a,b);pinned=nil;hover=nil}else{pinned=pinned==a ? nil:a}};dragStart=nil;dragEnd=nil})
                                if dragStart==nil,let pos=pinned ?? hover,times.indices.contains(pos),
                                   let plot=proxy.plotFrame.map({geometry[$0]}),
                                   let x=proxy.position(forX:Double(pos)),
                                   let y=proxy.position(forY:anchorValue(pos)){
                                    let px=plot.minX+x,py=plot.minY+y
                                    let tx=min(max(px+150,145),max(145,geometry.size.width-145))
                                    let ty=min(max(py-30,65),max(65,geometry.size.height-70))
                                    tooltip(pos).position(x:tx,y:ty)
                                }
                            }
                        }
                    }
                }
            }.padding(8)
        }.onChange(of:metric){_,_ in reset()}
    }
}

private struct HostComparison: View {
    let rows: [CloudflareReport.Day]
    var body: some View {
        GroupBox("访问主机 · 仅两站") {
            VStack(alignment:.leading,spacing:8) {
                ForEach(["kaoyan.dad.ac.cn","yanxishi.dad.ac.cn"], id:\.self) { host in
                    let values = rows.filter{$0.host == host}
                    HStack {
                        Text(host).font(.callout)
                        Spacer()
                        Text("PV " + sum(values.compactMap(\.views))).monospacedDigit()
                        Text("Visits " + sum(values.compactMap(\.visits))).monospacedDigit()
                        Text("Requests " + sum(values.compactMap(\.requests))).monospacedDigit()
                    }
                }
            }.padding(6)
        }
    }
    private func sum(_ values:[Int])->String { values.isEmpty ? "—" : values.reduce(0,+).formatted() }
}

private struct VisitorDetails: View {
    let report: CloudflareReport
    let host,window: String
    let labels:VisitorTimeLabels
    private let panels: [(String,String)] = [("country","国家 / 地区"),("device","设备类型"),("browser","浏览器"),("os","操作系统"),("referer","来源主机"),("path","热门公开页面"),("status","HTTP 状态码"),("crawler","爬虫 / 访客分类")]
    var body: some View {
        VStack(alignment:.leading,spacing:12) {
            Text("访客分布").font(.title3.bold())
            Text("各面板由 Cloudflare 对实际所选范围独立聚合；成功 HTML 按 PV/Visits，HTTP 状态码与爬虫分类按 Requests。未知和不支持的指标不补零。")
                .font(.callout).foregroundStyle(.secondary)
            if window == "90" { Text("免费 API 仅可回查约 30 天；90 天历史趋势可保留，分布不可直接查询，故不显示不完整的排名。").foregroundStyle(.secondary) }
            else {
                LazyVGrid(columns:[GridItem(.adaptive(minimum:330),spacing:12,alignment:.top)],alignment:.leading,spacing:12) {
                    ForEach(panels,id:\.0) { panel in
                        VisitorRanking(title:panel.1, kind:panel.0, host:host,
                            detail:report.detailSets?.first{$0.kind == panel.0 && $0.window == window},labels:labels)
                    }
                }
            }
        }
    }
}

private struct VisitorRanking: View {
    let title,kind,host:String
    let detail:CloudflareReport.Detail?
    let labels:VisitorTimeLabels
    @WebsiteState private var search = ""
    @WebsiteState private var byVisits = false
    @WebsiteState private var ascending = false
    @WebsiteState private var expanded = false
    private var requestKind:Bool { kind == "status" || kind == "crawler" }
    private func count(_ row:CloudflareReport.Detail.Row)->Int { !requestKind && byVisits ? row.visits : row.count }
    private var raw: [CloudflareReport.Detail.Row] { detail?.rows.filter{$0.host == host} ?? [] }
    private var filtered: [CloudflareReport.Detail.Row] {
        raw.filter{search.isEmpty || name($0.label).localizedCaseInsensitiveContains(search) || $0.label.localizedCaseInsensitiveContains(search)}
            .sorted{ count($0) == count($1) ? $0.label < $1.label : (ascending ? count($0) < count($1) : count($0) > count($1)) }
    }
    private func name(_ label:String)->String {
        kind == "country" ? (Locale(identifier:"zh_CN").localizedString(forRegionCode:label) ?? label) : label
    }
    var body:some View {
        GroupBox {
            VStack(alignment:.leading,spacing:9) {
                HStack {
                    Text(title).font(.headline)
                    Spacer()
                    if !requestKind {
                        Picker("指标",selection:$byVisits) { Text("PV").tag(false); Text("Visits").tag(true) }
                            .labelsHidden().pickerStyle(.segmented).frame(width:120)
                    } else { Text("Requests").font(.caption).foregroundStyle(.secondary) }
                }
                if let detail, !raw.isEmpty {
                    if detail.status != "available" { Text(detail.status == "stale" ? "本次刷新失败，显示历史采集" : "结果可能截断，非完整总量").font(.caption).foregroundStyle(.orange) }
                    Text(labels.instant(detail.start)+" – "+labels.instant(detail.end)+" "+labels.zone.label).font(.caption2).foregroundStyle(.secondary)
                    HStack {
                        TextField("筛选",text:$search).textFieldStyle(.roundedBorder)
                        Button { ascending.toggle() } label: { Image(systemName:ascending ? "arrow.up" : "arrow.down") }.help("切换数值排序")
                    }
                    if kind == "country" {
                        WorldTrafficMap(counts: Dictionary(uniqueKeysWithValues: raw.map { ($0.label,count($0)) }))
                    }
                    let maximum = max(1,raw.map(count).max() ?? 1)
                    ForEach(Array(filtered.prefix(expanded ? 1000 : 8)),id:\.label) { row in
                        VStack(alignment:.leading,spacing:3) {
                            HStack { Text(name(row.label)).lineLimit(1).help(name(row.label)); Spacer(); Text(count(row).formatted()).monospacedDigit() }.font(.callout)
                            GeometryReader { g in
                                RoundedRectangle(cornerRadius:3).fill(.blue.opacity(0.15))
                                RoundedRectangle(cornerRadius:3).fill(.blue.opacity(0.65)).frame(width:g.size.width*Double(count(row))/Double(maximum))
                            }.frame(height:5)
                        }.accessibilityLabel(name(row.label)+" "+count(row).formatted())
                    }
                    if filtered.isEmpty { Text("没有匹配筛选的数据").foregroundStyle(.secondary) }
                    if filtered.count > 8 { Button(expanded ? "收起" : "显示全部 \(filtered.count) 项") { expanded.toggle() }.buttonStyle(.link) }
                    if kind == "path" { Text("只含已知的公开静态路由；不读取 URL 查询参数。").font(.caption).foregroundStyle(.secondary) }
                    if kind == "referer" { Text("仅具名显示已知公共来源；其他来源聚合。").font(.caption).foregroundStyle(.secondary) }
                    if kind == "crawler" { Text("Cloudflare 验证类别：未知/未验证不代表真人。").font(.caption).foregroundStyle(.secondary) }
                } else {
                    Text(detail?.status == "no_data" || detail?.status == "available" ? "此站在所选窗口无可核查记录" : "当前免费 API / 数据不可用")
                        .foregroundStyle(.secondary).font(.callout)
                    if detail?.status == "stale" { Text("本次刷新失败。").font(.caption).foregroundStyle(.secondary) }
                }
            }.padding(6)
        }
    }
}

private struct TrafficMapGeometry: Decodable {
    let land: [[[Double]]]
    let points: [String:[Double]]
    static let shared: TrafficMapGeometry? = {
        guard let url = Bundle.main.url(forResource:"TrafficMap",withExtension:"json"),
              let data = try? Data(contentsOf:url) else { return nil }
        return try? JSONDecoder().decode(Self.self,from:data)
    }()
}

private struct WorldTrafficMap: View {
    let counts: [String:Int]
    @WebsiteState private var hovered: String?
    @WebsiteState private var pinned: String?
    private func point(_ v:[Double], _ size:CGSize)->CGPoint {
        CGPoint(x:(v[0]+180)/360*size.width,y:(85-v[1])/145*size.height)
    }
    private func radius(_ n:Int,_ maximum:Int)->Double {
        3 + 12 * sqrt(Double(n)/Double(maximum))
    }
    private func closest(_ here:CGPoint,_ size:CGSize,_ map:TrafficMapGeometry)->String? {
        let available=map.points.filter{ counts[$0.key] != nil && $0.value.count == 2 }
        return available.map { code,coord in (code,hypot(point(coord,size).x-here.x,point(coord,size).y-here.y)) }
            .filter{$0.1<18}.min{$0.1<$1.1}?.0
    }
    var body: some View {
        if let map=TrafficMapGeometry.shared {
            VStack(alignment:.leading,spacing:5) {
                GeometryReader { geometry in
                    Canvas { context,size in
                        for polygon in map.land where polygon.count > 2 {
                            var path=Path()
                            path.move(to:point(polygon[0],size))
                            for coord in polygon.dropFirst() { path.addLine(to:point(coord,size)) }
                            path.closeSubpath()
                            context.fill(path,with:.color(Color.secondary.opacity(0.16)))
                        }
                        let maximum=max(1,counts.values.max() ?? 1)
                        for (code,count) in counts.sorted(by:{$0.value>$1.value}) {
                            guard let coord=map.points[code],coord.count == 2,count>0 else { continue }
                            let center=point(coord,size),r=radius(count,maximum)
                            let circle=Path(ellipseIn:CGRect(x:center.x-r,y:center.y-r,width:r*2,height:r*2))
                            context.fill(circle,with:.color(Color.blue.opacity(code == (pinned ?? hovered) ? 0.95 : 0.45)))
                            context.stroke(circle,with:.color(.blue),lineWidth:1)
                        }
                    }
                    .contentShape(Rectangle())
                    .onContinuousHover { phase in
                        switch phase {
                        case .active(let point): hovered=closest(point,geometry.size,map)
                        case .ended: hovered=nil
                        }
                    }
                    .gesture(DragGesture(minimumDistance:0).onEnded{ value in
                        let candidate=closest(value.location,geometry.size,map)
                        pinned=pinned == candidate ? nil : candidate
                    })
                }.frame(height:155).background(Color.secondary.opacity(0.05),in:RoundedRectangle(cornerRadius:8))
                if let code=pinned ?? hovered,let count=counts[code] {
                    Text((Locale(identifier:"zh_CN").localizedString(forRegionCode:code) ?? code)+" · "+count.formatted()).font(.caption.bold())
                } else {
                    Text("圆点为国家级聚合，大小代表数值；悬停或点按查看。").font(.caption2).foregroundStyle(.secondary)
                }
                Text("底图 Natural Earth（公有领域）· 仅示意地理分布，不表示政治边界。没有可映射坐标的地区仍列于排名。").font(.caption2).foregroundStyle(.secondary)
            }.accessibilityLabel("国家级流量分布图，下方列表包含明细")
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
