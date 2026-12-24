import Foundation
import Darwin

// The partial path never opens working-tree file bodies or invokes worktree diff/status.
// Only ls-files (index), ls-tree (committed tree), and lstat metadata are used.
struct GitWorktreeProbe {
    struct Failure: Error { let reason: String; var exit: Int32? = nil }
    struct Record {
        let path: String
        let mode: String
        let oid: String
        let stage: Int
        let mtimeSeconds: Int64
        let mtimeNanos: Int64
        let size: UInt32
        let flags: UInt32
        var skip: Bool { flags & 0x40000000 != 0 }
        var assumeValid: Bool { flags & 0x8000 != 0 }
        var intent: Bool { flags & 0x20000000 != 0 }
        var gitlink: Bool { mode == "160000" }
    }
    struct TreeEntry: Equatable, Hashable { let mode: String; let oid: String }
    enum ProbeResult {
        case present(stat)
        case missing
        case cloud
        case unavailable
    }
    struct Scan {
        var entries: [Record]
        var processed = 0
        var physical = 0
        var cloud = 0
        var unavailable = 0
        var candidates: [GitChangedFile] = []
        var knownChanges: [GitChangedFile] = []
        var unsafeIgnore = false
        var scanIncomplete = false
    }

    let root: URL
    let limit: TimeInterval
    // Implemented only in the explicit scratch-fixture route. Production always
    // uses real Darwin lstat / SF_DATALESS.
    var simulatedDataless: Set<String> = []
    var simulatedStatusFailure: String? = nil
    var trace: (([String]) -> Void)? = nil

    private let rootPath: String
    private let cloudFlag = UInt32(SF_DATALESS)
    private var now: TimeInterval { ProcessInfo.processInfo.systemUptime }

    init(root: URL, limit: TimeInterval = 8) {
        self.root = root.standardizedFileURL
        self.rootPath = root.standardizedFileURL.resolvingSymlinksInPath().path
        self.limit = limit
    }

    private func rawStat(_ path: String, relative: String? = nil) -> ProbeResult {
        var b = stat()
        if lstat(path, &b) != 0 {
            return errno == ENOENT || errno == ENOTDIR ? .missing : .unavailable
        }
        let simulationPath = relative ?? (path.hasPrefix(rootPath + "/") ? String(path.dropFirst(rootPath.count + 1)) : nil)
        if b.st_flags & cloudFlag != 0 || simulationPath.map({simulatedDataless.contains($0)}) == true {
            return .cloud
        }
        return .present(b)
    }
    private func isDirectory(_ b: stat) -> Bool { b.st_mode & S_IFMT == S_IFDIR }
    private func isRegular(_ b: stat) -> Bool { b.st_mode & S_IFMT == S_IFREG }
    private func isSymlink(_ b: stat) -> Bool { b.st_mode & S_IFMT == S_IFLNK }
    private func safeParts(_ p: String) -> [String]? {
        let parts = p.split(separator: "/", omittingEmptySubsequences: false).map(String.init)
        guard !parts.isEmpty, !parts.contains(where: { $0.isEmpty || $0 == "." || $0 == ".." || $0 == ".git" }),
              !p.utf8.contains(0) else { return nil }
        return parts
    }

    // No path component is followed through a symlink or cloud directory. A
    // missing ordinary ancestor proves its descendant is missing; inaccessible
    // or dataless ancestors do NOT prove a deletion.
    private func inspectPath(_ p: String, cache: inout [String: ProbeResult]) -> ProbeResult {
        guard let parts = safeParts(p) else { return .unavailable }
        var relative = ""
        for (i, component) in parts.enumerated() {
            relative = relative.isEmpty ? component : relative + "/" + component
            let result: ProbeResult
            if let known = cache[relative] { result = known }
            else {
                result = rawStat(rootPath + "/" + relative, relative: relative)
                cache[relative] = result
            }
            if i == parts.count - 1 { return result }
            switch result {
            case .present(let b):
                if isSymlink(b) { return .unavailable }
                if !isDirectory(b) { return .missing }
            case .cloud: return .cloud
            case .missing: return .missing
            case .unavailable: return .unavailable
            }
        }
        return .unavailable
    }

