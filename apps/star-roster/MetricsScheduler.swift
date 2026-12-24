import Foundation
import Darwin

enum MetricsCollectionMode: String, Codable, CaseIterable, Identifiable {
    case off, hourly, halfHourly
    var id: Self { self }
    var label: String {
        switch self { case .off: "关闭"; case .hourly: "每小时整点"; case .halfHourly: "每半小时" }
    }
    var seconds: Int64 { self == .halfHourly ? 1800 : 3600 }
    // Asia/Shanghai is UTC+08:00 and is aligned with UTC :00/:30.
    func slot(at date: Date) -> MetricsSlot {
        let tick = Int64(floor(date.timeIntervalSince1970 / Double(seconds))) * seconds
        return .init(start: tick, end: tick + seconds)
    }
}

struct MetricsSlot: Codable, Equatable {
    let start: Int64
    let end: Int64
    var date: Date { Date(timeIntervalSince1970: Double(start)) }
    var next: Date { Date(timeIntervalSince1970: Double(end)) }
    func contains(_ date: Date) -> Bool { date >= self.date && date < next }
}

enum MetricsSchedulerFailure: LocalizedError {
    case storage
    case lock
    case missingCLI
    case notStarted
    case http(Int)
    case ambiguous
    case invalidResponse
    case agent(String)
    var errorDescription: String? {
        switch self {
        case .storage: "无法读写后台采集状态，已停止采集。"
        case .lock: "无法取得后台采集锁，已停止采集。"
        case .missingCLI: "未找到 GitHub CLI（gh）。"
        case .notStarted: "无法启动 GitHub CLI。"
        case .http(let code): "GitHub HTTP \(code)。"
        case .ambiguous: "GitHub 请求未确认（网络、超时或 CLI 错误）。"
        case .invalidResponse: "GitHub 返回无法确认的运行记录。"
        case .agent(let message): message
        }
    }
    // An explicit rejection from GitHub, or local failure before spawning the POST.
    // Network/5xx/408/unknown errors must never be retried as another POST in the same slot.
    var definitelyRejected: Bool {
        switch self {
        case .missingCLI, .notStarted: true
        case .http(let status): [400, 401, 403, 404, 405, 409, 422, 429].contains(status)
        default: false
        }
    }
}

// The same gh auth and endpoint used by the original desktop app. Never print stderr,
// command environment or auth data. All calls are bounded, noninteractive.
struct MetricsSchedulerCLI {
    var executable: URL? = ["/opt/homebrew/bin/gh", "/usr/local/bin/gh"]
        .first(where: { FileManager.default.isExecutableFile(atPath: $0) }).map { URL(fileURLWithPath: $0) }
    var timeout: TimeInterval = 30

    func api(_ arguments: [String]) throws -> Data {
        guard let executable else { throw MetricsSchedulerFailure.missingCLI }
        let p = Process(), out = Pipe(), err = Pipe()
        p.executableURL = executable
        p.arguments = ["api", "--hostname", "github.com"] + arguments
        var environment = ProcessInfo.processInfo.environment
        environment["GH_PROMPT_DISABLED"] = "1"
        p.environment = environment
        p.standardInput = FileHandle.nullDevice
        p.standardOutput = out
        p.standardError = err
        do { try p.run() } catch { throw MetricsSchedulerFailure.notStarted }

        final class Buffers: @unchecked Sendable {
            var out = Data(), err = Data()
        }
        let buffers = Buffers(), readers = DispatchGroup()
        readers.enter()
        DispatchQueue.global(qos: .utility).async {
            buffers.out = out.fileHandleForReading.readDataToEndOfFile()
            readers.leave()
        }
        readers.enter()
        DispatchQueue.global(qos: .utility).async {
            buffers.err = err.fileHandleForReading.readDataToEndOfFile()
            readers.leave()
        }
        let deadline = DispatchWorkItem {
            if p.isRunning { p.terminate() }
        }
        let kill = DispatchWorkItem {
            if p.isRunning { Darwin.kill(p.processIdentifier, SIGKILL) }
        }
        DispatchQueue.global(qos: .utility).asyncAfter(deadline: .now() + timeout, execute: deadline)
        DispatchQueue.global(qos: .utility).asyncAfter(deadline: .now() + timeout + 2, execute: kill)
        p.waitUntilExit()
        deadline.cancel(); kill.cancel()
        guard readers.wait(timeout: .now() + 3) == .success else { throw MetricsSchedulerFailure.ambiguous }
        guard p.terminationStatus == 0 else {
            if p.terminationReason != .exit { throw MetricsSchedulerFailure.ambiguous }
            let message = String(decoding: buffers.err, as: UTF8.self)
            if let match = message.firstMatch(of: #/HTTP ([1-5][0-9]{2})/#), let status = Int(match.1) {
                throw MetricsSchedulerFailure.http(status)
            }
            throw MetricsSchedulerFailure.ambiguous
        }
        return buffers.out
    }
}

