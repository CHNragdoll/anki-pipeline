import CryptoKit
import Darwin
import Foundation
import SwiftUI

private typealias SourceViewState<Value> = SwiftUI.State<Value>

// GitHub immutable Git blob integrity for the mutable latest source pointer.
struct DownloadSourceBox: Codable {
    let blobSHA: String
    let encrypted: Data
    static let limit = 32 * 1024 * 1024
    var valid: Bool {
        guard !encrypted.isEmpty, encrypted.count <= Self.limit,
              blobSHA.range(of: #"^[0-9a-f]{40}$"#,options:.regularExpression) != nil
        else { return false }
        var hasher=Insecure.SHA1()
        hasher.update(data:Data(("blob "+String(encrypted.count)+String(UnicodeScalar(0))).utf8))
        hasher.update(data:encrypted)
        return hasher.finalize().map{String(format:"%02x",$0)}.joined()==blobSHA
    }
}

/// Last-known-good GPG ciphertext only, stored in the owner's private directory.
struct PrivateMetricCiphertextCache {
    let location:URL
    private var directory:URL { location.deletingLastPathComponent() }
    private func check(_ url:URL,type:mode_t,permissions:mode_t) throws -> stat? {
        var info=stat()
        if lstat(url.path,&info) != 0 {
            if errno==ENOENT { return nil }
            throw CocoaError(.fileReadNoPermission)
        }
        guard info.st_uid==getuid(),(info.st_mode & mode_t(S_IFMT))==type,
              (info.st_mode & 0o7777)==permissions else { throw CocoaError(.fileReadNoPermission) }
        return info
    }
    private func safeDirectory(create:Bool) throws -> Bool {
        guard directory.standardizedFileURL.path==directory.standardizedFileURL.resolvingSymlinksInPath().path else {
            throw CocoaError(.fileReadNoPermission)
        }
        if try check(directory,type:mode_t(S_IFDIR),permissions:0o700) != nil { return true }
        guard create else { return false }
        try FileManager.default.createDirectory(at:directory,withIntermediateDirectories:true,attributes:[.posixPermissions:0o700])
        guard try check(directory,type:mode_t(S_IFDIR),permissions:0o700) != nil else { throw CocoaError(.fileWriteNoPermission) }
        return true
    }
    func read() throws -> DownloadSourceBox? {
        guard try safeDirectory(create:false),
              let info=try check(location,type:mode_t(S_IFREG),permissions:0o600),
              info.st_size>0,info.st_size<=off_t(2*DownloadSourceBox.limit) else { return nil }
        let fd=open(location.path,O_RDONLY|O_NOFOLLOW|O_CLOEXEC)
        guard fd>=0 else { throw CocoaError(.fileReadNoPermission) }
        let file=FileHandle(fileDescriptor:fd,closeOnDealloc:true)
        defer { try? file.close() }
        var actual=stat()
        guard fstat(fd,&actual)==0,actual.st_uid==getuid(),
              (actual.st_mode & mode_t(S_IFMT))==mode_t(S_IFREG),(actual.st_mode & 0o7777)==0o600,
              actual.st_dev==info.st_dev,actual.st_ino==info.st_ino,
              actual.st_size>0,actual.st_size<=off_t(2*DownloadSourceBox.limit) else { throw CocoaError(.fileReadNoPermission) }
        var data=Data()
        while let block=try file.read(upToCount:128*1024),!block.isEmpty {
            guard data.count+block.count<=2*DownloadSourceBox.limit else { throw CocoaError(.fileReadUnknown) }
            data.append(block)
        }
        guard data.count==Int(actual.st_size) else { throw CocoaError(.fileReadUnknown) }
        let box=try JSONDecoder().decode(DownloadSourceBox.self,from:data)
        guard box.valid else { throw CocoaError(.coderInvalidValue) }
        return box
    }
    func store(_ box:DownloadSourceBox) throws {
        guard box.valid,try safeDirectory(create:true) else { throw CocoaError(.fileWriteNoPermission) }
        _ = try check(location,type:mode_t(S_IFREG),permissions:0o600)
        let data=try JSONEncoder().encode(box)
        let tmp=directory.appendingPathComponent(".private-metric-"+UUID().uuidString)
        let fd=open(tmp.path,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,mode_t(0o600))
        guard fd>=0 else { throw CocoaError(.fileWriteNoPermission) }
        let file=FileHandle(fileDescriptor:fd,closeOnDealloc:true)
        defer { try? file.close();_ = unlink(tmp.path) }
        var actual=stat()
        guard fstat(fd,&actual)==0,actual.st_uid==getuid(),
              (actual.st_mode & mode_t(S_IFMT))==mode_t(S_IFREG),(actual.st_mode & 0o7777)==0o600 else {
            throw CocoaError(.fileWriteNoPermission)
        }
        try file.write(contentsOf:data);try file.synchronize();try file.close()
        guard try safeDirectory(create:false) else { throw CocoaError(.fileWriteNoPermission) }
        _ = try check(location,type:mode_t(S_IFREG),permissions:0o600)
        guard rename(tmp.path,location.path)==0 else { throw CocoaError(.fileWriteNoPermission) }
    }
}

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
    struct PageIdentity: Hashable {
        let url, evidence: String
    }
    struct Page: Decodable {
        let url, evidence: String
        let requests: Int
        var identity: PageIdentity { .init(url:url,evidence:evidence) }
    }
    struct Event: Decodable {
        let occurredAt, source, release, asset: String
        let subject, coverage: String
        let requests: Int
        // Optional child dimension. Parent request counts remain authoritative.
        let pages: [Page]?
        let malformedPages: Bool
        private enum CodingKeys: String,CodingKey {
            case occurredAt, source, release, asset, subject, coverage, requests, pages
        }
        init(from decoder: Decoder) throws {
            let c = try decoder.container(keyedBy:CodingKeys.self)
            occurredAt = try c.decode(String.self,forKey:.occurredAt)
            source = try c.decode(String.self,forKey:.source)
            release = try c.decode(String.self,forKey:.release)
            asset = try c.decode(String.self,forKey:.asset)
            subject = try c.decode(String.self,forKey:.subject)
            coverage = try c.decode(String.self,forKey:.coverage)
            requests = try c.decode(Int.self,forKey:.requests)
            if try !c.contains(.pages) || c.decodeNil(forKey:.pages) {
                pages = nil; malformedPages = false
            } else {
                pages = try? c.decode([Page].self,forKey:.pages)
                malformedPages = pages == nil
            }
        }
        func validPages() -> [PageIdentity:Int]? {
            guard !malformedPages, (pages?.count ?? 0) <= 2000 else { return nil }
            var result: [PageIdentity:Int] = [:]
            var total = 0
            for child in pages ?? [] {
                guard child.requests > 0, result[child.identity] == nil,
                      DownloadSourceReport.validatedPageURL(child.url,source:source,evidence:child.evidence) != nil
                else { return nil }
                let (sum,overflow) = total.addingReportingOverflow(child.requests)
                guard !overflow, sum <= requests else { return nil }
                total = sum
                result[child.identity] = child.requests
            }
            return result
        }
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
        let page: PageIdentity?
        init(row:Row,occurredAt:Date?,requests:Int,page:PageIdentity? = nil) {
            self.row=row; self.occurredAt=occurredAt; self.requests=requests; self.page=page
        }
        var key: Key { Key(row) }
    }
    struct Projection {
        let rows: [Detail]
        let inconsistent: Bool
        let pagesInconsistent: Bool
    }
    private struct TimedBucket {
        var requests = 0
        var pages: [PageIdentity:Int] = [:]
    }
    let version: Int
    let zone, start, end, collectedAt: String
    let rows: [Row]
    let events: [Event]?
    let eventsTruncated: Bool?
    // Optional shared producer projection. Unknown is never a fourth recorded
    // source or an event: only a conservative stable-asset residual.
    struct Reconciliation: Decodable {
        struct Asset: Decodable {
            let release, asset, subject, coverage: String
            var format: String { (asset as NSString).pathExtension.uppercased() }
        }
        struct Observation: Decodable {
            let assetId, status: String
            let rawDelta, tracked, unknown: Int?
        }
        struct Interval: Decodable {
            let start, end: String
            let rows: [Observation]
            // Compact producer v1: these are exact comparable zero-only
            // observations, not missing rows or guessed values.
            let zeroAssetIds: [String]?
        }
        let version: Int
        let method: String
        let coverageSince: String?
        let asOf: String
        let assets: [String: Asset]
        let intervals: [Interval]
    }
    struct UnknownWindow {
        let start, end: Date
        var raw = 0, tracked = 0, unknown = 0
        var estimated = 0
        var failures: [String: Int] = [:]
        var unavailable: Int { failures.values.reduce(0, +) }
    }
    struct UnknownSummary {
        let coverage: Date?
        var windows: [UnknownWindow] = []
        var skippedBoundaryWindows = 0
        var unavailableReason: String?
        var estimatedPairs: Int { windows.reduce(0) { $0 + $1.estimated } }
        var unavailablePairs: Int { windows.reduce(0) { $0 + $1.unavailable } }
        var raw: Int { windows.reduce(0) { $0 + $1.raw } }
        var tracked: Int { windows.reduce(0) { $0 + $1.tracked } }
        var unknown: Int? {
            guard estimatedPairs > 0, unavailableReason == nil else { return nil }
            return windows.reduce(0) { $0 + $1.unknown }
        }
    }
    let reconciliation: Reconciliation?

