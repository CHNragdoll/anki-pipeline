// Owner metrics transport. Never cache decrypted private dashboard/report bytes on disk.
import CryptoKit
import Foundation

struct OwnerMetricsPointer: Codable {
    let version: Int
    let artifactId, runId: Int64
    let collectedAt, sha256: String
    let previousArtifactId: Int64?
    let dashboardURL: String?
    let historySha256: String?
    let historyFileSha256: String?
    let validationOnly: Bool?

    var protectedDashboardURL: URL? {
        guard validationOnly == nil, let value = dashboardURL, let parts = URLComponents(string: value),
              parts.scheme == "https", let host = parts.host?.lowercased(),
              host == (ProcessInfo.processInfo.environment["OWNER_ALLOWED_DASHBOARD_HOST"] ?? "stats.dad.ac.cn").lowercased(),
              host.hasSuffix(".dad.ac.cn"), !["kaoyan.dad.ac.cn", "yanxishi.dad.ac.cn"].contains(host),
              parts.user == nil, parts.password == nil, parts.port == nil || parts.port == 443,
              parts.query == nil, parts.fragment == nil,
              ["/", "/analystic/"].contains(parts.path) else { return nil }
        return parts.url
    }

    var digest: String { sha256.replacingOccurrences(of: "sha256:", with: "").lowercased() }
    var date: Date? { OwnerMetricsArchive.date(collectedAt) }
    var usable: Bool {
        version == 1 && artifactId > 0 && runId > 0 && date != nil &&
        digest.range(of: #"^[0-9a-f]{64}$"#, options: .regularExpression) != nil &&
        (validationOnly == nil || (validationOnly == true && dashboardURL == nil && previousArtifactId == nil))
    }
}

struct OwnerMetricsPayload {
    let pointer: OwnerMetricsPointer
    let dashboard: String
    let snapshot, history: Data
}

enum OwnerMetricsError: LocalizedError {
    case unavailable, invalidArtifact, invalidPayload, missingCLI
    var errorDescription: String? {
        switch self {
        case .unavailable: "保护统计暂不可用；保留最后一份已验证的本机快照。"
        case .invalidArtifact: "所有者归档文件校验失败。"
        case .invalidPayload: "所有者归档内容或采集时间不匹配。"
        case .missingCLI: "找不到本机已登录的 GitHub CLI。"
        }
    }
}

actor OwnerMetricsArchive {
    static let shared = OwnerMetricsArchive()
    static let pointerPath = "latest-owner-bundle.json"
    static let dashboardName = "latest-owner-dashboard.html.gpg"
    static let snapshotName = "latest-owner-snapshot.json.gpg"
    static let historyName = "latest-owner-history.json.gpg"
    private static let members = [dashboardName, snapshotName, historyName]
    private static let modeKey = "metricsOwnerOnlyVerified"
    private static let limit = 32 * 1024 * 1024

    // This marker survives restart. Once activated by a verified encrypted bundle, no public metrics fallback.
    // The environment opt-in is useful for a release gate and allows a fail-closed installation.
    nonisolated static var required: Bool {
        ProcessInfo.processInfo.environment["STAR_METRICS_REQUIRE_OWNER"] == "1" ||
        UserDefaults.standard.bool(forKey: modeKey)
    }

    private struct Saved: Codable { let pointer: OwnerMetricsPointer; let zip: Data }
    private static let cacheURL = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent(".local/share/anki-pipeline/owner-metrics", isDirectory: true)
        .appendingPathComponent("verified-bundle.json")
    private var last: OwnerMetricsPayload?
    private var lastAttempt = Date.distantPast
    private var inflight: Task<OwnerMetricsPayload?, Error>?

    #if OWNER_METRICS_REHEARSAL
    // Compiled only into the separately identified, non-collection QA application.
    private var rehearsalOnly = false
    func beginRehearsal(pointer: URL, zip: URL) async throws {
        let verified = try await Self.audit(pointer: pointer, zip: zip)
        rehearsalOnly = true
        last = verified
    }
    #endif

    nonisolated static func date(_ text: String) -> Date? {
        let format = ISO8601DateFormatter()
        if let date = format.date(from: text) { return date }
        format.formatOptions.insert(.withFractionalSeconds)
        return format.date(from: text)
    }

    func cached() async -> OwnerMetricsPayload? {
        if let last { return last }
        guard let saved = Self.loadSaved(), saved.pointer.protectedDashboardURL != nil,
              let payload = try? await Self.decode(saved.pointer, zip: saved.zip,
                                                      decrypt: { try await Archive().decryptOwnerBytes($0) }) else { return nil }
        last = payload
        UserDefaults.standard.set(true, forKey: Self.modeKey)
        return payload
    }

    // All simultaneous native modules share one download/decryption. Re-use the newest
    // verified in-memory payload briefly, but refresh again on the next collection.
    func latest() async throws -> OwnerMetricsPayload? {
        #if OWNER_METRICS_REHEARSAL
        if rehearsalOnly { return last }
        #endif
        if let inflight { return try await inflight.value }
        if Date.now.timeIntervalSince(lastAttempt) < 45 {
            if let last { return last }
            if Self.required { throw OwnerMetricsError.unavailable }
            return nil
        }
        lastAttempt = .now
        let task = Task<OwnerMetricsPayload?, Error> {
            let cached = await self.cached()
            do {
                let data = try await Archive().publicRun(path: Self.pointerPath)
                let pointer = try JSONDecoder().decode(OwnerMetricsPointer.self, from: data)
                guard pointer.usable else { throw OwnerMetricsError.invalidArtifact }
                // The publisher issues a live dashboardURL only after the real owner
                // web gate. Rehearsal bundles deliberately lack it; never activate from those.
                guard pointer.protectedDashboardURL != nil else { throw OwnerMetricsError.unavailable }
                if let cached, let old = cached.pointer.date, let new = pointer.date, new <= old {
                    return cached
                }
                let zip = try await Self.download(pointer.artifactId)
                let payload = try await Self.decode(pointer, zip: zip,
                                                    decrypt: { try await Archive().decryptOwnerBytes($0) })
                // Only verified encrypted bytes are persistent; plaintext never enters this file.
                try Self.store(Saved(pointer: pointer, zip: zip))
                return payload
            } catch {
                if let cached { return cached }
                if Self.required { throw error }
                // Staging until the first owner bundle exists. No fallback after successful activation.
                return nil
            }
        }
        inflight = task
        defer { inflight = nil }
        let result = try await task.value
        if let result {
            last = result
            UserDefaults.standard.set(true, forKey: Self.modeKey)
        }
        return result
    }

    private static func loadSaved() -> Saved? {
        guard let data = try? Data(contentsOf: cacheURL), data.count <= 2 * limit else { return nil }
        return try? JSONDecoder().decode(Saved.self, from: data)
    }

    private static func store(_ saved: Saved) throws {
        let directory = cacheURL.deletingLastPathComponent()
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true,
                                                 attributes: [.posixPermissions: 0o700])
        try FileManager.default.setAttributes([.posixPermissions: 0o700], ofItemAtPath: directory.path)
        // Encode the already encrypted artifact and metadata in one atomic file.
        let data = try JSONEncoder().encode(saved)
        try data.write(to: cacheURL, options: .atomic)
        try FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: cacheURL.path)
    }

    private static func command(_ executable: String, _ args: [String], seconds: TimeInterval) async throws -> Data {
        try await Task.detached(priority: .utility) {
            let p = Process(), output = Pipe()
            p.executableURL = URL(fileURLWithPath: executable)
            p.arguments = args
            var environment = ProcessInfo.processInfo.environment
            environment["GH_PROMPT_DISABLED"] = "1"
            p.environment = environment
            p.standardInput = FileHandle.nullDevice
            p.standardOutput = output
            p.standardError = FileHandle.nullDevice
            try p.run()
            let watchdog = DispatchWorkItem { if p.isRunning { p.terminate() } }
            DispatchQueue.global(qos: .utility).asyncAfter(deadline: .now() + seconds, execute: watchdog)
            defer { watchdog.cancel() }
            var data = Data()
            while let block = try output.fileHandleForReading.read(upToCount: 128 * 1024), !block.isEmpty {
                if data.count + block.count > limit {
                    if p.isRunning { p.terminate() }
                    p.waitUntilExit()
                    throw OwnerMetricsError.invalidArtifact
                }
                data.append(block)
            }
            p.waitUntilExit()
            guard p.terminationStatus == 0 else { throw OwnerMetricsError.unavailable }
            return data
        }.value
    }

    private static func download(_ artifact: Int64) async throws -> Data {
        guard artifact > 0,
              let gh = ["/opt/homebrew/bin/gh", "/usr/local/bin/gh"].first(where: {
                  FileManager.default.isExecutableFile(atPath: $0)
              }) else { throw OwnerMetricsError.missingCLI }
        // Existing authenticated local GitHub CLI. Fixed repository and artifact endpoint, no new credential.
        return try await command(gh, ["api", "--hostname", "github.com",
                            "repos/CHNragdoll/anki-pipeline/actions/artifacts/\(artifact)/zip"], seconds: 70)
    }

    /// Audit the official workflow rehearsal without installing the new mode or
    /// updating the real cache, settings, network, or collection state.
    nonisolated static func audit(pointer: URL, zip: URL) async throws -> OwnerMetricsPayload {
        guard let pointerSize = try pointer.resourceValues(forKeys: [.fileSizeKey]).fileSize,
              let zipSize = try zip.resourceValues(forKeys: [.fileSizeKey]).fileSize,
              pointerSize > 0, pointerSize <= 32 * 1024, zipSize > 0, zipSize <= limit
        else { throw OwnerMetricsError.invalidArtifact }
        let pointerData = try Data(contentsOf: pointer)
        let descriptor = try JSONDecoder().decode(OwnerMetricsPointer.self, from: pointerData)
        let boxed = try Data(contentsOf: zip)
        return try await decode(descriptor, zip: boxed, decrypt: { try await Archive().decryptOwnerBytes($0) })
    }

    // Injectable decryption permits an isolated fixture to exercise the identical digest,
    // filename, content and time checks without touching the owner's passphrase.
    nonisolated static func decode(_ pointer: OwnerMetricsPointer, zip: Data,
                                   decrypt: @escaping (Data) async throws -> Data) async throws -> OwnerMetricsPayload {
        guard pointer.usable, zip.count > 0, zip.count <= limit,
              SHA256.hash(data: zip).map({ String(format: "%02x", $0) }).joined() == pointer.digest else {
            throw OwnerMetricsError.invalidArtifact
        }
        let directory = FileManager.default.temporaryDirectory.appendingPathComponent("owner-metrics-\(UUID())", isDirectory: true)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: false,
                                                 attributes: [.posixPermissions: 0o700])
        defer { try? FileManager.default.removeItem(at: directory) }
        let archive = directory.appendingPathComponent("owner.zip")
        try zip.write(to: archive)
        let list = try await command("/usr/bin/unzip", ["-Z1", archive.path], seconds: 12)
        let names = String(decoding: list, as: UTF8.self).split(whereSeparator: \.isNewline).map(String.init)
        guard names.count == members.count, Set(names) == Set(members) else { throw OwnerMetricsError.invalidArtifact }
        var decoded: [String: Data] = [:]
        for name in members {
            // -p writes only to stdout. No path in the ZIP can create a local file.
            let encrypted = try await command("/usr/bin/unzip", ["-p", archive.path, name], seconds: 12)
            decoded[name] = try await decrypt(encrypted)
        }
        guard let dashboardBytes = decoded[dashboardName], let snapshot = decoded[snapshotName],
              let history = decoded[historyName], let html = String(data: dashboardBytes, encoding: .utf8),
              html.contains("id=\"metrics-data\""), html.contains("window.setMetricsTimeZone"),
              html.contains("</html>"),
              let marker = html.range(of: "<script id=\"metrics-data\" type=\"application/json\">"),
              html[marker.upperBound...].hasPrefix("{\"schema\": \"project-metrics.v1\", \"repository\": \"CHNragdoll/anki-pipeline\","),
              let start = html[marker.upperBound...].range(of: "\"collected_at\": \"")?.upperBound,
              let end = html[start...].firstIndex(of: "\""),
              let htmlDate = date(String(html[start..<end])),
              let object = try JSONSerialization.jsonObject(with: snapshot) as? [String: Any],
              object["schema"] as? String == "project-metrics.v1",
              object["repository"] as? String == "CHNragdoll/anki-pipeline",
              let stamp = object["collected_at"] as? String, let snapshotDate = date(stamp),
              let pointerDate = pointer.date, htmlDate == snapshotDate, snapshotDate == pointerDate,
              object["history"] is [String: Any],
              pointer.historyFileSha256.map({ expected in
                  SHA256.hash(data: history).map { String(format: "%02x", $0) }.joined() == expected.lowercased()
              }) ?? true,
              let past = try JSONSerialization.jsonObject(with: history) as? [String: Any],
              past["stars_beijing"] is [String: Any], past["views"] is [String: Any],
              past["downloads"] is [String: Any] else {
            throw OwnerMetricsError.invalidPayload
        }
        return OwnerMetricsPayload(pointer: pointer, dashboard: html, snapshot: snapshot, history: history)
    }
}