struct MetricsSchedulerRemote {
    let cli: MetricsSchedulerCLI
    static let endpoint = "repos/CHNragdoll/anki-pipeline/actions/workflows/project-metrics.yml"

    struct Run: Decodable {
        let id: Int64
        let created_at: Date
        let event: String
        let head_branch: String
    }
    private struct Page: Decodable { let workflow_runs: [Run] }
    private struct Accepted: Decodable { let workflow_run_id: Int64 }

    func lookup(_ slot: MetricsSlot) throws -> Run? {
        var query = URLComponents()
        query.queryItems = [
            .init(name: "event", value: "workflow_dispatch"),
            .init(name: "branch", value: "main"),
            .init(name: "per_page", value: "1"),
            .init(name: "created", value: ">=\(slot.date.ISO8601Format())"),
        ]
        let data = try cli.api([Self.endpoint + "/runs?" + query.percentEncodedQuery!])
        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .iso8601
        guard let page = try? decoder.decode(Page.self, from: data) else { throw MetricsSchedulerFailure.invalidResponse }
        guard let run = page.workflow_runs.first else { return nil }
        guard run.id > 0, run.event == "workflow_dispatch", run.head_branch == "main", slot.contains(run.created_at)
        else { throw MetricsSchedulerFailure.invalidResponse }
        return run
    }

    // One POST only. A success without ID is accepted, never grounds for another POST.
    func post() throws -> Int64? {
        let data = try cli.api(["--method", "POST", Self.endpoint + "/dispatches",
                                "--raw-field", "ref=main", "--field", "return_run_details=true"])
        return (try? JSONDecoder().decode(Accepted.self, from: data)).flatMap {
            $0.workflow_run_id > 0 ? $0.workflow_run_id : nil
        }
    }
}

struct MetricsSchedulerSettings: Codable, Equatable {
    var mode: MetricsCollectionMode
    var lastEnabledMode: MetricsCollectionMode
    var legacyCoveredThrough: Date?
}

struct MetricsSchedulerAttempt: Codable {
    enum Phase: String, Codable { case pending, accepted, observed, rejected, uncertain }
    var at: Date
    let originalSlot: MetricsSlot
    var phase: Phase
    var runID: Int64?
    var detail: String
}

struct MetricsSchedulerState: Codable {
    struct Entry: Codable, Identifiable {
        var id = UUID()
        var at: Date
        let message: String
    }
    var attempts: [MetricsSchedulerAttempt] = []
    var events: [Entry] = []
    var lastCheck: Date?
    var lastCheckMode: MetricsCollectionMode?
    mutating func log(_ at: Date, _ message: String) {
        // A bounded, shared log under the same interprocess lock, not UserDefaults.
        if events.first?.message != message || events.first.map({ at.timeIntervalSince($0.at) >= 300 }) != false {
            events.insert(.init(at: at, message: message), at: 0)
            events = Array(events.prefix(250))
        }
    }
}

struct MetricsSchedulerStatus {
    let settings: MetricsSchedulerSettings
    let state: MetricsSchedulerState
    var latestRunID: Int64? {
        state.attempts.filter { $0.runID != nil && ($0.phase == .accepted || $0.phase == .observed) }
            .max(by: { $0.at < $1.at })?.runID
    }

