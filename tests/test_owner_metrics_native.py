"""Owner-only native transport contracts; isolated fixture never reads owner data or keys."""
import json
import os
import pathlib
import platform
import shutil
import subprocess
import tempfile
import unittest
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = ROOT / "apps" / "star-roster"
FIXTURE = ROOT / "tests/fixtures/owner-metrics-native/OwnerMetricsFixture.swift"

class OwnerMetricsNativeTests(unittest.TestCase):
    def test_all_native_metrics_readers_share_owner_gate(self):
        files = {p.name:p.read_text() for p in APP.glob("*.swift")}
        self.assertIn("OwnerMetricsAccess.latestSnapshot()", files["ProjectMetrics.swift"])
        self.assertIn("OwnerMetricsAccess.latestSnapshot()", files["AcquisitionView.swift"])
        self.assertIn("OwnerMetricsAccess.latestSnapshot()", files["MetricsExport.swift"])
        for name in ("ProjectMetrics.swift", "MetricsExport.swift", "ForksView.swift"):
            self.assertIn("archive.metricsRun(path: path, owner: owner)", files[name])
            self.assertNotIn("await archive.publicRun(path: path)", files[name])
        self.assertIn("guard !OwnerMetricsArchive.required else", files["OwnerMetrics.swift"])
        self.assertIn("guard pointer.protectedDashboardURL != nil else", files["OwnerMetrics.swift"])
        self.assertIn("saved.pointer.protectedDashboardURL != nil", files["OwnerMetrics.swift"])
        self.assertIn("if owner || OwnerMetricsArchive.required", files["Roster.swift"])
        self.assertIn("uncachedLegacyRunCount", files["MetricsExport.swift"])
        self.assertIn("next.owner ? offlineHTML(next.html) : next.html", files["ProjectDashboard.swift"])
        self.assertIn("connect-src 'none'", files["ProjectDashboard.swift"])
        self.assertIn("!OwnerMetricsArchive.required, let html = self.onlineCandidate", files["ProjectDashboard.swift"])
        self.assertIn("URLComponents(string: value)", files["OwnerMetrics.swift"])
        self.assertIn("guard validationOnly == nil", files["OwnerMetrics.swift"])
        self.assertIn("validationOnly == true && dashboardURL == nil && previousArtifactId == nil", files["OwnerMetrics.swift"])
        self.assertIn("guard let base = await ProjectMetrics.dashboardURL()", files["ProjectMetrics.swift"])
        audit = files["OwnerMetrics.swift"].split("nonisolated static func audit(",1)[1].split("nonisolated static func decode(",1)[0]
        self.assertNotIn("UserDefaults", audit)
        self.assertNotIn("store(", audit)
        self.assertIn("no_mode_or_cache_change", files["main.swift"])

    @unittest.skipUnless(platform.system() == "Darwin" and shutil.which("swiftc") and shutil.which("gpg"),
                         "macOS native GPG/Swift fixture")
    def test_synthetic_encrypted_bundle_accepts_valid_and_rejects_invalid(self):
        with tempfile.TemporaryDirectory(prefix="omqa-", dir="/tmp") as tmp:
            root = pathlib.Path(tmp)
            home = root / "gnupg"
            home.mkdir(mode=0o700)
            (root/"fixture-key").write_text("fixture-only-not-owner\n")
            (root/"wrong-key").write_text("wrong-fixture-key\n")
            for name in ("fixture-key","wrong-key"):
                (root/name).chmod(0o600)
            date = "2026-12-25T15:00:00+00:00"
            history = {"stars_beijing": {}, "views": {}, "downloads": {}}
            snapshot = {"schema":"project-metrics.v1", "repository":"CHNragdoll/anki-pipeline",
                        "collected_at":date, "stars":42, "history":history}
            html = ('<!doctype html><html><head></head><body><main>Synthetic private fixture</main>'
                    '<script id="metrics-data" type="application/json">'+json.dumps(snapshot)+''
                    '</script><script>window.setMetricsTimeZone=()=>true;</script></body></html>')
            def seal(name, data):
                src = root / (name+".txt")
                src.write_text(data)
                target = root / name
                result = subprocess.run([shutil.which("gpg"), "--homedir", str(home), "--quiet", "--batch", "--yes",
                                "--no-symkey-cache",
                                "--pinentry-mode","loopback","--passphrase-file",str(root/"fixture-key"),
                                "--symmetric","--cipher-algo","AES256","-o",str(target),str(src)],
                               capture_output=True,text=True)
                self.assertEqual(result.returncode,0,result.stderr)
                return target
            valid = [seal("latest-owner-dashboard.html.gpg", html),
                     seal("latest-owner-snapshot.json.gpg", json.dumps(snapshot)),
                     seal("latest-owner-history.json.gpg", json.dumps(history))]
            with zipfile.ZipFile(root/"valid.zip","w") as z:
                for f in valid: z.write(f, f.name)
            with zipfile.ZipFile(root/"extra.zip","w") as z:
                for f in valid: z.write(f, f.name)
                z.writestr("unexpected", b"fixture")
            with zipfile.ZipFile(root/"missing.zip","w") as z:
                for f in valid[:2]: z.write(f, f.name)
            bad = seal("invalid-history.gpg", "{}")
            with zipfile.ZipFile(root/"bad.zip","w") as z:
                for f in valid[:2]: z.write(f, f.name)
                z.write(bad, "latest-owner-history.json.gpg")
            binary = root / "verify-owner"
            subprocess.run([shutil.which("swiftc"),"-swift-version","5",str(APP/"OwnerMetrics.swift"),
                            str(FIXTURE),"-o",str(binary)],check=True,capture_output=True)
            env = {**os.environ}
            env.pop("OWNER_ALLOWED_DASHBOARD_HOST",None)
            result = subprocess.run([str(binary),str(root),shutil.which("gpg")],
                                    env=env,check=True,capture_output=True,text=True,timeout=60)
            self.assertEqual(result.stdout.count("PASS"),11, result.stdout)

if __name__ == "__main__":
    unittest.main()
