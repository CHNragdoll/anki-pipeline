import Foundation

struct Star: Decodable {
    let id: Int64
    let login: String
    let starredAt: Date?

    var profileURL: URL {
        URL(string: "https://github.com")!.appendingPathComponent(login)
    }

    var avatarURL: URL { avatarURL(size: 80) }

    func avatarURL(size: Int) -> URL {
        URL(string: "https://avatars.githubusercontent.com/u/\(id)?s=\(size)&v=4")!
    }
}

struct Snapshot: Decodable {
    struct Changes: Decodable {
        let previousAt: Date
        let added: [Star]
        let removed: [Star]
    }

    let collectedAt: Date
    let users: [Star]?
    let changes: Changes?
}

struct StarEvent: Identifiable {
    let star: Star
    let detectedAt: Date
    let previousAt: Date
    let added: Bool
    var baseline = false

    var exactTime: Date? {
        guard added, let time = star.starredAt, time <= detectedAt else { return nil }
        return time
    }

    var time: Date { exactTime ?? detectedAt }
    var id: String { "\(detectedAt.timeIntervalSince1970):\(added):\(star.id)" }
}

struct Roster {
    let snapshots: [Snapshot]
    let unavailable: Int
    let nonComparable: Int

    var latest: Snapshot? { snapshots.last }

    var events: [StarEvent] {
        let changes = snapshots.flatMap { snapshot -> [StarEvent] in
            guard let changes = snapshot.changes else { return [] }
            return [(true, changes.added), (false, changes.removed)].flatMap { added, stars in
                stars.map { StarEvent(star: $0, detectedAt: snapshot.collectedAt,
                                     previousAt: changes.previousAt, added: added) }
            }
        }
        var history: [StarEvent] = []
        if let first = snapshots.first, first.changes == nil {
            history = (first.users ?? []).compactMap { star in
                guard let time = star.starredAt, time <= first.collectedAt else { return nil }
                return StarEvent(star: star, detectedAt: first.collectedAt,
                                 previousAt: first.collectedAt, added: true, baseline: true)
            }
        }
        return (changes + history).sorted {
            ($0.time, $0.detectedAt, $0.id) > ($1.time, $1.detectedAt, $1.id)
        }
    }

    var members: [Star] {
        (latest?.users ?? []).sorted {
            ($0.starredAt ?? .distantPast, $0.id) > ($1.starredAt ?? .distantPast, $1.id)
        }
    }
}

enum RosterError: LocalizedError {
    case noKey, noGPG, invalidResponse, rateLimit, invalidTree, decrypt, noHistory

    var errorDescription: String? {
        switch self {
        case .noKey: "找不到现有的本机解密文件。"
        case .noGPG: "找不到本机 GPG。"
        case .invalidResponse: "GitHub 请求失败，请检查网络后刷新。"
        case .rateLimit: "GitHub 暂时限制了请求次数，请稍后刷新。"
        case .invalidTree: "GitHub 未返回完整的归档目录。"
        case .decrypt: "无法用现有密钥解密名单。"
        case .noHistory: "暂时没有可读取的完整 Star 名单。"
        }
    }
}

struct Archive {
    private struct Tree: Decodable {
        struct Entry: Decodable {
            let path: String
            let type: String
        }

        let tree: [Entry]
        let truncated: Bool
    }

    private let key = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent(".local/share/anki-pipeline/star-roster/passphrase")
    private let api = URL(string: "https://api.github.com/repos/CHNragdoll/anki-pipeline")!
    private let raw = URL(string: "https://raw.githubusercontent.com/CHNragdoll/anki-pipeline/project-metrics")!
    private static let session: URLSession = {
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = 22
        config.timeoutIntervalForResource = 40
        return URLSession(configuration: config)
    }()