    private func remaining(_ deadline: TimeInterval) throws -> TimeInterval {
        let left = deadline - now
        guard left > 0.04 else { throw Failure(reason: "工作区检查超时") }
        return left
    }

    // This runner never permits optional Git index writes or lazy fetching.
    // Index-only commands discard global/system config (they do not use ignore
    // rules). Full status keeps the established ignore config after preflight.
    private func git(_ args: [String], deadline: TimeInterval, indexOnly: Bool = true) throws -> Data {
        if args.first == "status", let simulatedStatusFailure {
            trace?(args)
            throw Failure(reason: simulatedStatusFailure == "timeout" ? "工作区检查超时" : "全量 Git 状态读取失败")
        }
        let seconds = try remaining(deadline)
        trace?(args)
        let process = Process(), pipe = Pipe()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/git")
        process.arguments = ["--no-optional-locks", "-C", rootPath, "-c", "protocol.allow=never",
                             "-c", "core.fsmonitor=false", "-c", "core.untrackedCache=false",
                             "-c", "diff.autoRefreshIndex=false", "-c", "submodule.recurse=false"] + args
        var env = ProcessInfo.processInfo.environment
        for key in ["GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS"] {
            env.removeValue(forKey: key)
        }
        env["GIT_OPTIONAL_LOCKS"] = "0"; env["GIT_NO_LAZY_FETCH"] = "1"
        env["GIT_NO_REPLACE_OBJECTS"] = "1"; env["GIT_TERMINAL_PROMPT"] = "0"
        if indexOnly { env["GIT_CONFIG_NOSYSTEM"] = "1"; env["GIT_CONFIG_GLOBAL"] = "/dev/null" }
        process.environment = env
        process.standardInput = FileHandle.nullDevice
        process.standardOutput = pipe
        process.standardError = FileHandle.nullDevice
        final class Capture: @unchecked Sendable { var data = Data() }
        let capture = Capture(), done = DispatchGroup()
        do { try process.run() } catch { throw Failure(reason: "Git 无法启动") }
        done.enter()
        DispatchQueue.global(qos: .utility).async {
            capture.data = pipe.fileHandleForReading.readDataToEndOfFile()
            done.leave()
        }
        let stop = DispatchWorkItem { if process.isRunning { process.terminate() } }
        let kill = DispatchWorkItem { if process.isRunning { Darwin.kill(process.processIdentifier, SIGKILL) } }
        DispatchQueue.global(qos: .utility).asyncAfter(deadline: .now() + seconds, execute: stop)
        DispatchQueue.global(qos: .utility).asyncAfter(deadline: .now() + seconds + 0.2, execute: kill)
        process.waitUntilExit(); stop.cancel(); kill.cancel()
        guard done.wait(timeout: .now() + 0.3) == .success else { throw Failure(reason: "工作区检查超时") }
        if process.terminationReason == .uncaughtSignal || now >= deadline {
            throw Failure(reason: "工作区检查超时")
        }
        guard process.terminationStatus == 0 else { throw Failure(reason: "Git 只读查询失败", exit: process.terminationStatus) }
        return capture.data
    }

    private func text(_ args: [String], deadline: TimeInterval, indexOnly: Bool = true) throws -> String {
        guard let string = String(data: try git(args, deadline: deadline, indexOnly: indexOnly), encoding: .utf8)
        else { throw Failure(reason: "Git 元数据编码无法核查") }
        return string.trimmingCharacters(in: .newlines)
    }

