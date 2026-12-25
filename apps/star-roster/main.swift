import Darwin
import Foundation
import SwiftUI

if ["--git-worktree-fixture", "--git-worktree-ui-fixture", "--git-worktree-audit"].contains(CommandLine.arguments.dropFirst().first ?? "") {
    guard CommandLine.arguments.count == 3 else { exit(64) }
    do {
        try MainActor.assumeIsolated {
            if CommandLine.arguments[1] == "--git-worktree-audit" {
                try GitWorktreeDiagnostics.audit(CommandLine.arguments[2])
            } else {
                try GitWorktreeDiagnostics.fixture(CommandLine.arguments[2],
                    render: CommandLine.arguments[1] == "--git-worktree-ui-fixture")
            }
        }
        exit(EXIT_SUCCESS)
    } catch let error as GitWorktreeProbe.Failure {
        print(error.reason)
        exit(EXIT_FAILURE)
    } catch {
        print("Git 工作区诊断未完成，不确认干净。")
        exit(EXIT_FAILURE)
    }
} else if CommandLine.arguments.dropFirst().first == "--metrics-ui-fixture" {
    guard CommandLine.arguments.count == 3 else { exit(64) }
    do {
        try MainActor.assumeIsolated { try MetricsSchedulerUIFixture.run(CommandLine.arguments[2]) }
        exit(EXIT_SUCCESS)
    } catch {
        print("Isolated scheduler UI verification failed: \(error.localizedDescription)")
        exit(EXIT_FAILURE)
    }
} else if CommandLine.arguments.dropFirst().first == "--owner-bundle-audit" {
    guard CommandLine.arguments.count == 4 else { exit(64) }
    Task {
        do {
            let pointer = URL(fileURLWithPath: CommandLine.arguments[2])
            let zip = URL(fileURLWithPath: CommandLine.arguments[3])
            let result = try await OwnerMetricsArchive.audit(pointer: pointer, zip: zip)
            print("owner_bundle=verified collected_at=\(result.pointer.collectedAt) three_encrypted_files=valid no_mode_or_cache_change")
            exit(EXIT_SUCCESS)
        } catch {
            print("Owner archive audit failed: \(error.localizedDescription)")
            exit(EXIT_FAILURE)
        }
    }
    dispatchMain()
} else if CommandLine.arguments.dropFirst().first == "--download-source-cache-refresh" {
    guard CommandLine.arguments.count==2 else { exit(64) }
    Task {
        do {
            let result=try await Archive().latestDownloadSources()
            let report=try DownloadSourceReport.verified(result.data)
            let channels=DownloadSourceReport.channelCounts(report.rows)
            let detail=report.requestDetails(),unknown=report.unknownSummary(days:30,release:"",format:"")
            let timed=detail.rows.filter{$0.occurredAt != nil}.reduce(0){$0+$1.requests}
            let pages=detail.rows.filter{$0.page != nil}.reduce(0){$0+$1.requests}
            print("source_report=verified collected_at="+report.collectedAt+" website="+String(channels.website)+" legacy="+String(channels.legacy)+" readme="+String(channels.readme)+" timed="+String(timed)+" pages="+String(pages)+" unknown="+(unknown.unknown.map(String.init) ?? "unavailable")+" cached_fallback="+String(result.cachedFallback))
            exit(EXIT_SUCCESS)
        } catch {
            print("Verified encrypted source report unavailable.")
            exit(EXIT_FAILURE)
        }
    }
    dispatchMain()
} else if CommandLine.arguments.dropFirst().first == "--cloudflare-archive-cache-refresh" {
    guard CommandLine.arguments.count==2 else { exit(64) }
    Task {
        do {
            let result=try await Archive().latestCloudflare()
            let model=try CloudflareReport.verified(result.data)
            print("cloudflare_archive=verified collected_at="+model.collectedAt+" days="+String(model.days.count)+" hourly="+String(model.hourly?.count ?? 0)+" uv="+String(model.uvDays?.count ?? 0)+" detail_sets="+String(model.detailSets?.count ?? 0)+" cached_fallback="+String(result.cachedFallback))
            exit(EXIT_SUCCESS)
        } catch {
            print("Verified encrypted Cloudflare report unavailable.")
            exit(EXIT_FAILURE)
        }
    }
    dispatchMain()
} else if CommandLine.arguments.dropFirst().first == "--verify" {
    Task {
        do {
            let roster = try await Archive().load()
            let events = roster.events
            let previousAt = Date(timeIntervalSince1970: 100)
            let detectedAt = Date(timeIntervalSince1970: 200)
            let kept = Star(id: 1, login: "fixture-one", starredAt: .init(timeIntervalSince1970: 60))
            let removed = Star(id: 2, login: "fixture-two", starredAt: .init(timeIntervalSince1970: 50))
            let added = Star(id: 3, login: "fixture-three", starredAt: .init(timeIntervalSince1970: 120))
            let fixture = Roster(snapshots: [
                Snapshot(collectedAt: previousAt, users: [removed, kept], changes: nil),
                Snapshot(collectedAt: detectedAt, users: [kept, added],
                         changes: .init(previousAt: previousAt, added: [added], removed: [removed])),
            ], unavailable: 0, nonComparable: 0)
            precondition(fixture.events.map(\.star.id) == [2, 3, 1, 2])
            precondition(fixture.events.first?.exactTime == nil && fixture.events.first?.time == detectedAt)
            precondition(fixture.events.filter(\.baseline).count == 2)
            precondition(fixture.members.map(\.id) == [3, 1])
            precondition(zip(events, events.dropFirst()).allSatisfy { $0.time >= $1.time })
            precondition(events.filter { !$0.added }.allSatisfy { $0.exactTime == nil && $0.time > $0.previousAt })
            precondition(Set(roster.members.map(\.id)).count == roster.members.count)
            print("snapshots=\(roster.snapshots.count) unavailable=\(roster.unavailable) incomplete=\(roster.nonComparable) members=\(roster.members.count) historical=\(events.filter(\.baseline).count) added=\(events.filter { $0.added && !$0.baseline }.count) removed=\(events.filter { !$0.added }.count)")
            print("firstSnapshot=\(roster.snapshots.first?.collectedAt.ISO8601Format() ?? "unknown") oldestEvent=\(events.last?.time.ISO8601Format() ?? "unknown")")
            print("latest=\(roster.latest?.collectedAt.ISO8601Format() ?? "unknown")")
            exit(EXIT_SUCCESS)
        } catch {
            print("Verification failed: \(error)")
            exit(EXIT_FAILURE)
        }
    }
    dispatchMain()
} else {
    StarApp.main()
}