    enum CodingKeys: String, CodingKey {
        case version, zone, start, end, collectedAt, rows, events, eventsTruncated, reconciliation
    }
    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        version = try c.decode(Int.self, forKey: .version)
        zone = try c.decode(String.self, forKey: .zone)
        start = try c.decode(String.self, forKey: .start)
        end = try c.decode(String.self, forKey: .end)
        collectedAt = try c.decode(String.self, forKey: .collectedAt)
        rows = try c.decode([Row].self, forKey: .rows)
        // An unavailable optional extension must not hide the real measured
        // daily counts or replace them with a guessed number.
        events = try? c.decode([Event].self, forKey: .events)
        eventsTruncated = try? c.decode(Bool.self, forKey: .eventsTruncated)
        reconciliation = try? c.decode(Reconciliation.self, forKey: .reconciliation)
    }

    static func verified(_ data:Data) throws -> Self {
        guard !data.isEmpty,data.count <= 64*1024*1024 else { throw CocoaError(.coderInvalidValue) }
        let decoded=try JSONDecoder().decode(Self.self,from:data)
        let f=DateFormatter(); f.locale=Locale(identifier:"en_US_POSIX")
        f.calendar=Calendar(identifier:.gregorian); f.timeZone=TimeZone(identifier:"Asia/Shanghai")
        f.dateFormat="yyyy-MM-dd"; f.isLenient=false
        func day(_ value:String)->Bool {
            guard let d=f.date(from:value) else{return false}
            return f.string(from:d)==value
        }
        guard decoded.version==1,decoded.zone=="Asia/Shanghai",day(decoded.start),day(decoded.end),
              decoded.start <= decoded.end, Self.date(decoded.collectedAt) != nil else {
            throw CocoaError(.coderInvalidValue)
        }
        var total=0
        var keys=Set<Key>()
        for row in decoded.rows {
            guard row.requests >= 0, Self.sources.contains(where:{$0.0==row.source}),
                  day(row.day),row.day >= decoded.start,row.day <= decoded.end,
                  keys.insert(Key(row)).inserted else {
                throw CocoaError(.coderInvalidValue)
            }
            let (new,overflow)=total.addingReportingOverflow(row.requests)
            guard !overflow else { throw CocoaError(.coderInvalidValue) }; total=new
        }
        return decoded
    }

    // Both actual website hosts are one owner-facing official-website
    // channel; their original recorded source keys always remain separate.
    static let sources = [("website", "官网"), ("legacy", "旧 .github.io"), ("readme", "主 README")]
    struct ChannelCounts {
        let website, legacy, readme: Int
        var official: Int { website + legacy }
        var measured: Int { official + readme }
        func withinOfficial(_ channel: Int) -> Double? {
            official > 0 ? Double(channel) / Double(official) : nil
        }
    }
    static func channelCounts(_ rows: [Row]) -> ChannelCounts {
        let website = rows.filter { $0.source == "website" }.reduce(0) { $0 + $1.requests }
        let legacy = rows.filter { $0.source == "legacy" }.reduce(0) { $0 + $1.requests }
        let readme = rows.filter { $0.source == "readme" }.reduce(0) { $0 + $1.requests }
        return .init(website:website,legacy:legacy,readme:readme)
    }
    /// These are entry-point roots for parent channel totals and old detail
    /// without a recorded page. They never imply a specific historical page.
    static func entryURL(_ source: String) -> URL? {
        let roots = ["website":"https://kaoyan.dad.ac.cn/",
                     "legacy":"https://chnragdoll.github.io/anki-pipeline/",
                     "readme":"https://github.com/CHNragdoll/anki-pipeline#readme"]
        return roots[source].flatMap(URL.init(string:))
    }

    /// Strict structural validation of the producer's canonical owned-page
    /// contract (archive history may include an old now-retired page).
    /// The page dimension cannot carry query/fragment, user info, arbitrary
    /// routes, external origins or personal identifiers.
    static func validatedPageURL(_ raw:String,source:String,evidence:String) -> URL? {
        if source == "readme" {
            guard evidence == "readme-entry", raw == "https://github.com/CHNragdoll/anki-pipeline"
            else { return nil }
            return URL(string:raw)
        }
        guard evidence == "tagged" || evidence == "matching-referrer" else { return nil }
        let origin: String
        let prefix: String
        if source == "website" { origin="https://kaoyan.dad.ac.cn"; prefix="" }
        else if source == "legacy" { origin="https://chnragdoll.github.io"; prefix="/anki-pipeline" }
        else { return nil }
        let root = origin + prefix
        guard raw.hasPrefix(root+"/"), !raw.contains("%"), !raw.contains("?"), !raw.contains("#")
        else { return nil }
        let path = String(raw.dropFirst(root.count))
        let route = #"^/(?:$|(?:math|politics|english|cs408|management199|economics396|answer-sheets|workbooks)/$|(?:catalog|resources)/[A-Za-z0-9][A-Za-z0-9._-]{0,120}/$)"#
        guard let match=path.range(of:route,options:.regularExpression),match==path.startIndex..<path.endIndex,
              let components=URLComponents(string:raw),components.scheme=="https",
              components.host==URL(string:origin)?.host,components.port==nil,components.user==nil,
              components.password==nil,components.query==nil,components.fragment==nil,
              components.percentEncodedPath==prefix+path,components.url?.absoluteString==raw
        else { return nil }
        return components.url
    }

    static func evidenceLabel(_ evidence:String) -> String {
        switch evidence {
        case "matching-referrer": "匹配来源页 · 浏览器路径核对"
        case "tagged": "链接标记页 · 可能被复制／转发"
        case "readme-entry": "README 标记入口 · 可能被复制／转发"
        default: "具体页面未记录"
        }
    }

    struct DirectCatalog: Decodable {
        let version: Int
        let assets: [String]

        static func safeAssetKey(_ key: String) -> Bool {
            key.range(of: #"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}/[A-Za-z0-9][A-Za-z0-9._+\-]{0,200}\.(?:apkg|pdf|zip|txt)$"#,
                      options: [.regularExpression,.caseInsensitive]) != nil
        }

        static func load() async -> Set<String>? {
            let urls = ["https://chnragdoll.github.io/anki-pipeline/download-source-catalog.json",
                        "https://kaoyan.dad.ac.cn/download-source-catalog.json"]
            let config = URLSessionConfiguration.ephemeral
            config.timeoutIntervalForRequest = 12
            config.timeoutIntervalForResource = 18
            let session = URLSession(configuration: config)
            defer { session.finishTasksAndInvalidate() }
            for url in urls.compactMap(URL.init(string:)) {
                guard let (data,response) = try? await session.data(for: URLRequest(url:url,cachePolicy:.reloadIgnoringLocalCacheData)),
                      (response as? HTTPURLResponse)?.statusCode == 200, response.url == url,
                      data.count <= 1024*1024, let catalog = try? JSONDecoder().decode(Self.self,from:data),
                      catalog.version == 1, !catalog.assets.isEmpty, catalog.assets.count <= 5000,
                      catalog.assets.allSatisfy(safeAssetKey) else { continue }
                return Set(catalog.assets)
            }
            return nil
        }
    }

    /// Direct original GitHub release link only if the current public allowlist
    /// explicitly contains it. Unknown or historical absent assets stay text.
    static func directAssetURL(_ row: Row, catalog: Set<String>?) -> URL? {
        let key = row.release + "/" + row.asset
        guard DirectCatalog.safeAssetKey(key), catalog?.contains(key) == true else { return nil }
        let path = "/CHNragdoll/anki-pipeline/releases/download/" + key
        guard let url = URL(string:"https://github.com"+path), url.scheme == "https", url.host == "github.com",
              url.path == path, url.query == nil, url.fragment == nil else { return nil }
        return url
    }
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
        var buckets: [Key: [Date: TimedBucket]] = [:]
        var rejected = Set<Key>()
        var duplicateSeconds: [Key:Set<Date>] = [:]
        var inconsistent = false
        var pagesInconsistent = false
        for event in events ?? [] {
            guard event.requests > 0,
                  let time = plain.date(from: event.occurredAt) ?? fractional.date(from: event.occurredAt) else {
                inconsistent = true; continue
            }
            let key = Key(day: beijing.string(from: time), event: event)
            guard let daily = grouped[key], daily.count == 1, !rejected.contains(key),
                  daily[0].requests > 0 else { inconsistent = true; continue }
            // Producer contract has one parent per timestamp/file/source.
            // A repeated parent could be pagination corruption; never turn it
            // into fabricated measured seconds or page counts. Other valid
            // parent times for this daily row can remain, with a date residual.
            if duplicateSeconds[key]?.contains(time) == true || buckets[key]?[time] != nil {
                duplicateSeconds[key,default:[]].insert(time)
                buckets[key]?.removeValue(forKey:time)
                inconsistent = true
                continue
            }
            guard event.requests <= daily[0].requests else {
                rejected.insert(key); buckets.removeValue(forKey: key); inconsistent = true
                continue
            }
            var bucket = TimedBucket(requests:event.requests)
            if let pages = event.validPages() {
                bucket.pages = pages
            } else { pagesInconsistent = true }
            buckets[key, default: [:]][time] = bucket
        }
        var result: [Detail] = []
        for row in rows where row.requests > 0 {
            let key = Key(row)
            var count = 0
            let entries = rejected.contains(key) ? [:] : buckets[key] ?? [:]
            var overflow = false
            for bucket in entries.values {
                let (sum, over) = count.addingReportingOverflow(bucket.requests)
                if over || sum > row.requests { overflow = true; break }
                count = sum
            }
            if overflow {
                inconsistent = true
                result.append(.init(row: row, occurredAt: nil, requests: row.requests))
                continue
            }
            for (time, bucket) in entries {
                var accounted = 0
                for (page,amount) in bucket.pages {
                    result.append(.init(row:row,occurredAt:time,requests:amount,page:page))
                    accounted += amount
                }
                if bucket.requests > accounted {
                    result.append(.init(row:row,occurredAt:time,requests:bucket.requests-accounted))
                }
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
            let a = ($0.row.source, $0.row.release, $0.row.asset)
            let b = ($1.row.source, $1.row.release, $1.row.asset)
            if a != b { return a < b }
            if let left=$0.page,let right=$1.page {
                return (left.url,left.evidence) < (right.url,right.evidence)
            }
            return $0.page != nil && $1.page == nil
        }
        return Projection(rows: result, inconsistent: inconsistent,pagesInconsistent: pagesInconsistent)
    }

    func unknownSummary(days: Int, release: String, format: String,
                        subject: String = "", coverage: String = "") -> UnknownSummary {
        guard let rec = reconciliation, rec.version == 1,
              rec.method == "release_delta_minus_requests",
              let since = rec.coverageSince.flatMap(Self.date), let asOf = Self.date(rec.asOf),
              since <= asOf else {
            return UnknownSummary(coverage: nil, unavailableReason: "尚无已验证的完整对账起点或采样窗口。")
        }
        var summary = UnknownSummary(coverage: since)
        var cal = Calendar(identifier: .gregorian)
        cal.timeZone = TimeZone(identifier: "Asia/Shanghai")!
        let fmt = DateFormatter()
        fmt.locale = Locale(identifier: "en_US_POSIX"); fmt.calendar = cal; fmt.timeZone = cal.timeZone
        fmt.dateFormat = "yyyy-MM-dd"
        guard let last = fmt.date(from: end), let reportStart = fmt.date(from: start),
              let first = cal.date(byAdding: .day, value: 1-days, to: last),
              let upper = cal.date(byAdding: .day, value: 1, to: last) else {
            summary.unavailableReason = "统计日范围无效。"; return summary
        }
        let lower = max(reportStart, first)
        var intervals: [(Date, Date, Reconciliation.Interval)] = []
        for interval in rec.intervals {
            guard let a = Self.date(interval.start), let b = Self.date(interval.end),
                  a < b, b <= asOf else {
                summary.unavailableReason = "验证对账窗口失败，保留三入口实测统计。"; return summary
            }
            intervals.append((a, b, interval))
        }
        intervals.sort { $0.0 < $1.0 }
        for (before, after) in zip(intervals, intervals.dropFirst()) where before.1 > after.0 {
            summary.unavailableReason = "对账窗口重叠；无法安全去重。"; return summary
        }
        let unfiltered = release.isEmpty && format.isEmpty && subject.isEmpty && coverage.isEmpty
        for (a, b, interval) in intervals {
            // Never allocate a partial raw counter interval across days.
            guard a >= lower && b < upper else {
                // Producer intervals are (start, end]; an end exactly at
                // the next Beijing midnight belongs to the next stats day.
                if a < upper && b >= lower { summary.skippedBoundaryWindows += 1 }
                continue
            }
            var window = UnknownWindow(start: a, end: b)
            let groups = Dictionary(grouping: interval.rows, by: \.assetId)
            let zeroes = Dictionary(grouping: interval.zeroAssetIds ?? [], by: { $0 })
            for assetID in Set(groups.keys).union(zeroes.keys) {
                guard let asset = rec.assets[assetID] else {
                    if unfiltered { window.failures["missing_baseline", default: 0] += 1 }
                    continue
                }
                guard (release.isEmpty || asset.release == release) &&
                      (format.isEmpty || asset.format == format) &&
                      (subject.isEmpty || asset.subject == subject) &&
                      (coverage.isEmpty || asset.coverage == coverage) else { continue }
                // A producer may retain earlier or watermark-straddling
                // archive windows as explicit coverage_unknown observations.
                // They cannot contribute to estimates, including apparent
                // zero or positive rows, but valid later windows remain usable.
                if a < since {
                    window.failures["coverage_unknown", default:0] += 1
                    continue
                }
                if let compact = zeroes[assetID] {
                    guard compact.count == 1, groups[assetID] == nil else {
                        window.failures["invalid", default: 0] += 1; continue
                    }
                    window.estimated += 1
                    continue
                }
                guard let observations = groups[assetID], observations.count == 1,
                      let row = observations.first else {
                    window.failures["invalid", default: 0] += 1; continue
                }
                guard row.status == "estimated", let raw = row.rawDelta, let recorded = row.tracked,
                      let gap = row.unknown, raw >= 0, recorded >= 0, recorded <= raw,
                      gap == raw-recorded else {
                    window.failures[row.status == "estimated" ? "invalid" : row.status, default: 0] += 1
                    continue
                }
                let (newRaw, rawOverflow) = window.raw.addingReportingOverflow(raw)
                let (newTracked, trackedOverflow) = window.tracked.addingReportingOverflow(recorded)
                let (newUnknown, gapOverflow) = window.unknown.addingReportingOverflow(gap)
                guard !rawOverflow && !trackedOverflow && !gapOverflow else {
                    summary.unavailableReason = "对账计数溢出。"; return summary
                }
                window.raw = newRaw; window.tracked = newTracked; window.unknown = newUnknown
                window.estimated += 1
            }
            if window.estimated > 0 || window.unavailable > 0 { summary.windows.append(window) }
        }
        // Also guard aggregate arithmetic across non-overlapping windows.
        var totalRaw = 0, totalTracked = 0, totalUnknown = 0
        for window in summary.windows {
            let (r, ro) = totalRaw.addingReportingOverflow(window.raw)
            let (t, to) = totalTracked.addingReportingOverflow(window.tracked)
            let (u, uo) = totalUnknown.addingReportingOverflow(window.unknown)
            guard !(ro || to || uo) else {
                return UnknownSummary(coverage: since, unavailableReason: "对账计数溢出。")
            }
            totalRaw = r; totalTracked = t; totalUnknown = u
        }
        if summary.estimatedPairs == 0 {
            summary.unavailableReason = "所选条件暂无可比较的完整采样窗口；不补零。"
        }
        return summary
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
    private let catalogOverride: Set<String>?
    init(refreshID: Int, timeZone: MetricsTimeZone, catalogOverride: Set<String>? = nil) {
        self.refreshID = refreshID; self.timeZone = timeZone; self.catalogOverride = catalogOverride
    }
    @SourceViewState private var publicCatalog: Set<String>?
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
    @SourceViewState private var unknownSummary: DownloadSourceReport.UnknownSummary?
    private var unknownSelection: String {
        [report?.collectedAt ?? "", String(days), release, format, subject, coverage].joined(separator: "\u{1f}")
    }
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
            // Paint a locally re-verified encrypted report before attempting
            // network refresh. A failed refresh cannot blank previous metrics.
            if report == nil, let cached = await Archive().cachedDownloadSources() {
                if let (updated, details) = try? await Self.project(cached), !Task.isCancelled {
                    report=updated; projection=details; detailPage=0
                }
            }
            do {
                let result = try await Archive().latestDownloadSources()
                let (updated, details) = try await Self.project(result.data)
                if !Task.isCancelled {
                    report = updated; projection = details; detailPage = 0
                    error = result.cachedFallback
                }
            } catch { if !Task.isCancelled { self.error = true } }
        }
        .task(id: refreshID) {
            // Independent from report loading: an unavailable public catalog
            // never blanks the statistics or fabricates historical links.
            let catalog = catalogOverride == nil ? await DownloadSourceReport.DirectCatalog.load() : catalogOverride
            if !Task.isCancelled { publicCatalog = catalog }
        }
        .task(id: unknownSelection) {
            unknownSummary = nil
            guard let report else { return }
            let selectedDays = days, selectedRelease = release, selectedFormat = format
            let selectedSubject = subject, selectedCoverage = coverage
            let value = await Task.detached(priority: .utility) {
                report.unknownSummary(days: selectedDays, release: selectedRelease, format: selectedFormat,
                                      subject: selectedSubject, coverage: selectedCoverage)
            }.value
            if !Task.isCancelled { unknownSummary = value }
        }
        .onChange(of: days) { _, _ in detailPage = 0 }
        .onChange(of: release) { _, _ in detailPage = 0 }
        .onChange(of: format) { _, _ in detailPage = 0 }
        .onChange(of: subject) { _, _ in detailPage = 0 }
        .onChange(of: coverage) { _, _ in detailPage = 0 }
    }
    nonisolated private static func project(_ data:Data) async throws -> (DownloadSourceReport,DownloadSourceReport.Projection) {
        try await Task.detached(priority:.utility) {
            let decoded=try DownloadSourceReport.verified(data)
            return (decoded,decoded.requestDetails())
        }.value
    }
    @ViewBuilder private func details(_ report: DownloadSourceReport) -> some View {
        let rows = report.selected(days: days, release: release, format: format, subject: subject, coverage: coverage)
        let total = rows.reduce(0) { $0 + $1.requests }
        let reconciliationAssets = Array(report.reconciliation?.assets.values ?? [:].values)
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
                ForEach(Set(report.rows.map(\.release)).union(reconciliationAssets.map(\.release)).sorted(), id: \.self) { Text($0).tag($0) }
            }
            Picker("文件类型", selection: $format) {
                Text("全部").tag("")
                ForEach(Set(report.rows.map(\.format)).union(reconciliationAssets.map(\.format)).sorted(), id: \.self) { Text($0).tag($0) }
            }
        }
        HStack {
            Picker("科目", selection: $subject) {
                Text("全部").tag("")
                ForEach(Set(report.rows.map(\.subject)).union(reconciliationAssets.map(\.subject)).sorted(), id: \.self) { Text($0).tag($0) }
            }
            Picker("覆盖年份／版次", selection: $coverage) {
                Text("全部").tag("")
                ForEach(Set(report.rows.map(\.coverage)).union(reconciliationAssets.map(\.coverage)).sorted(), id: \.self) { Text($0).tag($0) }
            }
        }
        let channels = DownloadSourceReport.channelCounts(rows)
        Text("已归因 \(total) 次").font(.headline)
        measuredChannel(label: "官网", count: channels.official, total: total)
        VStack(alignment: .leading, spacing: 6) {
            officialHost(source: "website", label: "新官网", count: channels.website,
                         fraction: channels.withinOfficial(channels.website))
            officialHost(source: "legacy", label: "旧 .io", count: channels.legacy,
                         fraction: channels.withinOfficial(channels.legacy))
        }
        .padding(.leading, 20)
        measuredChannel(label: "主 README", count: channels.readme, total: total,
                        destination: DownloadSourceReport.entryURL("readme"))
        unknownChannel(summary: unknownSummary)
        Divider()
        requestHistory(rows: rows, truncated: report.eventsTruncated == true)
    }

    @ViewBuilder private func measuredChannel(label: String, count: Int, total: Int,
                                               destination: URL? = nil) -> some View {
        let share = total > 0 ? Double(count) / Double(total) : 0
        HStack {
            if let destination {
                Link(label,destination:destination).help(destination.absoluteString)
                    .frame(width:110,alignment:.leading)
            } else { Text(label).frame(width:110,alignment:.leading) }
            ProgressView(value:share)
            Text(total > 0 ? String(format:"%d 次 · %.1f%%",count,share*100) : "0 次 · —")
                .monospacedDigit().frame(minWidth:105,alignment:.trailing)
        }
        if let destination {
            Link(destination.absoluteString,destination:destination).font(.caption)
                .padding(.leading,20)
        }
    }

    @ViewBuilder private func officialHost(source: String, label: String, count: Int,
                                            fraction: Double?) -> some View {
        HStack {
            Text(label).font(.caption).foregroundStyle(.secondary)
                .frame(minWidth:60,alignment:.leading)
            if let entry = DownloadSourceReport.entryURL(source) {
                Link(entry.absoluteString,destination:entry).font(.caption)
            }
            Spacer()
            Text(fraction.map { String(format:"%d 次 · 占官网 %.1f%%",count,$0*100) }
                 ?? "\(count) 次 · 占官网 —")
                .font(.caption.monospacedDigit())
        }
    }

    private func sampleTime(_ date: Date) -> String {
        "\(date.formatted(timeZone.day)) \(date.formatted(timeZone.clock))"
    }

    private func statusLabel(_ value: String) -> String {
        switch value {
        case "missing_baseline": "缺失可比基线"
        case "asset_changed": "附件替换或缺失"
        case "counter_reset": "计数回退／归零"
        case "attribution_exceeds_raw": "入口请求超过 GitHub 增量 · 口径差"
        case "legacy_time_unknown": "旧请求仅有日期"
        case "coverage_unknown": "采集覆盖未知"
        case "boundary_time_unknown": "窗口边界时间不明"
        default: "无效或不可比"
        }
    }

    @ViewBuilder private func unknownChannel(summary: DownloadSourceReport.UnknownSummary?) -> some View {
        // Deliberately not part of the three measured-source bars or source percentages.
        HStack {
            Text("Unknown").frame(width: 110, alignment: .leading)
            Text("未归因估计 · 非实测入口").foregroundStyle(.secondary)
            Spacer()
            if let estimated = summary?.unknown {
                Text("约 \(estimated) 次").font(.headline).monospacedDigit()
            } else {
                Text(summary == nil ? "正在核对…" : "暂不可估算").foregroundStyle(.secondary)
            }
        }
        Text("只在同一完整采样窗口、稳定附件 ID 的 GitHub 下载计数增量与三入口请求数可比时估计差额。Unknown 不计入上方实测百分比，不代表第四类真实下载事件，也没有逐次下载时刻。")
            .font(.caption).foregroundStyle(.secondary)
        if let summary {
            if let reason = summary.unavailableReason {
                Text(reason).font(.caption).foregroundStyle(.secondary)
            }
            if let since = summary.coverage {
                Text("有效对账起点（\(timeZone.label)）：\(sampleTime(since))；更早记录未测量。").font(.caption)
                    .foregroundStyle(.secondary)
            }
            if summary.unknown != nil {
                Text("可比附件×窗口 \(summary.estimatedPairs) 项 · GitHub 增量 \(summary.raw) · 入口请求 \(summary.tracked) · 估计差额 \(summary.unknown ?? 0)")
                    .font(.caption.monospacedDigit())
            }
            if summary.unavailablePairs > 0 || summary.skippedBoundaryWindows > 0 {
                Text("部分覆盖：\(summary.unavailablePairs) 个附件×窗口不可比，\(summary.skippedBoundaryWindows) 个跨选定范围边界窗口未纳入。")
                    .font(.caption).foregroundStyle(.secondary)
            }
            if !summary.windows.isEmpty {
                DisclosureGroup("查看实际对账采样窗口与不可比原因") {
                    LazyVStack(alignment: .leading, spacing: 6) {
                        ForEach(Array(summary.windows.enumerated()), id: \.offset) { _, window in
                            VStack(alignment: .leading, spacing: 2) {
                                Text("\(sampleTime(window.start)) 至 \(sampleTime(window.end))（\(timeZone.label)）")
                                    .font(.caption.monospacedDigit())
                                Text(window.estimated > 0
                                     ? "GitHub +\(window.raw) · 三入口 \(window.tracked) · Unknown 约 \(window.unknown) · 仅此采样窗口"
                                     : "该窗口暂无可比估计")
                                    .font(.caption)
                                ForEach(window.failures.keys.sorted(), id: \.self) { reason in
                                    Text("\(statusLabel(reason))：\(window.failures[reason] ?? 0) 项")
                                        .font(.caption2).foregroundStyle(.secondary)
                                }
                            }
                        }
                    }
                }.font(.caption)
            }
        }
    }

    @ViewBuilder private func requestHistory(rows: [DownloadSourceReport.Row], truncated: Bool) -> some View {
        let selected = Set(rows.map(DownloadSourceReport.Key.init))
        let detail = (projection?.rows ?? []).filter { selected.contains($0.key) }
        let timed = detail.reduce(0) { $0 + ($1.occurredAt == nil ? 0 : $1.requests) }
        let untimed = detail.reduce(0) { $0 + ($1.occurredAt == nil ? $1.requests : 0) }
        let pageCount = max(1, (detail.count + pageSize - 1) / pageSize)
        let page = min(detailPage, pageCount - 1)
        let visible = Array(detail.dropFirst(page * pageSize).prefix(pageSize))
        Text("下载请求时刻与来源网页").font(.headline)
        Text("精确时刻按\(timeZone.label)显示，统计日仍按北京时间；已知时刻 \(timed) 次，时刻未知 \(untimed) 次。旧记录或未收录时刻的剩余请求仅展示日期，不推测时间，也不与汇总重复计数。")
            .font(.caption).foregroundStyle(.secondary)
        let knownPage = detail.reduce(0) { $0 + ($1.page == nil ? 0 : $1.requests) }
        Text("网页路径或入口标记有记录 \(knownPage) 次，具体页面未记录 \(timed+untimed-knownPage) 次。来源按实际入口分组；仅在有可核验页面记录时显示其规范化网址（不含查询及片段）。链接标记页和 README 入口可能被复制，不能证明实际点击的页面；旧记录仅显示入口根地址。附件仅链接当前公开清单可核验的 GitHub 原始直链，不走归因接口。")
            .font(.caption).foregroundStyle(.secondary)
        if truncated {
            Text("服务端时刻明细已截断，未包含的请求保留为日期汇总。").font(.caption).foregroundStyle(.secondary)
        }
        if projection?.inconsistent == true {
            Text("部分时刻明细无效或与汇总不一致；保留原日期统计。").font(.caption).foregroundStyle(.secondary)
        }
        if projection?.pagesInconsistent == true {
            Text("部分页面记录无法核验或超过该秒请求数；保留原请求时刻和数量，页面未知。")
                .font(.caption).foregroundStyle(.secondary)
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
                        VStack(alignment:.leading,spacing:2) {
                            Text(item.row.source=="legacy" ? "官网 · 旧 .io" :
                                 item.row.source=="website" ? "官网 · 新官网" :
                                 item.row.source=="readme" ? "主 README" : item.row.source)
                                .font(.caption2).foregroundStyle(.secondary)
                            if let page=item.page,
                               let url=DownloadSourceReport.validatedPageURL(page.url,source:item.row.source,evidence:page.evidence) {
                                Link(destination:url) {
                                    Text(url.absoluteString).fixedSize(horizontal:false,vertical:true)
                                }.help(DownloadSourceReport.evidenceLabel(page.evidence))
                                Text(DownloadSourceReport.evidenceLabel(page.evidence)).font(.caption2)
                                    .foregroundStyle(.secondary)
                            } else if let entry = DownloadSourceReport.entryURL(item.row.source) {
                                Link(destination:entry) {
                                    Text(entry.absoluteString).fixedSize(horizontal:false,vertical:true)
                                }.help("实际入口根地址（具体页面未记录）")
                                Text("具体页面未记录").font(.caption2).foregroundStyle(.secondary)
                            } else {
                                Text("具体页面未记录").font(.caption2).foregroundStyle(.secondary)
                            }
                        }.frame(minWidth:165,maxWidth:245,alignment:.leading)
                        if let asset = DownloadSourceReport.directAssetURL(item.row,catalog:publicCatalog) {
                            Link(item.row.asset,destination:asset).help("GitHub 原始直链：" + asset.absoluteString)
                        } else {
                            VStack(alignment:.leading,spacing:1) {
                                Text(item.row.asset).textSelection(.enabled)
                                Text(publicCatalog == nil ? "直链待核验" : "当前清单未核验此旧附件")
                                    .font(.caption2).foregroundStyle(.secondary)
                            }
                        }
                        Spacer()
                        Text("\(item.requests) 次").monospacedDigit()
                    }.font(.caption)
                }
            }
        }
    }
}
