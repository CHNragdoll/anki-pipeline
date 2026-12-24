import Foundation
import SwiftUI
import AppKit
import Darwin

// Diagnostic entrypoints are deliberately separate from StarApp.main(): they do
// not initialize preferences, roster, background scheduler, web UI, or fetch.
@MainActor
enum GitWorktreeDiagnostics {
    struct Fixture: Decodable {
        let repository: String
        let dataless: [String]?
        let statusFailure: String?
    }
    static func fixture(_ raw: String, render: Bool) throws {
        let scratch = URL(fileURLWithPath: raw, isDirectory: true).resolvingSymlinksInPath()
        let temp = URL(fileURLWithPath: NSTemporaryDirectory(), isDirectory: true).resolvingSymlinksInPath()
        let prefix = temp.path.hasSuffix("/") ? temp.path : temp.path + "/"
        guard scratch.path.hasPrefix(prefix),
              (try? String(contentsOf: scratch.appendingPathComponent(".star-git-worktree-fixture"), encoding: .utf8)) == "no-live-services\n"
        else { throw GitWorktreeProbe.Failure(reason: "不是隔离 Git 测试目录") }
        let configuration = try JSONDecoder().decode(Fixture.self, from: Data(contentsOf: scratch.appendingPathComponent("fixture.json")))
        let repository = scratch.appendingPathComponent(configuration.repository, isDirectory: true).resolvingSymlinksInPath()
        let scratchPrefix = scratch.path.hasSuffix("/") ? scratch.path : scratch.path + "/"
        guard repository.path.hasPrefix(scratchPrefix) else { throw GitWorktreeProbe.Failure(reason: "测试仓库超出独立目录") }
        // A linked fixture worktree is allowed only if both its gitdir and
        // common directory are also physically inside the same scratch.
        func localPointer(_ p: URL) throws -> String {
            var b = stat()
            guard lstat(p.path, &b) == 0, b.st_flags & UInt32(SF_DATALESS) == 0,
                  b.st_mode & S_IFMT == S_IFREG, b.st_size > 0 && b.st_size < 8192
            else { throw GitWorktreeProbe.Failure(reason: "测试 Git 指针不可安全核查") }
            return try String(contentsOf: p, encoding: .utf8).trimmingCharacters(in: .newlines)
        }
        let marker = repository.appendingPathComponent(".git")
        var markerStat = stat()
        guard lstat(marker.path, &markerStat) == 0, markerStat.st_flags & UInt32(SF_DATALESS) == 0
        else { throw GitWorktreeProbe.Failure(reason: "测试 Git 目录不可安全核查") }
        if markerStat.st_mode & S_IFMT == S_IFREG {
            let raw = try localPointer(marker)
            guard raw.hasPrefix("gitdir: ") else { throw GitWorktreeProbe.Failure(reason: "测试 Git 指针格式无效") }
            func resolve(_ path: String, under start: URL) -> URL {
                (path.hasPrefix("/") ? URL(fileURLWithPath: path, isDirectory: true) : start.appendingPathComponent(path, isDirectory: true))
                    .resolvingSymlinksInPath().standardizedFileURL
            }
            let gitdir = resolve(String(raw.dropFirst(8)), under: repository)
            guard gitdir.path.hasPrefix(scratchPrefix) else { throw GitWorktreeProbe.Failure(reason: "测试 Git 目录超出独立目录") }
            let common = gitdir.appendingPathComponent("commondir")
            if FileManager.default.fileExists(atPath: common.path) {
                let path = resolve(try localPointer(common), under: gitdir)
                guard path.path.hasPrefix(scratchPrefix) else { throw GitWorktreeProbe.Failure(reason: "测试 Git 公共目录超出独立目录") }
            }
        } else if markerStat.st_mode & S_IFMT != S_IFDIR {
            throw GitWorktreeProbe.Failure(reason: "测试 Git 目录不是物化目录")
        }
        var probe = GitWorktreeProbe(root: repository), commands: [[String]] = []
        probe.simulatedDataless = Set(configuration.dataless ?? [])
        probe.simulatedStatusFailure = configuration.statusFailure
        probe.trace = { commands.append($0) }
        let result = try probe.run()
        if render {
            let app = NSApplication.shared; app.setActivationPolicy(.prohibited)
            let content = VStack(alignment: .leading, spacing: 12) {
                Text("Git 记录 · 工作区隔离验收").font(.title2.bold())
                GitWorktreeSummaryContent(tree: result)
                Text(result.partial?.explanation ?? "已完成真实 Git 工作区检查。")
                    .font(.caption).foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }.padding(24).frame(width: 780, height: 180, alignment: .topLeading)
                .background(Color(nsColor: .windowBackgroundColor))
            let host = NSHostingView(rootView: content)
            host.frame = CGRect(x: 0, y: 0, width: 780, height: 180)
            let window = NSWindow(contentRect: host.frame, styleMask: [.borderless], backing: .buffered, defer: false)
            window.contentView = host
            host.needsLayout = true; host.layoutSubtreeIfNeeded(); host.displayIfNeeded()
            guard let bitmap = host.bitmapImageRepForCachingDisplay(in: host.bounds) else { throw GitWorktreeProbe.Failure(reason: "隔离视图未渲染") }
            host.cacheDisplay(in: host.bounds, to: bitmap)
            guard let png = bitmap.representation(using: .png, properties: [:]) else { throw GitWorktreeProbe.Failure(reason: "隔离截图失败") }
            try png.write(to: scratch.appendingPathComponent("worktree-status.png"), options: .atomic)
            window.close()
        }
        printJSON(result, commands: commands, includePaths: true, fixture: true)
    }

