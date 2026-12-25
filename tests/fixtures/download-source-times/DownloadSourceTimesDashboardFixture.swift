// Isolated, labeled synthetic visual fixture. Never reads owner archives or affects real counts.
import Foundation
import SwiftUI

struct Archive {
    func cachedDownloadSources() async -> Data? { nil }
    func latestDownloadSources() async throws -> (data:Data,cachedFallback:Bool) {
        (try await encryptedExportRun(path:"latest-download-sources.json.gpg"),false)
    }
    private func encryptedExportRun(path: String) async throws -> Data {
        precondition(path == "latest-download-sources.json.gpg")
        return Data("""
        {"version":1,"zone":"Asia/Shanghai","start":"2026-11-27","end":"2026-12-26","collectedAt":"2026-12-25T17:02:04.603Z",
         "rows":[
            {"day":"2026-12-25","source":"readme","release":"math-exams","asset":"fixture-historical.pdf","subject":"数学","coverage":"合成","requests":2},
            {"day":"2026-12-26","source":"website","release":"math-exams","asset":"all-math1-questions-20261108.pdf","subject":"数学","coverage":"合成","requests":3},
            {"day":"2026-12-26","source":"legacy","release":"math-exams","asset":"fixture-timed.apkg","subject":"数学","coverage":"合成","requests":1}
         ],"events":[
            {"occurredAt":"2026-12-25T16:40:51Z","source":"legacy","release":"math-exams","asset":"fixture-timed.apkg","subject":"数学","coverage":"合成","requests":1,
             "pages":[{"url":"https://chnragdoll.github.io/anki-pipeline/math/","evidence":"matching-referrer","requests":1}]},
            {"occurredAt":"2026-12-25T16:02:04Z","source":"website","release":"math-exams","asset":"all-math1-questions-20261108.pdf","subject":"数学","coverage":"合成","requests":2,
             "pages":[{"url":"https://kaoyan.dad.ac.cn/math/","evidence":"matching-referrer","requests":1},{"url":"https://kaoyan.dad.ac.cn/catalog/math-exams/","evidence":"tagged","requests":1}]},
            {"occurredAt":"2026-12-25T15:42:07Z","source":"readme","release":"math-exams","asset":"fixture-historical.pdf","subject":"数学","coverage":"合成","requests":1,
             "pages":[{"url":"https://github.com/CHNragdoll/anki-pipeline","evidence":"readme-entry","requests":1}]}
         ],"eventsTruncated":false,
         "reconciliation":{"version":1,"method":"release_delta_minus_requests","coverageSince":"2026-12-25T16:00:00Z","asOf":"2026-12-25T17:02:04Z",
           "assets":{
             "1":{"release":"math-exams","asset":"all-math1-questions-20261108.pdf","subject":"数学","coverage":"合成"},
             "2":{"release":"math-exams","asset":"fixture-timed.apkg","subject":"数学","coverage":"合成"},
             "3":{"release":"math-exams","asset":"fixture-unmatched.pdf","subject":"数学","coverage":"合成"}
           },
           "intervals":[{"start":"2026-12-25T16:00:00Z","end":"2026-12-25T17:00:00Z","rows":[
                {"assetId":"1","status":"estimated","rawDelta":7,"tracked":2,"unknown":5},
                {"assetId":"2","status":"estimated","rawDelta":3,"tracked":1,"unknown":2},
                {"assetId":"3","status":"missing_baseline","rawDelta":null,"tracked":null,"unknown":null}
           ]}]
         }}
        """.utf8)
    }
}
enum MetricsTimeZone: String, CaseIterable, Identifiable {
    case beijing = "Asia/Shanghai", utc = "UTC"
    var id: Self { self }
    var label: String { self == .beijing ? "北京时间" : "UTC" }
    var value: TimeZone { TimeZone(identifier:rawValue)! }
    var day: Date.VerbatimFormatStyle {
        .init(format:"\(year: .defaultDigits)-\(month: .twoDigits)-\(day: .twoDigits)",locale:Locale(identifier:"zh_CN"),timeZone:value,calendar:Calendar(identifier:.gregorian))
    }
    var clock: Date.VerbatimFormatStyle {
        .init(format:"\(hour: .twoDigits(clock:.twentyFourHour,hourCycle:.zeroBased)):\(minute:.twoDigits):\(second:.twoDigits)",locale:Locale(identifier:"zh_CN"),timeZone:value,calendar:Calendar(identifier:.gregorian))
    }
}
private typealias QAState<Value> = SwiftUI.State<Value>
@main struct DownloadSourceTimesDashboardFixture: App {
    @QAState private var zone=MetricsTimeZone.beijing
    var body: some Scene {
        Window("下载请求时间 · 隔离验收", id:"source-times-qa") {
            VStack {
                Text("合成验证样本 · 非真实下载量 · 不读写正式 App").font(.headline).padding(8)
                Picker("查看时区",selection:$zone) {
                    ForEach(MetricsTimeZone.allCases) { Text($0.label).tag($0) }
                }.pickerStyle(.segmented).frame(width:220)
                DownloadSourcesView(refreshID:1,timeZone:zone,catalogOverride:["math-exams/all-math1-questions-20261108.pdf"])
            }.frame(minWidth:900,minHeight:680)
        }.defaultSize(width:1100,height:850)
    }
}