    // Verify the exact selected repository; never fall back to a parent or a
    // different checkout. For linked worktrees, only a local .git pointer and
    // local commondir text are read, not any source.
    private func localGitDirectories(_ deadline: TimeInterval) throws -> (git: URL, common: URL) {
        _ = try remaining(deadline)
        let marker = URL(fileURLWithPath: rootPath).appendingPathComponent(".git")
        func localDirectory(_ url: URL) throws -> URL {
            switch rawStat(url.path) {
            case .present(let b) where isDirectory(b) && !isSymlink(b):
                return url.standardizedFileURL
            default: throw Failure(reason: "Git 目录未物化或不可核查")
            }
        }
        func localPointer(_ file: URL) throws -> String {
            guard case .present(let b) = rawStat(file.path), isRegular(b), b.st_size > 0 && b.st_size < 8192
            else { throw Failure(reason: "Git 指针未物化或不可核查") }
            return try String(contentsOf: file, encoding: .utf8).trimmingCharacters(in: .newlines)
        }
        func resolvedDirectory(_ path: String, under base: URL) -> URL {
            path.hasPrefix("/") ? URL(fileURLWithPath: path, isDirectory: true).standardizedFileURL
                : base.appendingPathComponent(path, isDirectory: true).standardizedFileURL
        }
        let directory: URL
        switch rawStat(marker.path) {
        case .present(let b) where isDirectory(b):
            directory = try localDirectory(marker)
        case .present(let b) where isRegular(b):
            let line = try localPointer(marker)
            guard line.hasPrefix("gitdir: ") else { throw Failure(reason: "不是有效的 Git 工作树") }
            let raw = String(line.dropFirst(8))
            directory = try localDirectory(resolvedDirectory(raw, under: root))
        default: throw Failure(reason: "选中的仓库 .git 未物化或不存在")
        }
        let commonFile = directory.appendingPathComponent("commondir")
        let common: URL
        switch rawStat(commonFile.path) {
        case .missing: common = directory
        case .present:
            let path = try localPointer(commonFile)
            common = try localDirectory(resolvedDirectory(path, under: directory))
        default: throw Failure(reason: "Git 公共目录指针未物化")
        }
        for file in [directory.appendingPathComponent("HEAD"), directory.appendingPathComponent("index"),
                     directory.appendingPathComponent("config.worktree"), common.appendingPathComponent("config"),
                     common.appendingPathComponent("packed-refs")] {
            switch rawStat(file.path) {
            case .present(let b) where isRegular(b): break
            case .missing: break
            default: throw Failure(reason: "Git 索引或配置未物化，未读取")
            }
        }
        // Split indices may be needed even for ls-files.
        for d in [directory, common] {
            _ = try remaining(deadline)
            for name in try FileManager.default.contentsOfDirectory(atPath: d.path) where name.hasPrefix("sharedindex.") {
                guard case .present(let b) = rawStat(d.appendingPathComponent(name).path), isRegular(b)
                else { throw Failure(reason: "Git 分离索引未物化，未读取") }
            }
        }
        return (directory, common)
    }

    private func parseIndex(_ data: Data) throws -> [Record] {
        let b = Array(data)
        var i = 0, result: [Record] = []
        func take(_ end: UInt8) throws -> String {
            guard let j = b[i...].firstIndex(of: end), let s = String(bytes: b[i..<j], encoding: .utf8)
            else { throw Failure(reason: "Git 索引记录不可核查") }
            i = j + 1; return s
        }
        while i < b.count {
            let field = try take(0)
            let f = field.split(separator: "\t", maxSplits: 1, omittingEmptySubsequences: false)
            guard f.count == 2 else { throw Failure(reason: "Git 索引记录格式无效") }
            let h = f[0].split(separator: " ")
            guard h.count == 3, let stage = Int(h[2]), (0...3).contains(stage), safeParts(String(f[1])) != nil
            else { throw Failure(reason: "Git 索引路径不可安全核查") }
            let ct = try take(10), mt = try take(10), di = try take(10), ug = try take(10), sf = try take(10)
            guard ct.hasPrefix("  ctime: "), mt.hasPrefix("  mtime: "), di.hasPrefix("  dev: "),
                  ug.hasPrefix("  uid: "), sf.hasPrefix("  size: ")
            else { throw Failure(reason: "Git 索引调试格式变更，停止核查") }
            let m = mt.dropFirst(9).split(separator: ":"), values = sf.split(whereSeparator: \.isWhitespace)
            guard m.count == 2, let sec = Int64(m[0]), let ns = Int64(m[1]), values.count == 4,
                  values[0] == "size:", values[2] == "flags:",
                  let size = UInt32(values[1]), let flags = UInt32(values[3], radix: 16)
            else { throw Failure(reason: "Git 索引时间或标志无法核查") }
            result.append(.init(path: String(f[1]), mode: String(h[0]), oid: String(h[1]), stage: stage,
                                mtimeSeconds: sec, mtimeNanos: ns, size: size, flags: flags))
        }
        return result
    }

