// Isolated native fixture: no network, credentials, actual archive or UI writes.
import Foundation
import SwiftUI

struct Archive {
    func cachedDownloadSources() async -> Data? { nil }
    func latestDownloadSources() async throws -> (data:Data,cachedFallback:Bool) { fatalError("Unexpected actual archive") }
}
enum MetricsTimeZone {
    case beijing, utc
    var label: String { self == .beijing ? "北京时间" : "UTC" }
    var value: TimeZone { TimeZone(identifier: self == .beijing ? "Asia/Shanghai" : "UTC")! }
    var day: Date.VerbatimFormatStyle {
        .init(format:"\(year: .defaultDigits)-\(month: .twoDigits)-\(day: .twoDigits)", locale: Locale(identifier: "en_US_POSIX"), timeZone:value, calendar: Calendar(identifier:.gregorian))
    }
    var clock: Date.VerbatimFormatStyle {
        .init(format:"\(hour: .twoDigits(clock:.twentyFourHour,hourCycle:.zeroBased)):\(minute:.twoDigits):\(second:.twoDigits)", locale: Locale(identifier:"en_US_POSIX"), timeZone:value,calendar:Calendar(identifier:.gregorian))
    }
}
@main struct Fixture {
    static func main() throws {
        func row(_ day:String, _ file:String = "synthetic.pdf", _ count:Int = 3, _ source:String = "website") -> [String:Any] {
            ["day":day,"source":source,"release":"math-exams","asset":file,"subject":"数学","coverage":"fixture","requests":count]
        }
        func event(_ time:String, _ file:String = "synthetic.pdf", _ count:Int = 1, _ source:String = "website") -> [String:Any] {
            var result=row("unused",file,count,source);result.removeValue(forKey:"day");result["occurredAt"]=time;return result
        }
        func decode(_ rows:[[String:Any]],_ events:[[String:Any]]? = nil,_ truncated:Bool? = nil,
                    reconciliation:[String:Any]? = nil) throws -> DownloadSourceReport {
            var data:[String:Any]=["version":1,"zone":"Asia/Shanghai","start":"2026-12-01","end":"2026-12-26","collectedAt":"2026-12-25T17:02:04.603Z","rows":rows]
            if let events { data["events"]=events };if let truncated { data["eventsTruncated"]=truncated }
            if let reconciliation { data["reconciliation"]=reconciliation }
            return try JSONDecoder().decode(DownloadSourceReport.self,from:JSONSerialization.data(withJSONObject:data))
        }
        let before=row("2026-12-25","legacy.pdf",4,"legacy"),after=row("2026-12-26","synthetic.pdf",3,"website")
        let old=try decode([before,after]);let oldProjection=old.requestDetails()
        precondition(old.events == nil && oldProjection.rows.count==2 && oldProjection.rows.allSatisfy{$0.occurredAt==nil})
        precondition(oldProjection.rows.reduce(0){$0+$1.requests}==7)
        print("PASS old date-only report; no invented timestamp")
        let mixed=try decode([before,after],[event("2026-12-25T16:02:03Z"),event("2026-12-25T16:02:04Z", "synthetic.pdf", 1)],true)
        let m=mixed.requestDetails()
        precondition(mixed.eventsTruncated == true && !m.inconsistent)
        precondition(m.rows.reduce(0){$0+$1.requests}==7 && m.rows.filter{$0.occurredAt != nil}.reduce(0){$0+$1.requests}==2)
        precondition(m.rows.filter{$0.occurredAt == nil}.reduce(0){$0+$1.requests}==5)
        let afterMidnight=m.rows.first!.occurredAt!
        precondition(afterMidnight.formatted(MetricsTimeZone.beijing.day)=="2026-12-26")
        precondition(afterMidnight.formatted(MetricsTimeZone.beijing.clock)=="00:02:04")
        precondition(afterMidnight.formatted(MetricsTimeZone.utc.day)=="2026-12-25")
        precondition(afterMidnight.formatted(MetricsTimeZone.utc.clock)=="16:02:04")
        print("PASS seconds across Beijing midnight, UTC selection, truncated remainder, totals preserved")
        let chosen=mixed.selected(days:1,release:"math-exams",format:"PDF",subject:"数学",coverage:"fixture")
        let keys=Set(chosen.map(DownloadSourceReport.Key.init))
        precondition(chosen.count==1 && m.rows.filter{keys.contains($0.key)}.reduce(0){$0+$1.requests}==3)
        print("PASS filtering and no double counting")
        let inconsistent=try decode([after],[event("2026-12-25T16:02:01Z","synthetic.pdf",2),event("2026-12-25T16:02:02Z","synthetic.pdf",2),event("not-a-time"),event("2026-12-25T16:02:03Z","missing.pdf")])
        let i=inconsistent.requestDetails()
        precondition(i.inconsistent && i.rows.count==1 && i.rows[0].occurredAt==nil && i.rows[0].requests==3)
        print("PASS invalid, unmatched and overcount detail fails closed to authoritative daily aggregate")
        let same=try decode([after],[event("2026-12-25T16:02:03Z"),event("2026-12-25T16:02:03Z")])
        let d=same.requestDetails()
        precondition(d.inconsistent && d.rows.count==1 && d.rows.first?.requests==3 && d.rows.first?.occurredAt == nil)
        print("PASS duplicate parent time fails closed to daily count, never invents a measured timestamp")
        // Realistic sustained 60k second buckets; date boundaries in Beijing
        // are reconciled before any display pagination occurs.
        let fmt=ISO8601DateFormatter();let calendar=Calendar(identifier:.gregorian)
        let base=fmt.date(from:"2026-12-25T16:00:00Z")!
        let many=(0..<60_000).map{event(fmt.string(from:base.addingTimeInterval(Double($0))))}
        let big=try decode([row("2026-12-26","synthetic.pdf",60_000)],many,false)
        let p=big.requestDetails()
        precondition(!p.inconsistent && p.rows.count==60_000 && p.rows.reduce(0){$0+$1.requests}==60_000)
        print("PASS 60k real-shape buckets reconciled, no truncation in reader")
        func asset(_ file:String,_ subject:String="数学")->[String:Any] {
            ["release":"math-exams","asset":file,"subject":subject,"coverage":"fixture"]
        }
        func observation(_ id:String,_ status:String,_ raw:Int?,_ tracked:Int?,_ unknown:Int?)->[String:Any] {
            ["assetId":id,"status":status,"rawDelta":raw as Any? ?? NSNull(),
             "tracked":tracked as Any? ?? NSNull(),"unknown":unknown as Any? ?? NSNull()]
        }
        func interval(_ a:String,_ b:String,_ rows:[[String:Any]])->[String:Any] { ["start":a,"end":b,"rows":rows] }
        let eligible=interval("2026-12-25T16:00:00Z","2026-12-25T17:00:00Z",[
            observation("1","estimated",5,1,4),observation("2","attribution_exceeds_raw",1,2,nil),
            observation("3","estimated",2,2,0),observation("4","estimated",8,3,6)
        ])
        let covering=interval("2026-12-25T15:58:00Z","2026-12-25T16:00:00Z",[observation("1","estimated",6,1,5)])
        var rec:[String:Any]=["version":1,"method":"release_delta_minus_requests",
             "coverageSince":"2026-12-25T15:55:00Z","asOf":"2026-12-25T17:30:00Z",
             "assets":["1":asset("synthetic.pdf"),"2":asset("second.pdf"),"3":asset("zero.apkg"),"4":asset("inconsistent.pdf")],
             "intervals":[covering,eligible]]
        let r=try decode([before,after],reconciliation:rec)
        let unknown=r.unknownSummary(days:1,release:"",format:"")
        precondition(unknown.unknown==4 && unknown.raw==7 && unknown.tracked==3)
        precondition(unknown.estimatedPairs==2 && unknown.unavailablePairs==2 && unknown.skippedBoundaryWindows==1)
        precondition(r.rows.reduce(0){$0+$1.requests}==7)
        print("PASS Unknown whole aligned interval estimate, invalid and mismatch excluded, boundary skipped, three totals unchanged")
        let zero=r.unknownSummary(days:1,release:"math-exams",format:"APKG")
        precondition(zero.unknown==0 && zero.estimatedPairs==1)
        let absent=r.unknownSummary(days:1,release:"not-known",format:"")
        precondition(absent.unknown==nil)
        precondition(old.unknownSummary(days:1,release:"",format:"").unknown==nil)
        print("PASS zero is distinct from unavailable, old reports cannot fabricate Unknown")
        rec["coverageSince"]=NSNull()
        let noCoverage=try decode([after],reconciliation:rec)
        precondition(noCoverage.unknownSummary(days:1,release:"",format:"").unknown==nil)
        rec["coverageSince"]="2026-12-25T15:55:00Z"
        rec["intervals"]=[eligible,eligible]
        let overlapping=try decode([after],reconciliation:rec)
        precondition(overlapping.unknownSummary(days:1,release:"",format:"").unknown==nil)
        print("PASS missing coverage and overlapping interval fail closed")

        rec["intervals"]=[eligible]
        var compact=eligible
        let allRows=eligible["rows"] as! [[String:Any]]
        compact["rows"]=allRows.filter { $0["assetId"] as? String != "3" }
        compact["zeroAssetIds"]=["3"]
        // Compact zero must represent a truly zero raw/recorded/unknown row,
        // not a positive-raw zero-residual item.
        var denseZero=eligible
        denseZero["rows"]=allRows.map { ($0["assetId"] as? String == "3") ? observation("3","estimated",0,0,0) : $0 }
        rec["intervals"]=[denseZero]
        let dense=try decode([after],reconciliation:rec).unknownSummary(days:1,release:"",format:"")
        rec["intervals"]=[compact]
        let packed=try decode([after],reconciliation:rec).unknownSummary(days:1,release:"",format:"")
        precondition(packed.raw==dense.raw && packed.tracked==dense.tracked && packed.unknown==dense.unknown)
        precondition(packed.estimatedPairs==dense.estimatedPairs && packed.unavailablePairs==dense.unavailablePairs)
        let onlyZero=try decode([after],reconciliation:rec).unknownSummary(days:1,release:"",format:"APKG")
        precondition(onlyZero.unknown==0 && onlyZero.estimatedPairs==1)
        compact["zeroAssetIds"]=["3","3","1"]
        rec["intervals"]=[compact]
        let invalid=try decode([after],reconciliation:rec).unknownSummary(days:1,release:"",format:"")
        precondition(invalid.unknown==nil && invalid.unavailablePairs==4)
        print("PASS compact zero IDs equal dense zero observations; filtered zeros count, duplicates/row overlaps fail closed")
        precondition(DownloadSourceReport.entryURL("website")?.absoluteString=="https://kaoyan.dad.ac.cn/")
        precondition(DownloadSourceReport.entryURL("legacy")?.absoluteString=="https://chnragdoll.github.io/anki-pipeline/")
        precondition(DownloadSourceReport.entryURL("readme")?.absoluteString=="https://github.com/CHNragdoll/anki-pipeline#readme")
        precondition(DownloadSourceReport.entryURL("Unknown")==nil)
        let example=old.rows[1]
        precondition(DownloadSourceReport.directAssetURL(example,catalog:["math-exams/synthetic.pdf"])?.absoluteString ==
                       "https://github.com/CHNragdoll/anki-pipeline/releases/download/math-exams/synthetic.pdf")
        precondition(DownloadSourceReport.directAssetURL(example,catalog:[])==nil)
        precondition(DownloadSourceReport.directAssetURL(example,catalog:nil)==nil)
        for invalidKey in ["../file.pdf","math-exams/../file.pdf","math-exams/file.pdf?x=1","math-exams/file#fake.pdf","https://example.test/foo.pdf","math-exams/unsafe%2f.pdf"] {
            precondition(!DownloadSourceReport.DirectCatalog.safeAssetKey(invalidKey))
        }
        print("PASS actual entry roots, canonical direct file only when allowlisted, no unknown/fabricated historical links")

        let combined=DownloadSourceReport.channelCounts([
            try decode([row("2026-12-26","new.pdf",3,"website")]).rows[0],
            try decode([row("2026-12-26","old.pdf",1,"legacy")]).rows[0],
            try decode([row("2026-12-26","readme.pdf",2,"readme")]).rows[0]
        ])
        precondition(combined.official==4 && combined.website==3 && combined.legacy==1 &&
                     combined.readme==2 && combined.measured==6)
        precondition(combined.withinOfficial(combined.website)==0.75 &&
                     combined.withinOfficial(combined.legacy)==0.25)
        precondition(DownloadSourceReport.channelCounts([]).withinOfficial(0)==nil)
        print("PASS official parent equals new+legacy; child percentages within website, no duplicate measured totals")
        func page(_ url:String,_ evidence:String,_ requests:Int)->[String:Any] {
            ["url":url,"evidence":evidence,"requests":requests]
        }
        func withPages(_ e:[String:Any],_ pages:Any)->[String:Any] {
            var e=e;e["pages"]=pages;return e
        }
        let exact = "https://kaoyan.dad.ac.cn/math/"
        let tagged = "https://kaoyan.dad.ac.cn/catalog/math-one/"
        let pageEvent = withPages(event("2026-12-25T16:02:03Z","synthetic.pdf",5),
            [page(exact,"matching-referrer",2),page(tagged,"tagged",1)])
        let pageReport = try decode([row("2026-12-26","synthetic.pdf",6)],[pageEvent])
        let detailed = pageReport.requestDetails()
        precondition(!detailed.inconsistent && !detailed.pagesInconsistent && detailed.rows.count==4)
        precondition(detailed.rows.reduce(0){$0+$1.requests}==6)
        precondition(detailed.rows.filter{$0.occurredAt != nil}.reduce(0){$0+$1.requests}==5)
        precondition(detailed.rows.filter{$0.page != nil}.reduce(0){$0+$1.requests}==3)
        precondition(detailed.rows.first{$0.page?.url==exact}?.requests==2)
        precondition(detailed.rows.first{$0.page?.url==tagged}?.page?.evidence=="tagged")
        precondition(detailed.rows.first{$0.occurredAt != nil && $0.page==nil}?.requests==2)
        precondition(detailed.rows.first{$0.occurredAt == nil && $0.page==nil}?.requests==1)
        print("PASS same-second actual page evidence, unknown-page remainder and date-only remainder without double counting")

        let rejoined = try decode([row("2026-12-26","synthetic.pdf",4)],[
            withPages(event("2026-12-25T16:02:03Z","synthetic.pdf",4),[page(exact,"matching-referrer",2),page(exact,"tagged",1)])
        ]).requestDetails()
        precondition(!rejoined.pagesInconsistent && rejoined.rows.count==3)
        precondition(rejoined.rows.first{$0.page?.evidence=="matching-referrer"}?.requests==2)
        precondition(rejoined.rows.first{$0.page?.evidence=="tagged"}?.requests==1)
        precondition(rejoined.rows.first{$0.page==nil}?.requests==1)
        let corrupt = try decode([row("2026-12-26","synthetic.pdf",5)],[
            withPages(event("2026-12-25T16:02:03Z","synthetic.pdf",2),[page(exact,"matching-referrer",2)]),
            withPages(event("2026-12-25T16:02:03Z","synthetic.pdf",2),[page(exact,"tagged",2)]),
            withPages(event("2026-12-25T16:02:04Z","synthetic.pdf",1),[page(tagged,"tagged",1)])
        ]).requestDetails()
        precondition(corrupt.inconsistent && corrupt.rows.count==2 &&
            corrupt.rows.first?.page?.url==tagged && corrupt.rows.first?.requests==1 &&
            corrupt.rows.last?.page==nil && corrupt.rows.last?.occurredAt==nil &&
            corrupt.rows.last?.requests==4)
        print("PASS same URL with different child evidence separated; duplicate parent cannot allocate false seconds or pages")

        for invalid in [
            withPages(event("2026-12-25T16:02:03Z","synthetic.pdf",3),[page(exact,"matching-referrer",4)]),
            withPages(event("2026-12-25T16:02:03Z","synthetic.pdf",3),[page(exact,"matching-referrer",1),page(exact,"matching-referrer",1)]),
            withPages(event("2026-12-25T16:02:03Z","synthetic.pdf",3),[page("https://evil.example/math/","tagged",1)]),
            withPages(event("2026-12-25T16:02:03Z","synthetic.pdf",3),[page(exact+"?utm_secret=x","tagged",1)]),
            withPages(event("2026-12-25T16:02:03Z","synthetic.pdf",3),[["url":exact,"evidence":"tagged","requests":"bad"]]),
            withPages(event("2026-12-25T16:02:03Z","synthetic.pdf",3),Array(repeating:page(exact,"tagged",1),count:2001)),
        ] {
            let projection=try decode([after],[invalid]).requestDetails()
            precondition(!projection.inconsistent && projection.pagesInconsistent)
            precondition(projection.rows.count==1 && projection.rows[0].occurredAt != nil &&
                         projection.rows[0].page==nil && projection.rows[0].requests==3)
        }
        print("PASS malformed page metadata degrades only to unknown page, keeping measured time and totals")

        for url in ["https://kaoyan.dad.ac.cn/math/","https://kaoyan.dad.ac.cn/","https://kaoyan.dad.ac.cn/resources/CS_408-v2.0/"] {
            precondition(DownloadSourceReport.validatedPageURL(url,source:"website",evidence:"tagged")?.absoluteString==url)
        }
        let legacyPage = "https://chnragdoll.github.io/anki-pipeline/politics/"
        precondition(DownloadSourceReport.validatedPageURL(legacyPage,source:"legacy",evidence:"matching-referrer")?.absoluteString==legacyPage)
        let readmePage="https://github.com/CHNragdoll/anki-pipeline"
        precondition(DownloadSourceReport.validatedPageURL(readmePage,source:"readme",evidence:"readme-entry")?.absoluteString==readmePage)
        for url in [
            "https://kaoyan.dad.ac.cn:443/math/","https://user@kaoyan.dad.ac.cn/math/","https://kaoyan.dad.ac.cn/math/#anchor",
            "https://kaoyan.dad.ac.cn/math/?a=b","https://kaoyan.dad.ac.cn/%6dath/","https://kaoyan.dad.ac.cn/../math/",
            "https://kaoyan.dad.ac.cn/math/index.html","https://kaoyan.dad.ac.cn/unknown/","https://kaoyan.dad.ac.cn/catalog/../",
            "https://kaoyan.dad.ac.cn.evil.test/math/","https://chnragdoll.github.io/anki-pipeline/math/"
        ] { precondition(DownloadSourceReport.validatedPageURL(url,source:"website",evidence:"tagged")==nil) }
        for url in ["https://chnragdoll.github.io/math/","https://chnragdoll.github.io/anki-pipeline-x/math/"] {
            precondition(DownloadSourceReport.validatedPageURL(url,source:"legacy",evidence:"matching-referrer")==nil)
        }
        precondition(DownloadSourceReport.validatedPageURL(readmePage+"#readme",source:"readme",evidence:"readme-entry")==nil)
        precondition(DownloadSourceReport.validatedPageURL(readmePage,source:"readme",evidence:"tagged")==nil)
        precondition(DownloadSourceReport.validatedPageURL(exact,source:"website",evidence:"readme-entry")==nil)
        print("PASS only canonical owned source path or fixed README marker is clickable; no private URL components")
        var withPreCoverage=rec
        withPreCoverage["coverageSince"]="2026-12-25T16:00:00Z"
        withPreCoverage["asOf"]="2026-12-25T18:00:00Z"
        let beforeSince=interval("2026-12-25T15:55:00Z","2026-12-25T16:02:00Z",[
            observation("1","coverage_unknown",nil,nil,nil),observation("2","coverage_unknown",nil,nil,nil)])
        let safeLater=interval("2026-12-25T16:02:00Z","2026-12-25T17:00:00Z",[
            observation("1","estimated",10,1,9),observation("2","estimated",3,1,2)])
        withPreCoverage["intervals"]=[beforeSince,safeLater]
        let actualShape=try decode([after],reconciliation:withPreCoverage).unknownSummary(days:7,release:"",format:"")
        precondition(actualShape.unknown==11 && actualShape.raw==13 && actualShape.tracked==2 &&
                     actualShape.unavailablePairs==2 && actualShape.estimatedPairs==2 &&
                     actualShape.windows[0].failures["coverage_unknown"]==2)
        var malicious=beforeSince
        malicious["rows"]=[observation("1","estimated",999,0,999)]
        malicious["zeroAssetIds"]=["2"]
        withPreCoverage["intervals"]=[malicious,safeLater]
        let protected=try decode([after],reconciliation:withPreCoverage).unknownSummary(days:7,release:"",format:"")
        precondition(protected.unknown==11 && protected.unavailablePairs==2)
        print("PASS pre-watermark coverage_unknown windows contribute no estimate while valid later windows remain visible")
        let bytes=Data("hello".utf8)
        let box=DownloadSourceBox(blobSHA:"b6fc4c620b67d95f953a5c1c1230aaab5db5a1b0", encrypted:bytes)
        precondition(box.valid)
        precondition(!DownloadSourceBox(blobSHA:"0000000000000000000000000000000000000000",encrypted:bytes).valid)
        precondition(!DownloadSourceBox(blobSHA:box.blobSHA,encrypted:Data("wrong".utf8)).valid)
        let validData=try JSONSerialization.data(withJSONObject:["version":1,"zone":"Asia/Shanghai","start":"2026-12-01","end":"2026-12-26","collectedAt":"2026-12-25T17:02:04Z","rows":[after]])
        let validated=try DownloadSourceReport.verified(validData)
        precondition(validated.rows.count==1)
        let corruptData=try JSONSerialization.data(withJSONObject:["version":1,"zone":"Asia/Shanghai","start":"bad","end":"2026-12-26","collectedAt":"bad","rows":[after]])
        precondition((try? DownloadSourceReport.verified(corruptData))==nil)
        print("PASS Git immutable ciphertext hash and verified report schema/date gate")
        let folder=FileManager.default.temporaryDirectory.resolvingSymlinksInPath().appendingPathComponent("source-cache-fixture-"+UUID().uuidString)
        try FileManager.default.createDirectory(at:folder,withIntermediateDirectories:false,attributes:[.posixPermissions:0o700])
        defer{try? FileManager.default.removeItem(at:folder)}
        let cache=PrivateMetricCiphertextCache(location:folder.appendingPathComponent("cache.json"))
        try cache.store(box)
        let stored=try cache.read()
        precondition(stored?.blobSHA==box.blobSHA)
        try FileManager.default.setAttributes([.posixPermissions:0o644],ofItemAtPath:cache.location.path)
        precondition((try? cache.read())==nil)
        var accepted=true
        do { try cache.store(box) } catch { accepted=false }
        precondition(!accepted)
        try FileManager.default.setAttributes([.posixPermissions:0o600],ofItemAtPath:cache.location.path)
        let existing=folder.appendingPathComponent("original.json")
        try FileManager.default.moveItem(at:cache.location,to:existing)
        try FileManager.default.createSymbolicLink(at:cache.location,withDestinationURL:existing)
        precondition((try? cache.read())==nil)
        accepted=true;do{try cache.store(box)}catch{accepted=false};precondition(!accepted)
        let linkTarget=try FileManager.default.destinationOfSymbolicLink(atPath:cache.location.path)
        precondition(linkTarget==existing.path)
        try FileManager.default.removeItem(at:cache.location)
        try cache.store(box)
        try FileManager.default.setAttributes([.posixPermissions:0o755],ofItemAtPath:folder.path)
        precondition((try? cache.read())==nil)
        try FileManager.default.setAttributes([.posixPermissions:0o700],ofItemAtPath:folder.path)
        let alias=folder.appendingPathComponent("alias")
        try FileManager.default.createSymbolicLink(at:alias,withDestinationURL:folder)
        let linked=PrivateMetricCiphertextCache(location:alias.appendingPathComponent("cache.json"))
        precondition((try? linked.read())==nil)
        print("PASS encrypted cache regular owner-only file and directory; reject symlink or insecure modes and preserve prior record")



    }
}
