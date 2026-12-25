import Foundation
import CryptoKit

// Standalone test dependency boundary. All input is synthetic and local.
struct Archive {
    func publicRun(path: String) async throws -> Data { fatalError("Unexpected remote read") }
    func decryptOwnerBytes(_ data: Data) async throws -> Data { fatalError("Unexpected owner key read") }
}
struct ProjectMetrics {
    static let siteURL = URL(string: "https://example.invalid/")!
}
enum RosterError: Error { case invalidResponse }

@main struct OwnerMetricsFixture {
    static func main() async throws {
        let root = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
        let gpg = CommandLine.arguments[2]
        let key = root.appendingPathComponent("fixture-key")
        let wrongKey = root.appendingPathComponent("wrong-key")
        let home = root.appendingPathComponent("gnupg")
        func decrypt(_ bytes: Data, using secret: URL) async throws -> Data {
            let input = root.appendingPathComponent("read-\(UUID()).gpg")
            try bytes.write(to: input)
            defer { try? FileManager.default.removeItem(at: input) }
            let p = Process(), output = Pipe()
            p.executableURL = URL(fileURLWithPath: gpg)
            p.arguments = ["--homedir", home.path, "--batch", "--quiet", "--no-tty", "--no-symkey-cache", "--pinentry-mode", "loopback",
                           "--passphrase-file", secret.path, "--decrypt", input.path]
            p.standardInput = FileHandle.nullDevice
            p.standardOutput = output
            p.standardError = FileHandle.nullDevice
            try p.run()
            let result = output.fileHandleForReading.readDataToEndOfFile()
            p.waitUntilExit()
            guard p.terminationStatus == 0 else { throw OwnerMetricsError.invalidPayload }
            return result
        }
        func zip(_ filename: String) throws -> Data { try Data(contentsOf: root.appendingPathComponent(filename)) }
        func pointer(_ blob: Data, stamp: String = "2026-12-25T15:00:00+00:00", digest: String? = nil,
                     web: String? = "https://stats.dad.ac.cn/", historyDigest: String? = nil,
                     validationOnly: Bool? = nil) -> OwnerMetricsPointer {
            OwnerMetricsPointer(version: 1, artifactId: 12345, runId: 789, collectedAt: stamp,
                sha256: digest ?? SHA256.hash(data: blob).map { String(format: "%02x", $0) }.joined(),
                previousArtifactId: nil, dashboardURL: web, historySha256: nil, historyFileSha256: historyDigest,
                validationOnly: validationOnly)
        }
        func reject(_ test: String, _ operation: () async throws -> Void) async throws {
            do { try await operation() } catch { print("PASS reject", test); return }
            throw OwnerMetricsError.invalidArtifact
        }
        let bytes = try zip("valid.zip"), honest = pointer(bytes)
        let bundle = try await OwnerMetricsArchive.decode(honest, zip: bytes, decrypt: { try await decrypt($0, using: key) })
        precondition(bundle.dashboard.contains("Synthetic private fixture"))
        let snapshot = try JSONSerialization.jsonObject(with: bundle.snapshot) as! [String: Any]
        let history = try JSONSerialization.jsonObject(with: bundle.history) as! [String: Any]
        precondition(snapshot["stars"] as? Int == 42)
        precondition(history["stars_beijing"] is [String: Any])
        precondition(honest.protectedDashboardURL?.host == "stats.dad.ac.cn")
        print("PASS valid GPG bundle + SHA + schema + capture time + protected URL")
        let rehearsal = pointer(bytes, web: nil, validationOnly: true)
        precondition(rehearsal.usable && rehearsal.protectedDashboardURL == nil)
        _ = try await OwnerMetricsArchive.decode(rehearsal, zip: bytes, decrypt: { try await decrypt($0, using: key) })
        print("PASS genuine validation-only artifact can be audited but not activate")
        let invalidRehearsal = pointer(bytes, validationOnly: true)
        precondition(!invalidRehearsal.usable && invalidRehearsal.protectedDashboardURL == nil)
        try await reject("validation-only with a dashboard URL") {
            _ = try await OwnerMetricsArchive.decode(invalidRehearsal, zip: bytes, decrypt: { try await decrypt($0, using: key) })
        }

        try await reject("wrong digest") {
            _ = try await OwnerMetricsArchive.decode(pointer(bytes, digest: String(repeating: "0", count: 64)),
                                                      zip: bytes, decrypt: { try await decrypt($0, using: key) })
        }
        try await reject("wrong independent history digest") {
            _ = try await OwnerMetricsArchive.decode(pointer(bytes, historyDigest: String(repeating: "0", count: 64)),
                                                      zip: bytes, decrypt: { try await decrypt($0, using: key) })
        }
        try await reject("time mismatch") {
            _ = try await OwnerMetricsArchive.decode(pointer(bytes, stamp: "2026-12-25T16:00:00+00:00"),
                                                      zip: bytes, decrypt: { try await decrypt($0, using: key) })
        }
        try await reject("wrong passphrase") {
            _ = try await OwnerMetricsArchive.decode(honest, zip: bytes, decrypt: { try await decrypt($0, using: wrongKey) })
        }
        let extra = try zip("extra.zip")
        try await reject("extra ZIP entry") {
            _ = try await OwnerMetricsArchive.decode(pointer(extra), zip: extra, decrypt: { try await decrypt($0, using: key) })
        }
        let missing = try zip("missing.zip")
        try await reject("missing ZIP entry") {
            _ = try await OwnerMetricsArchive.decode(pointer(missing), zip: missing, decrypt: { try await decrypt($0, using: key) })
        }
        let bad = try zip("bad.zip")
        try await reject("invalid history") {
            _ = try await OwnerMetricsArchive.decode(pointer(bad), zip: bad, decrypt: { try await decrypt($0, using: key) })
        }
        for web in ["http://stats.dad.ac.cn/", "https://evil.example/", "https://kaoyan.dad.ac.cn/",
                    "https://stats.dad.ac.cn:8443/", "https://example@stats.dad.ac.cn/", "https://stats.dad.ac.cn/?token=foo"] {
            precondition(pointer(bytes, web: web).protectedDashboardURL == nil)
        }
        print("PASS reject six untrusted dashboard URLs")
    }
}
