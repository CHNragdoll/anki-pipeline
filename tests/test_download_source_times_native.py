"""Regression coverage for old and second-resolution source archives."""
import pathlib
import platform
import shutil
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = ROOT / "apps/star-roster/DownloadSourcesView.swift"
FIXTURE = ROOT / "tests/fixtures/download-source-times/DownloadSourceTimesFixture.swift"

class DownloadSourceTimesNativeTests(unittest.TestCase):
    def test_second_detail_does_not_change_daily_totals_or_guess_old_times(self):
        text = APP.read_text()
        self.assertIn("let events: [Event]?", text)
        self.assertIn("let eventsTruncated: Bool?", text)
        self.assertIn("row.requests - count", text)
        self.assertIn("日期汇总 · 时刻未知（北京时间）", text)
        self.assertIn("time.formatted(timeZone.clock)", text)
        self.assertIn("Task.detached(priority: .utility)", text)
        self.assertIn("pageSize = 100", text)
        self.assertIn("let total = rows.reduce(0) { $0 + $1.requests }", text)
        self.assertIn('Text("Unknown")', text)
        self.assertIn("gap == raw-recorded", text)
        self.assertIn("a >= lower && b < upper", text)
        self.assertIn("before.1 > after.0", text)
        self.assertIn("Unknown 不计入上方实测百分比", text)
        self.assertIn("let zeroAssetIds: [String]?", text)
        self.assertIn("compact.count == 1, groups[assetID] == nil", text)
        self.assertIn("let catalog = catalogOverride == nil ? await DownloadSourceReport.DirectCatalog.load() : catalogOverride", text)
        self.assertIn("catalog?.contains(key) == true", text)
        self.assertIn("Link(destination:entry)", text)
        self.assertIn("具体页面未记录", text)
        self.assertIn("匹配来源页", text)
        self.assertIn("链接标记页", text)
        self.assertIn("README 标记入口", text)
        self.assertIn('var official: Int { website + legacy }', text)
        self.assertIn('measuredChannel(label: "官网", count: channels.official, total: total)', text)
        self.assertIn('占官网 %.1f%%', text)

    @unittest.skipUnless(platform.system() == "Darwin" and shutil.which("swiftc"), "macOS native fixture")
    def test_real_swift_projection_old_and_new_reports(self):
        with tempfile.TemporaryDirectory(prefix="source-time-", dir="/tmp") as d:
            binary=pathlib.Path(d)/"test-source-time"
            result=subprocess.run(["swiftc","-swift-version","5",str(APP),str(FIXTURE),"-o",str(binary)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            test=subprocess.run([str(binary)],capture_output=True,text=True,timeout=90)
            self.assertEqual(test.returncode,0,test.stderr)
            self.assertEqual(test.stdout.count("PASS "),16,test.stdout)

if __name__ == "__main__":
    unittest.main()