    func load() async throws -> Roster {
        guard FileManager.default.isReadableFile(atPath: key.path) else { throw RosterError.noKey }
        guard let gpg = ["/opt/homebrew/bin/gpg", "/usr/local/bin/gpg", "/usr/local/MacGPG2/bin/gpg"]
            .first(where: { FileManager.default.isExecutableFile(atPath: $0) }) else { throw RosterError.noGPG }

        let paths = try await recordedPaths(["stargazers.json.gpg"])["stargazers.json.gpg"] ?? []

        var byTime: [Date: Snapshot] = [:]
        var failures = 0
        var nonComparable = 0
        for start in stride(from: 0, to: paths.count, by: 8) {
            let batch = paths[start..<min(start + 8, paths.count)]
            await withTaskGroup(of: Snapshot?.self) { group in
                for path in batch {
                    group.addTask { try? await read(path: path, gpg: gpg) }
                }
                for await snapshot in group {
                    guard let snapshot else { failures += 1; continue }
                    guard snapshot.users != nil else { nonComparable += 1; continue }
                    if byTime[snapshot.collectedAt]?.changes == nil {
                        byTime[snapshot.collectedAt] = snapshot
                    }
                }
            }
        }

        // The latest pointer can advance between the directory lookup and the bulk fetch.
        do {
            let latest: Snapshot = try await read(path: "latest-stargazers.json.gpg", gpg: gpg)
            if latest.users != nil { byTime[latest.collectedAt] = latest }
        } catch {
            guard !byTime.isEmpty else { throw error }
        }
        guard !byTime.isEmpty else { throw RosterError.noHistory }
        return Roster(snapshots: byTime.values.sorted { $0.collectedAt < $1.collectedAt },
                      unavailable: failures, nonComparable: nonComparable)
    }

    func recordedPaths(_ filenames: [String]) async throws -> [String: [String]] {
        let treeURL = URL(string: api.absoluteString + "/git/trees/project-metrics?recursive=1")!
        let treeData: Data
        do {
            treeData = try await fetch(treeURL)
        } catch RosterError.rateLimit {
            treeData = try authenticatedTree()
        }
        let tree = try JSONDecoder().decode(Tree.self, from: treeData)
        guard !tree.truncated else { throw RosterError.invalidTree }
        let candidates = tree.tree.filter {
            $0.type == "blob" && $0.path.range(of: #"^runs/[0-9]+/[0-9]+/[^/]+$"#,
                                              options: .regularExpression) != nil
        }.map(\.path)
        return Dictionary(grouping: candidates.filter { path in
            filenames.contains(String(path.split(separator: "/").last ?? ""))
        }) { String($0.split(separator: "/").last ?? "") }
    }

    func publicRun(path: String) async throws -> Data {
        try await archiveBytes(path: path)
    }

    func encryptedForkRun(path: String) async throws -> ForkSample {
        guard FileManager.default.isReadableFile(atPath: key.path) else { throw RosterError.noKey }
        guard let gpg = ["/opt/homebrew/bin/gpg", "/usr/local/bin/gpg", "/usr/local/MacGPG2/bin/gpg"]
            .first(where: { FileManager.default.isExecutableFile(atPath: $0) }) else { throw RosterError.noGPG }
        return try await read(path: path, gpg: gpg)
    }

    func encryptedExportRun(path: String) async throws -> Data {
        guard FileManager.default.isReadableFile(atPath: key.path) else { throw RosterError.noKey }
        guard let gpg = ["/opt/homebrew/bin/gpg", "/usr/local/bin/gpg", "/usr/local/MacGPG2/bin/gpg"]
            .first(where: { FileManager.default.isExecutableFile(atPath: $0) }) else { throw RosterError.noGPG }
        return try await decrypt(path: path, gpg: gpg)
    }

    func cachedDownloadSources() async -> Data? {
        await LatestDownloadSourceArchive.shared.cached()
    }

    func latestDownloadSources() async throws -> (data:Data,cachedFallback:Bool) {
        try await LatestDownloadSourceArchive.shared.latest()
    }

