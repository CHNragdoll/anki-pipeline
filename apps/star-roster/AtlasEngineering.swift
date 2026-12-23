import Foundation

struct AtlasEngineering: Equatable {
    struct Run: Equatable {
        let time: Double
        let event: String
        let outcome: String
        let duration: Double
    }

    struct Commit: Equatable {
        let time: Double
        let bot: Bool
    }

    var runs: [Run] = []
    var commits: [Commit] = []

    static func load() async -> Self {
        let cutoff = Date.now.addingTimeInterval(-90 * 86_400)
        async let runs = try? MetricsWorkflow.atlasRuns(since: cutoff)
        let commits = await Task.detached(priority: .utility) {
            guard let checkout = GitRepository.checkoutDirectory(),
                  let records = try? GitRepository(directory: checkout).exportCommits(from: cutoff, through: .now)
            else { return [Commit]() }
            return records.compactMap { row -> Commit? in
                guard let author = row["author"] as? String, let value = row["committed_at"] as? String,
                      let time = ISO8601DateFormatter().date(from: value) else { return nil }
                return Commit(time: time.timeIntervalSince1970, bot: author.lowercased().hasSuffix("[bot]"))
            }
        }.value
        return await Self(runs: runs ?? [], commits: commits)
    }
}