    // An old hour marker has no submission minute. Before its latter half is
    // reconciled, the next half-hour is a check boundary, not a guaranteed POST.
    func legacyHalfHourProtection(at date: Date) -> Date? {
        guard settings.mode == .halfHourly, let covered = settings.legacyCoveredThrough,
              date < covered else { return nil }
        let hour = MetricsCollectionMode.hourly.slot(at: date)
        guard hour.next == covered else { return nil }
        let half = MetricsCollectionMode.halfHourly.slot(at: date)
        if half.next == covered,
           state.attempts.contains(where: { half.contains($0.at) && [.accepted, .observed].contains($0.phase) }) {
            return nil
        }
        return covered
    }
}

struct MetricsSchedulerOutcome {
    let runID: Int64?
    let message: String
}

struct MetricsScheduler {
    static let label = "local.anki-pipeline.star-roster.metrics-scheduler"
    static let root = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent("Library/Application Support/Star Roster/MetricsScheduler", isDirectory: true)
    let root: URL
    var remote: MetricsSchedulerRemote
    var now: () -> Date = { .now }

    init(root: URL = Self.root, cli: MetricsSchedulerCLI = .init(), now: @escaping () -> Date = { .now }) {
        self.root = root
        self.remote = .init(cli: cli)
        self.now = now
    }