    private func trackedScan(_ entries: [Record], deadline: TimeInterval) -> Scan {
        var scan = Scan(entries: entries)
        var cache: [String: ProbeResult] = [:]
        var parents: Set<String> = [""]
        let unique = Dictionary(grouping: entries, by: \.path)
        for path in unique.keys.sorted() {
            guard now < deadline else { scan.scanIncomplete = true; break }
            scan.processed += 1
            guard let records = unique[path], let item = records.first(where: { $0.stage == 0 }) else {
                scan.unavailable += 1; continue  // unmerged; index still gives exact staged U
            }
            guard let parts = safeParts(path) else { scan.unavailable += 1; continue }
            if parts.count > 1 {
                for n in 1..<parts.count { parents.insert(parts.prefix(n).joined(separator: "/")) }
            }
            let probe = inspectPath(path, cache: &cache)
            switch probe {
            case .cloud: scan.cloud += 1
            case .unavailable: scan.unavailable += 1
            case .missing:
                if item.skip || item.assumeValid || item.gitlink || item.intent {
                    scan.unavailable += 1
                } else {
                    scan.knownChanges.append(.init(path: path, oldPath: nil, status: "D"))
                }
            case .present(let b):
                scan.physical += 1
                if item.skip || item.assumeValid || item.gitlink {
                    scan.unavailable += 1; continue
                }
                if item.intent {
                    scan.knownChanges.append(.init(path: path, oldPath: nil, status: "A"))
                } else if (item.mode == "100644" || item.mode == "100755") && isDirectory(b) {
                    // The index's regular file is definitely absent at this path.
                    scan.knownChanges.append(.init(path: path, oldPath: nil, status: "D"))
                } else if item.mode == "100644" || item.mode == "100755" {
                    if !isRegular(b) || ((b.st_mode & S_IXUSR) != 0) != (item.mode == "100755") ||
                        UInt32(truncatingIfNeeded: b.st_size) != item.size ||
                        Int64(b.st_mtimespec.tv_sec) != item.mtimeSeconds || Int64(b.st_mtimespec.tv_nsec) != item.mtimeNanos {
                        // Size/time/type metadata can change without Git content changing
                        // (filters, touch, provider metadata). Never report it as a real M.
                        scan.candidates.append(.init(path: path, oldPath: nil, status: "?"))
                    }
                } else if item.mode == "120000" {
                    if !isSymlink(b) || UInt32(truncatingIfNeeded: b.st_size) != item.size ||
                        Int64(b.st_mtimespec.tv_sec) != item.mtimeSeconds || Int64(b.st_mtimespec.tv_nsec) != item.mtimeNanos {
                        scan.candidates.append(.init(path: path, oldPath: nil, status: "?"))
                    }
                } else { scan.unavailable += 1 }
            }
        }
        // Even an untracked .gitignore in a tracked directory can be unavailable.
        for parent in parents {
            guard now < deadline else { scan.scanIncomplete = true; break }
            let path = parent.isEmpty ? ".gitignore" : parent + "/.gitignore"
            switch inspectPath(path, cache: &cache) {
            case .cloud, .unavailable: scan.unsafeIgnore = true
            case .present(let b) where !isRegular(b): scan.unsafeIgnore = true
            default: break
            }
        }
        return scan
    }

    // Bounded metadata-only enumeration. Never recurse into symlinks or
    // data-less directories. Untracked placeholders themselves need not be
    // opened; an unavailable .gitignore (or directory) prevents full status.
    private func safeTree(_ start: URL, deadline: TimeInterval, worktree: Bool = false) -> Bool {
        var stack: [URL] = [start]
        while let dir = stack.popLast() {
            guard now < deadline else { return false }
            let rel = worktree ? String(dir.path.dropFirst(rootPath.count)).trimmingCharacters(in: CharacterSet(charactersIn: "/")) : nil
            guard case .present(let b) = rawStat(dir.path, relative: rel), isDirectory(b), !isSymlink(b),
                  let names = try? FileManager.default.contentsOfDirectory(atPath: dir.path)
            else { return false }
            for name in names {
                guard now < deadline else { return false }
                if worktree && name == ".git" {
                    if dir.path == rootPath { continue }
                    return false // nested repository: don't let status open unknown Git metadata
                }
                let p = dir.appendingPathComponent(name)
                let relative = worktree ? String(p.path.dropFirst(rootPath.count + 1)) : nil
                switch rawStat(p.path, relative: relative) {
                case .present(let info):
                    if isDirectory(info) { stack.append(p) }
                    if !worktree && isSymlink(info) { return false }
                    if worktree && name == ".gitignore" && !isRegular(info) { return false }
                case .cloud, .unavailable:
                    // Any unmaterialized untracked file/dir is deliberately conservative.
                    return false
                case .missing: continue
                }
            }
        }
        return true
    }