    func decryptOwnerBytes(_ encrypted: Data) async throws -> Data {
        guard FileManager.default.isReadableFile(atPath: key.path) else { throw RosterError.noKey }
        guard let gpg = ["/opt/homebrew/bin/gpg", "/usr/local/bin/gpg", "/usr/local/MacGPG2/bin/gpg"]
            .first(where: { FileManager.default.isExecutableFile(atPath: $0) }) else { throw RosterError.noGPG }
        return try await Self.decrypt(encrypted, gpg: gpg, key: key)
    }

    func metricsRunPaths(_ paths: [String: [String]], owner: Bool) -> [String] {
        let plain = paths["snapshot.json"] ?? []
        guard owner else { return plain }
        let sealed = paths["owner-snapshot.json.gpg"] ?? []
        let encryptedRuns = Set(sealed.map { $0.split(separator: "/").dropLast().joined(separator: "/") })
        // Preserve pre-migration history already stored on this Mac, without requesting a public file.
        return sealed + plain.filter { path in
            let run = path.split(separator: "/").dropLast().joined(separator: "/")
            return !encryptedRuns.contains(run) && ArchiveFiles.location(path).map {
                FileManager.default.isReadableFile(atPath: $0.path)
            } == true
        }
    }

    func uncachedLegacyRunCount(_ paths: [String: [String]], owner: Bool, selected: [String]) -> Int {
        guard owner else { return 0 }
        let all = Set(((paths["snapshot.json"] ?? []) + (paths["owner-snapshot.json.gpg"] ?? [])).map {
            $0.split(separator: "/").dropLast().joined(separator: "/")
        })
        let known = Set(selected.map { $0.split(separator: "/").dropLast().joined(separator: "/") })
        return all.subtracting(known).count
    }

    func metricsRun(path: String, owner: Bool) async throws -> Data {
        if path.hasSuffix("/owner-snapshot.json.gpg") { return try await encryptedExportRun(path: path) }
        if owner || OwnerMetricsArchive.required {
            guard let local = ArchiveFiles.location(path), let data = try? Data(contentsOf: local), !data.isEmpty
            else { throw OwnerMetricsError.unavailable }
            return data
        }
        return try await publicRun(path: path)
    }

    private func authenticatedTree() throws -> Data {
        guard let gh = ["/opt/homebrew/bin/gh", "/usr/local/bin/gh"]
            .first(where: { FileManager.default.isExecutableFile(atPath: $0) }) else {
            throw RosterError.rateLimit
        }
        let process = Process()
        let output = Pipe()
        process.executableURL = URL(fileURLWithPath: gh)
        process.arguments = ["api", "repos/CHNragdoll/anki-pipeline/git/trees/project-metrics?recursive=1"]
        var environment = ProcessInfo.processInfo.environment
        environment["GH_PROMPT_DISABLED"] = "1"
        process.environment = environment
        process.standardOutput = output
        process.standardError = FileHandle.nullDevice
        try process.run()
        let data = output.fileHandleForReading.readDataToEndOfFile()
        process.waitUntilExit()
        guard process.terminationStatus == 0 else { throw RosterError.rateLimit }
        return data
    }

    private func fetch(_ url: URL) async throws -> Data {
        let (data, response) = try await Self.session.data(from: url)
        guard let response = response as? HTTPURLResponse else { throw RosterError.invalidResponse }
        if response.statusCode == 429 || response.value(forHTTPHeaderField: "x-ratelimit-remaining") == "0"
            && response.statusCode == 403 { throw RosterError.rateLimit }
        guard response.statusCode == 200 else { throw RosterError.invalidResponse }
        return data
    }