// Central gate for all native public-statistics consumers. The owner pointer itself
// is public metadata; after activation, no raw Page snapshot can silently replace it.
enum OwnerMetricsAccess {
    static func latestSnapshot() async throws -> Data {
        if let bundle = try await OwnerMetricsArchive.shared.latest() { return bundle.snapshot }
        guard !OwnerMetricsArchive.required else { throw OwnerMetricsError.unavailable }
        let configuration = URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest = 25
        configuration.timeoutIntervalForResource = 50
        let session = URLSession(configuration: configuration)
        defer { session.finishTasksAndInvalidate() }
        let url = ProjectMetrics.siteURL.appendingPathComponent("snapshot.json")
        let (data, response) = try await session.data(for: URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData))
        guard (response as? HTTPURLResponse)?.statusCode == 200 else { throw RosterError.invalidResponse }
        guard !OwnerMetricsArchive.required else { throw OwnerMetricsError.unavailable }
        return data
    }

    static func protectedWebURL() async -> URL? {
        let bundle = (try? await OwnerMetricsArchive.shared.latest()) ?? nil
        return bundle?.pointer.protectedDashboardURL
    }

    static func useOwnerArchive() async throws -> Bool {
        if OwnerMetricsArchive.required { return true }
        return try await OwnerMetricsArchive.shared.latest() != nil
    }
}