    private func parseTree(_ data: Data) throws -> [String: TreeEntry] {
        var entries: [String: TreeEntry] = [:]
        for raw in data.split(separator: 0) {
            guard let v = String(data: Data(raw), encoding: .utf8) else { throw Failure(reason: "HEAD 路径编码无法核查") }
            let f = v.split(separator: "\t", maxSplits: 1, omittingEmptySubsequences: false)
            guard f.count == 2, safeParts(String(f[1])) != nil else { throw Failure(reason: "HEAD 路径不可核查") }
            let h = f[0].split(separator: " ")
            guard h.count == 3 else { throw Failure(reason: "HEAD 索引格式无法核查") }
            entries[String(f[1])] = .init(mode: String(h[0]), oid: String(h[2]))
        }
        return entries
    }

    private func stagedChanges(_ all: [Record], head: [String: TreeEntry]) -> [GitChangedFile] {
        let index = Dictionary(grouping: all, by: \.path)
        var result: [GitChangedFile] = [], added: [String: TreeEntry] = [:], deleted: [String: TreeEntry] = [:]
        for path in Set(index.keys).union(head.keys).sorted() {
            if let records = index[path], records.contains(where: { $0.stage != 0 }) {
                result.append(.init(path: path, oldPath: nil, status: "U")); continue
            }
            let item = index[path]?.first
            if item?.intent == true { continue }
            let before = head[path]
            let after = item.map { TreeEntry(mode: $0.mode, oid: $0.oid) }
            switch (before, after) {
            case (nil, let v?): added[path] = v
            case (let v?, nil): deleted[path] = v
            case (let old?, let new?) where old != new:
                result.append(.init(path: path, oldPath: nil, status: old.mode.prefix(2) == new.mode.prefix(2) ? "M" : "T"))
            default: break
            }
        }
        // A unique identical mode+blob ID is an exact 100% rename. Do not
        // guess similarity or read blobs for other add/delete combinations.
        let ak = Dictionary(grouping: added.keys, by: { added[$0]! })
        let dk = Dictionary(grouping: deleted.keys, by: { deleted[$0]! })
        for (key, a) in ak {
            if a.count == 1, let d = dk[key], d.count == 1 {
                result.append(.init(path: a[0], oldPath: d[0], status: "R"))
                added.removeValue(forKey: a[0]); deleted.removeValue(forKey: d[0])
            }
        }
        result += added.keys.map { .init(path: $0, oldPath: nil, status: "A") }
        result += deleted.keys.map { .init(path: $0, oldPath: nil, status: "D") }
        return result.sorted { $0.path < $1.path }
    }

    func safeForDiff(paths: [String]) -> Bool {
        var cache: [String: ProbeResult] = [:]
        for path in paths {
            switch inspectPath(path, cache: &cache) {
            case .cloud, .unavailable: return false
            case .present(let b) where !isRegular(b) && !isSymlink(b): return false
            default: break
            }
        }
        return true
    }