    static func audit(_ raw: String) throws {
        // The caller explicitly selects this exact repository; read-only output
        // omits filenames, remotes, and file contents.
        var probe = GitWorktreeProbe(root: URL(fileURLWithPath: raw, isDirectory: true)), commands: [[String]] = []
        probe.trace = { commands.append($0) }
        let result = try probe.run(forceMetadataOnly: true)
        printJSON(result, commands: commands, includePaths: false, fixture: false)
    }

    static func printJSON(_ tree: GitWorktree, commands: [[String]], includePaths: Bool, fixture: Bool) {
        var result: [String: Any] = [
            "fixture": fixture, "repositoryPath": tree.repositoryPath, "branch": tree.branch,
            "complete": tree.partial == nil, "summary": tree.summary,
            "staged": tree.staged, "unstagedConfirmed": tree.unstaged, "metadataCandidates": tree.metadata,
            "untracked": tree.partial == nil ? tree.untracked as Any : NSNull(),
            "commands": commands, "partialMetadataOnly": tree.partial.map { !$0.fullStatusAttempted } ?? false,
            "explicitlyNoOptionalIndexLocks": true,
        ]
        if let q = tree.partial {
            result["partial"] = ["tracked": q.tracked, "physical": q.physical, "cloud": q.cloud, "unavailable": q.unavailable,
                                 "stagedKnown": q.stagedKnown, "reason": q.reason, "explanation": q.explanation,
                                 "ignoreAndUntrackedChecked": q.ignoreAndUntrackedChecked, "fullStatusAttempted": q.fullStatusAttempted] as [String: Any]
        }
        if includePaths {
            result["files"] = Dictionary(uniqueKeysWithValues: tree.groups.map { group in
                (group.rawValue, (tree.files[group] ?? []).map { file in
                    ["path": file.path, "oldPath": file.oldPath ?? "", "status": file.status]
                })
            })
        }
        if let data = try? JSONSerialization.data(withJSONObject: result, options: [.sortedKeys]) {
            print(String(decoding: data, as: UTF8.self))
        }
    }
}