    func readBatch<Value>(_ paths: [String], load: @escaping (String) async throws -> Value) async -> [Value] {
        var results: [Value] = []
        for start in stride(from: 0, to: paths.count, by: 8) {
            guard !Task.isCancelled else { break }
            let batch = paths[start..<min(start + 8, paths.count)]
            await withTaskGroup(of: Value?.self) { group in
                for path in batch { group.addTask { try? await load(path) } }
                for await result in group { if let result { results.append(result) } }
            }
        }
        return results
    }

    func decoder() -> JSONDecoder {
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        decoder.dateDecodingStrategy = .iso8601
        return decoder
    }

    private func read<Entry: Decodable>(path: String, gpg: String) async throws -> Entry {
        let plaintext = try await decrypt(path: path, gpg: gpg)
        return try decoder().decode(Entry.self, from: plaintext)
    }

    private func archiveBytes(path: String, useCache: Bool = true) async throws -> Data {
        try Task.checkCancellation()
        let location = ArchiveFiles.location(path)
        if useCache, let location, let data = try? Data(contentsOf: location), !data.isEmpty {
            return data
        }
        let data = try await fetch(raw.appendingPathComponent(path))
        if let location { ArchiveFiles.store(data, at: location) }
        return data
    }

    private static let decryptedRuns: NSCache<NSString, NSData> = {
        let cache = NSCache<NSString, NSData>()
        cache.totalCostLimit = 16 * 1024 * 1024
        return cache
    }()

    private func decrypt(path: String, gpg: String) async throws -> Data {
        try Task.checkCancellation()
        let immutable = ArchiveFiles.location(path) != nil
        let cacheKey = path as NSString
        if immutable, let cached = Self.decryptedRuns.object(forKey: cacheKey) {
            return cached as Data
        }
        let encrypted = try await archiveBytes(path: path)
        let plaintext: Data
        do {
            plaintext = try await Self.decrypt(encrypted, gpg: gpg, key: key)
        } catch RosterError.decrypt {
            guard immutable else { throw RosterError.decrypt }
            let replacement = try await archiveBytes(path: path, useCache: false)
            plaintext = try await Self.decrypt(replacement, gpg: gpg, key: key)
        }
        if immutable {
            Self.decryptedRuns.setObject(plaintext as NSData, forKey: cacheKey, cost: plaintext.count)
        }
        return plaintext
    }

    private static let decryptQueue: OperationQueue = {
        let queue = OperationQueue()
        queue.name = "StarRoster.decrypt"
        queue.qualityOfService = .utility
        queue.maxConcurrentOperationCount = 4
        return queue
    }()

    private static let processWatchdog = DispatchQueue(label: "StarRoster.decrypt-watchdog", qos: .utility)

    private static func decrypt(_ encrypted: Data, gpg: String, key: URL) async throws -> Data {
        try Task.checkCancellation()
        let plaintext: Data = try await withCheckedThrowingContinuation { continuation in
            decryptQueue.addOperation {
                continuation.resume(with: Result {
                    let files = FileManager.default
                    let directory = files.temporaryDirectory.appendingPathComponent("star-roster-\(UUID())", isDirectory: true)
                    try files.createDirectory(at: directory, withIntermediateDirectories: false,
                                              attributes: [.posixPermissions: 0o700])
                    defer { try? files.removeItem(at: directory) }
                    let input = directory.appendingPathComponent("archive.gpg")
                    try encrypted.write(to: input)

                    // GPG reads a complete encrypted file. No concurrent stdin writer
                    // or plaintext file is needed while stdout is being drained.
                    let process = Process()
                    let output = Pipe()
                    process.executableURL = URL(fileURLWithPath: gpg)
                    process.arguments = ["--quiet", "--batch", "--no-tty", "--pinentry-mode", "loopback",
                                         "--passphrase-file", key.path, "--decrypt", input.path]
                    process.standardInput = FileHandle.nullDevice
                    process.standardOutput = output
                    process.standardError = FileHandle.nullDevice
                    try process.run()
                    let watchdog = DispatchWorkItem {
                        if process.isRunning { process.terminate() }
                    }
                    processWatchdog.asyncAfter(deadline: .now() + 15, execute: watchdog)
                    defer { watchdog.cancel() }
                    let data = output.fileHandleForReading.readDataToEndOfFile()
                    process.waitUntilExit()
                    guard process.terminationStatus == 0 else { throw RosterError.decrypt }
                    return data
                })
            }
        }
        try Task.checkCancellation()
        return plaintext
    }
}