    func run(forceMetadataOnly: Bool = false) throws -> GitWorktree {
        let deadline = now + limit
        let dirs = try localGitDirectories(deadline)
        let objects = dirs.common.appendingPathComponent("objects")
        let refs = dirs.common.appendingPathComponent("refs")
        let alternate = objects.appendingPathComponent("info/alternates")
        // Even symbolic HEAD/ls-files may resolve refs or sparse trees. Verify
        // the local object/ref store BEFORE calling Git; never open evicted packs.
        guard case .missing = rawStat(alternate.path), safeTree(objects, deadline: deadline),
              safeTree(refs, deadline: deadline) else {
            throw Failure(reason: "Git 对象/引用未能安全核查，未读取占位元数据")
        }
        let top = try text(["rev-parse", "--show-toplevel"], deadline: deadline)
        guard URL(fileURLWithPath: top).resolvingSymlinksInPath().standardizedFileURL.path == rootPath
        else { throw Failure(reason: "本地 Git 仓库路径不匹配") }
        let branch: String
        do { branch = try text(["symbolic-ref", "--quiet", "--short", "HEAD"], deadline: deadline) }
        catch let error as Failure where error.exit == 1 {
            branch = try text(["rev-parse", "--abbrev-ref", "HEAD"], deadline: deadline)
        }
        let raw = try git(["ls-files", "--stage", "--debug", "-z"], deadline: deadline)
        let entries = try parseIndex(raw)
        let scan = trackedScan(entries, deadline: deadline)
        let total = Set(entries.map(\.path)).count
        var staged: [GitChangedFile] = []
        var stagedKnown = false
        // Only compare the already-read Git index with the committed tree.
        // On an unborn branch or unreadable tree, staged remains unknown in a
        // partial result; a safe, fully local status can still give truth.
        do {
            staged = try stagedChanges(entries, head: parseTree(git(["ls-tree", "-r", "-z", "--full-tree", "HEAD"], deadline: deadline)))
            stagedKnown = true
        } catch { /* Exact staged state unavailable; never claim zero. */ }
        func partial(_ reason: String, fullStatusAttempted: Bool = false) -> GitWorktree {
            let info = GitWorktreePartial(tracked: total, physical: scan.physical, cloud: scan.cloud,
                unavailable: scan.unavailable + max(0, total - scan.processed), stagedKnown: stagedKnown,
                reason: reason, ignoreAndUntrackedChecked: false, fullStatusAttempted: fullStatusAttempted)
            return .init(branch: branch, files: [.staged: staged, .unstaged: scan.knownChanges,
                                                .metadata: scan.candidates],
                         repositoryPath: rootPath, partial: info)
        }
        if scan.cloud > 0 || scan.unavailable > 0 || scan.unsafeIgnore || scan.scanIncomplete {
            return partial(scan.scanIncomplete ? "元数据检查超时" : "存在云端占位或无法安全核查的路径")
        }
        if forceMetadataOnly { return partial("只读元数据诊断，不读取工作树内容") }
        // Full status is allowed only after the entire metadata-only preflight,
        // including unknown nested ignore files and global exclude sources.
        let home = FileManager.default.homeDirectoryForCurrentUser
        let xdg = ProcessInfo.processInfo.environment["XDG_CONFIG_HOME"].map { URL(fileURLWithPath: $0) }
            ?? home.appendingPathComponent(".config")
        let ignoreSources = [dirs.common.appendingPathComponent("info/exclude"), home.appendingPathComponent(".gitconfig"),
                             xdg.appendingPathComponent("git/config"), xdg.appendingPathComponent("git/ignore")]
        func safeIgnore(_ path: URL) -> Bool {
            switch rawStat(path.path) {
            case .missing: true
            case .present(let b): isRegular(b)
            default: false
            }
        }
        guard ignoreSources.allSatisfy(safeIgnore) else { return partial("忽略规则未物化或不可核查") }
        do {
            let custom = try text(["config", "--path", "--get", "core.excludesFile"], deadline: deadline, indexOnly: false)
            if !custom.isEmpty, !safeIgnore(URL(fileURLWithPath: custom, relativeTo: root).standardizedFileURL) {
                return partial("自定义忽略规则未物化，未扫描")
            }
        } catch let error as Failure where error.exit == 1 {
            // Git config exit 1 means the key is not set.
        } catch { return partial("自定义忽略规则查询失败，未扫描") }
        guard safeTree(URL(fileURLWithPath: rootPath), deadline: deadline, worktree: true) else {
            return partial("工作区/忽略规则的元数据无法在时限内全部核查")
        }
        do {
            let status = try git(["status", "--porcelain=v1", "-z", "--untracked-files=normal"],
                                 deadline: deadline, indexOnly: false)
            return .init(branch: branch, status: status, repositoryPath: rootPath)
        } catch let error as Failure { return partial(error.reason, fullStatusAttempted: true) }
        catch { return partial("全量 Git 状态读取失败", fullStatusAttempted: true) }
    }
}