    private var settingsURL: URL { root.appendingPathComponent("settings.json") }
    private var stateURL: URL { root.appendingPathComponent("state.json") }
    private func prepare() throws {
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true,
                                                attributes: [.posixPermissions: 0o700])
    }
    private func locked<T>(_ name: String, _ body: () throws -> T) throws -> T {
        try prepare()
        let path = root.appendingPathComponent(name).path
        let fd = Darwin.open(path, O_CREAT | O_RDWR | O_CLOEXEC | O_NOFOLLOW, mode_t(0o600))
        guard fd >= 0 else { throw MetricsSchedulerFailure.lock }
        defer { Darwin.close(fd) }
        guard flock(fd, LOCK_EX) == 0 else { throw MetricsSchedulerFailure.lock }
        defer { flock(fd, LOCK_UN) }
        return try body()
    }
    private func load<T: Decodable>(_ url: URL, as: T.Type = T.self) throws -> T? {
        if !FileManager.default.fileExists(atPath: url.path) { return nil }
        do { return try JSONDecoder().decode(T.self, from: Data(contentsOf: url)) }
        catch { throw MetricsSchedulerFailure.storage } // A corrupt state is not an empty slate.
    }
    private func save<T: Encodable>(_ value: T, _ url: URL) throws {
        do {
            let encoder = JSONEncoder()
            encoder.outputFormatting = [.sortedKeys]
            try encoder.encode(value).write(to: url, options: .atomic)
            try FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: url.path)
            // The pending marker is persisted before spawning gh; fsync the file and its directory.
            let fd = Darwin.open(url.path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW)
            guard fd >= 0 else { throw MetricsSchedulerFailure.storage }
            defer { Darwin.close(fd) }
            guard fsync(fd) == 0 else { throw MetricsSchedulerFailure.storage }
            let dir = Darwin.open(root.path, O_RDONLY | O_CLOEXEC)
            if dir >= 0 { _ = fsync(dir); Darwin.close(dir) }
        } catch { throw MetricsSchedulerFailure.storage }
    }
    private func readSettings() throws -> MetricsSchedulerSettings? { try load(settingsURL) }

    // Keep configure/settings changes and launchd registration in a single cross-process
    // lifecycle transaction. Tick never acquires this lock, so a long lookup does not
    // prevent disabling future dispatches. Lock order: lifecycle -> settings, or
    // dispatch -> settings, never settings -> dispatch/lifecycle.
    func configuration<T>(_ body: () throws -> T) throws -> T {
        try locked("lifecycle.lock", body)
    }
    func initialize(legacyEnabled: Bool, legacyHour: Date?) throws -> MetricsSchedulerSettings {
        try locked("settings.lock") {
            if let existing = try readSettings() { return existing }
            let mode: MetricsCollectionMode = legacyEnabled ? .hourly : .off
            let old = legacyHour.map { MetricsCollectionMode.hourly.slot(at: $0).next }
            let settings = MetricsSchedulerSettings(mode: mode, lastEnabledMode: .hourly, legacyCoveredThrough: old)
            try save(settings, settingsURL)
            return settings
        }
    }
    func setMode(_ mode: MetricsCollectionMode) throws -> MetricsSchedulerSettings {
        try locked("settings.lock") {
            guard var settings = try readSettings() else { throw MetricsSchedulerFailure.storage }
            settings.mode = mode
            if mode != .off { settings.lastEnabledMode = mode }
            try save(settings, settingsURL)
            return settings
        }
    }
    func status() throws -> MetricsSchedulerStatus? {
        // Atomic state-file replacement makes read-only snapshots safe without blocking a network request.
        guard let settings = try readSettings() else { return nil }
        return .init(settings: settings, state: try load(stateURL) ?? .init())
    }

    // Both the app's manual button and launchd use this ONE interprocess critical section.
    // Off/mode changes may run during a lookup; recheck settings/clock under settings.lock
    // before any POST. The configuration lock covers actual submit, so an off confirmation
    // only returns after an already-in-flight submit has reached a durable outcome.
    func tick(manual: Bool = false) throws -> MetricsSchedulerOutcome {
        try locked("dispatch.lock") {
            guard let initial = try readSettings() else { return .init(runID: nil, message: "采集尚未配置。") }
            guard manual || initial.mode != .off else { return .init(runID: nil, message: "后台自动采集已关闭。") }
            let mode = initial.mode == .off ? initial.lastEnabledMode : initial.mode
            let at = now(), slot = mode.slot(at: at)
            var state: MetricsSchedulerState = try load(stateURL) ?? .init()
            // Retain bounded, recent actual attempt identities. Never invent historical runs.
            state.attempts = state.attempts.filter { at.timeIntervalSince($0.at) < 7 * 86400 }.suffix(2048).map { $0 }
            if !manual {
                if let prior = state.lastCheck, state.lastCheckMode == mode,
                   prior < slot.date, mode.slot(at: prior).end < slot.start {
                    let skipped = (slot.start - mode.slot(at: prior).end) / mode.seconds
                    state.log(at, "发现 \(skipped) 个过去时间槽未执行本地检查；不回填历史，只核对当前槽。")
                }
                if let last = state.lastCheck, state.lastCheckMode == mode,
                   mode.slot(at: last) != slot {
                    let previousSlot = mode.slot(at: last)
                    if !state.attempts.contains(where: { previousSlot.contains($0.at) && [.accepted, .observed].contains($0.phase) }) {
                        state.log(at, "上一时间槽未确认本地采集；未伪造采集记录，GitHub 定时采集另计。")
                    }
                }
                state.lastCheck = at; state.lastCheckMode = mode
            }
            func result(_ message: String, id: Int64? = nil, log: Bool = true) throws -> MetricsSchedulerOutcome {
                if log { state.log(now(), message) }
                try save(state, stateURL)
                return .init(runID: id, message: message)
            }
            let index = state.attempts.indices.reversed().first { slot.contains(state.attempts[$0].at) && state.attempts[$0].phase != .rejected }
            if let i = index, let id = state.attempts[i].runID {
                return try result("当前北京时间槽已有运行 ID \(id)。", id: id, log: manual)
            }
            // Reconcile accepted-without-ID, pending (including a killed helper) and unknown POST.
            // A successful but empty list never justifies another same-slot POST in those cases.
            let found: MetricsSchedulerRemote.Run?
            do { found = try remote.lookup(slot) }
            catch {
                return try result("核对当前槽失败：\(error.localizedDescription)等待下次检查，不发送请求。")
            }
            guard slot.contains(now()) else { return try result("核对期间已跨入新时间槽；不补发旧槽。") }
            if let found {
                if let i = index {
                    state.attempts[i].phase = .observed
                    state.attempts[i].runID = found.id
                    state.attempts[i].detail = "GitHub 运行记录核对成功。"
                } else {
                    state.attempts.append(.init(at: found.created_at, originalSlot: slot, phase: .observed, runID: found.id, detail: "GitHub 已有当前槽手动运行。"))
                }
                return try result("当前槽已核对运行 ID \(found.id)。", id: found.id)
            }
            if let i = index {
                let phase = state.attempts[i].phase
                return try result(phase == .accepted
                    ? "GitHub 已接受当前槽请求，等待运行编号出现；不会重复提交。"
                    : "当前槽此前提交结果未确认；只核对、不重发。")
            }
            if let covered = initial.legacyCoveredThrough, at < covered, slot.date < covered {
                // The old marker covers an hour, not a particular submission minute. Never infer
                // that its run was at :00. Only the exact latter half of that migrated hour can
                // be released by fresh authoritative GitHub history. First-half/hourly, clocks
                // that move backwards, absent/failed lookup, and unknown POST remain protected.
                let legacyHour = MetricsCollectionMode.hourly.slot(at: at)
                guard mode == .halfHourly, legacyHour.next == covered,
                      slot.next == covered, slot.start == legacyHour.start + 1800 else {
                    return try result("旧版已标记本小时提交，运行时间尚未核实；避免重复采集。")
                }
                // The current half-slot lookup above succeeded and was empty. Re-read the
                // latest workflow_dispatch for the full legacy hour (filter and actual
                // created_at are enforced by lookup). This also catches a current-half
                // run that became visible between the two GETs.
                let latest: MetricsSchedulerRemote.Run?
                do { latest = try remote.lookup(legacyHour) }
                catch {
                    return try result("核对旧版整小时运行时间失败：\(error.localizedDescription)保持迁移保护，不发送请求。")
                }
                guard slot.contains(now()) else {
                    return try result("核对旧版运行期间已跨入新时间槽；不补发旧槽。")
                }
                guard let latest else {
                    return try result("旧版整小时最新运行仍未确认；当前半槽保持迁移保护，不重复提交。")
                }
                if slot.contains(latest.created_at) {
                    state.attempts.append(.init(at: latest.created_at, originalSlot: slot, phase: .observed,
                                                runID: latest.id, detail: "整小时复核发现当前半槽已有 GitHub 手动运行。"))
                    return try result("旧版整小时复核确认当前半槽已有运行 ID \(latest.id)。", id: latest.id)
                }
                guard latest.created_at < slot.date, legacyHour.contains(latest.created_at) else {
                    return try result("旧版运行实际时间与当前半槽无法确认；保持迁移保护，不发送请求。")
                }
                if !state.attempts.contains(where: { $0.runID == latest.id }) {
                    state.attempts.append(.init(at: latest.created_at, originalSlot: legacyHour, phase: .observed,
                                                runID: latest.id, detail: "GitHub 旧版运行实际创建在前半槽。"))
                }
                state.log(now(), "旧版整小时最新 GitHub 运行 ID \(latest.id) 确在前半槽；当前后半槽为空，允许独立采集。")
                // Retain the legacy marker. Any further call must still pass the shared
                // pending/accepted gate, and the settings/clock re-check immediately below.
            }
            if let lastRejected = state.attempts.last(where: { slot.contains($0.at) && $0.phase == .rejected }),
               now().timeIntervalSince(lastRejected.at) < 60 {
                return try result("上次请求明确未提交，等待一分钟后再核对重试。", log: false)
            }
            return try locked("settings.lock") {
                guard let current = try readSettings(), manual || current.mode != .off,
                      (current.mode == .off ? current.lastEnabledMode : current.mode) == mode,
                      current.legacyCoveredThrough == initial.legacyCoveredThrough,
                      slot.contains(now()) else {
                    return try result("采集模式或时间槽已变化；没有发出请求。")
                }
                let started = now()
                state.attempts.append(.init(at: started, originalSlot: slot, phase: .pending, detail: "已持久化提交意图。"))
                let i = state.attempts.count - 1
                state.log(started, "开始\(manual ? "手动" : "后台")采集（北京时间槽 \(slot.date.ISO8601Format()) UTC）。")
                try save(state, stateURL) // Crash after this line => pending, never blind retry.
                do {
                    let id = try remote.post()
                    state.attempts[i].phase = .accepted
                    state.attempts[i].runID = id
                    state.attempts[i].detail = "GitHub 已接受。"
                    return try result(id.map { "GitHub 已接受采集，运行 ID \($0)。" } ?? "GitHub 已接受采集，等待运行编号。", id: id)
                } catch {
                    let rejected = (error as? MetricsSchedulerFailure)?.definitelyRejected == true
                    state.attempts[i].phase = rejected ? .rejected : .uncertain
                    state.attempts[i].detail = error.localizedDescription
                    return try result(rejected
                        ? "GitHub 明确未提交：\(error.localizedDescription)本槽稍后核对并重试。"
                        : "提交结果未知：\(error.localizedDescription)本槽只核对，绝不盲目重发。")
                }
            }
        }
    }
}