/// Run files are immutable on the archive branch. Mutable latest pointers and the
/// directory listing still go to GitHub so newly collected runs appear on export.
private enum ArchiveFiles {
    private static let root = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0]
        .appendingPathComponent("local.anki-pipeline.star-roster/archive-v1", isDirectory: true)

    static func location(_ path: String) -> URL? {
        guard path.range(of: #"^runs/[0-9]+/[0-9]+/(snapshot\.json|owner-snapshot\.json\.gpg|stargazers\.json\.gpg|forks\.json\.gpg)$"#,
                         options: .regularExpression) != nil else { return nil }
        return root.appendingPathComponent(path)
    }

    static func store(_ data: Data, at url: URL) {
        let files = FileManager.default
        try? files.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true,
                                   attributes: [.posixPermissions: 0o700])
        try? data.write(to: url, options: .atomic)
    }
}

/// Mutable encrypted source reports use a verified immutable Git blob and
/// private last-known-good ciphertext. Never read a public plaintext report.
private actor LatestDownloadSourceArchive {
    static let shared = LatestDownloadSourceArchive()
    private static let path = "latest-download-sources.json.gpg"
    private static let cache = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent(".local/share/anki-pipeline/owner-metrics",isDirectory:true)
        .appendingPathComponent("verified-download-sources.json")
    private struct Metadata: Decodable { let sha,path,type:String; let size:Int }
    private struct Blob: Decodable { let sha,content,encoding:String; let size:Int }
    private struct Verified {
        let box:DownloadSourceBox
        let data:Data
        let date:Date
    }
    private var last:Verified?
    private var inFlight:Task<(data:Data,cachedFallback:Bool),Error>?

    private func verify(_ box:DownloadSourceBox) async throws -> Verified {
        guard box.valid else { throw RosterError.invalidResponse }
        let data=try await Archive().decryptOwnerBytes(box.encrypted)
        let report=try DownloadSourceReport.verified(data)
        guard let date=DownloadSourceReport.date(report.collectedAt) else { throw RosterError.invalidResponse }
        return .init(box:box,data:data,date:date)
    }
    private func readCache() async -> Verified? {
        if let last { return last }
        let url=Self.cache
        guard let size=try? url.resourceValues(forKeys:[.fileSizeKey]).fileSize,
              size>0,size<=2*DownloadSourceBox.limit,
              let encoded=try? Data(contentsOf:url),let box=try? JSONDecoder().decode(DownloadSourceBox.self,from:encoded),
              let verified=try? await verify(box) else { return nil }
        last=verified
        return verified
    }
    func cached() async -> Data? { await readCache()?.data }
    private func store(_ box:DownloadSourceBox) throws {
        let url=Self.cache,dir=url.deletingLastPathComponent(),files=FileManager.default
        try files.createDirectory(at:dir,withIntermediateDirectories:true,attributes:[.posixPermissions:0o700])
        let resource=try dir.resourceValues(forKeys:[.isSymbolicLinkKey,.isDirectoryKey])
        guard resource.isSymbolicLink != true, resource.isDirectory == true else { throw RosterError.invalidResponse }
        try files.setAttributes([.posixPermissions:0o700],ofItemAtPath:dir.path)
        let encoded=try JSONEncoder().encode(box)
        // Create an owner-only temporary ciphertext in this same private
        // directory before replacing the old report atomically.
        let tmp=dir.appendingPathComponent(".download-sources-"+UUID().uuidString)
        defer { try? files.removeItem(at:tmp) }
        guard files.createFile(atPath:tmp.path,contents:encoded,attributes:[.posixPermissions:0o600]) else {
            throw RosterError.invalidResponse
        }
        if files.fileExists(atPath:url.path) { _ = try files.replaceItemAt(url,withItemAt:tmp) }
        else { try files.moveItem(at:tmp,to:url) }
        try files.setAttributes([.posixPermissions:0o600],ofItemAtPath:url.path)
    }

    func latest() async throws -> (data:Data,cachedFallback:Bool) {
        if let inFlight { return try await inFlight.value }
        let task=Task<(data:Data,cachedFallback:Bool),Error> {
            let previous=await self.readCache()
            do {
                let reply=try await Self.gh(["repos/CHNragdoll/anki-pipeline/contents/"+Self.path+"?ref=project-metrics",
                    "--jq","{sha,path,type,size}"],limit:32*1024)
                let meta=try JSONDecoder().decode(Metadata.self,from:reply)
                guard meta.path==Self.path,meta.type=="file",meta.size>0,
                      meta.size<=DownloadSourceBox.limit,meta.sha.range(of:#"^[0-9a-f]{40}$"#,options:.regularExpression) != nil
                else { throw RosterError.invalidResponse }
                if let previous,previous.box.blobSHA==meta.sha,previous.box.encrypted.count==meta.size {
                    return (previous.data,false)
                }
                let raw=try await Self.gh(["repos/CHNragdoll/anki-pipeline/git/blobs/"+meta.sha,
                    "--jq","{sha,size,encoding,content}"],limit:2*DownloadSourceBox.limit)
                let blob=try JSONDecoder().decode(Blob.self,from:raw)
                guard blob.sha==meta.sha,blob.size==meta.size,blob.encoding=="base64",
                      let sealed=Data(base64Encoded:blob.content.replacingOccurrences(of:"\n",with:"").replacingOccurrences(of:"\r",with:"")),
                      sealed.count==meta.size else { throw RosterError.invalidResponse }
                let current=try await self.verify(.init(blobSHA:meta.sha,encrypted:sealed))
                if let previous,previous.date>current.date { return (previous.data,true) }
                try self.store(current.box)
                self.last=current
                return (current.data,false)
            } catch {
                if let previous { return (previous.data,true) }
                throw error
            }
        }
        inFlight=task
        defer { inFlight=nil }
        return try await task.value
    }
    private nonisolated static func gh(_ args:[String],limit:Int) async throws -> Data {
        try await Task.detached(priority:.utility) {
            guard let gh=["/opt/homebrew/bin/gh","/usr/local/bin/gh"].first(where:{FileManager.default.isExecutableFile(atPath:$0)})
            else { throw RosterError.invalidResponse }
            let p=Process(),out=Pipe()
            p.executableURL=URL(fileURLWithPath:gh)
            p.arguments=["api","--hostname","github.com"]+args
            var env=ProcessInfo.processInfo.environment;env["GH_PROMPT_DISABLED"]="1";p.environment=env
            p.standardInput=FileHandle.nullDevice;p.standardOutput=out;p.standardError=FileHandle.nullDevice
            try p.run()
            let timer=DispatchWorkItem { if p.isRunning { p.terminate() } }
            DispatchQueue.global(qos:.utility).asyncAfter(deadline:.now()+22,execute:timer)
            defer { timer.cancel() }
            var data=Data()
            while let b=try out.fileHandleForReading.read(upToCount:128*1024),!b.isEmpty {
                if data.count+b.count>limit { if p.isRunning{p.terminate()};p.waitUntilExit();throw RosterError.invalidResponse }
                data.append(b)
            }
            p.waitUntilExit()
            guard p.terminationStatus==0 else { throw RosterError.invalidResponse }
            return data
        }.value
    }
}
