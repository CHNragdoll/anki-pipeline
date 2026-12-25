"""Regression guard for the complete Star desktop build, without live accounts.

These checks deliberately do not launch the app or dispatch Actions. Native
UI/build acceptance is separate; Linux CI can guard the source/package wiring
and exercise the pure JavaScript forecast with synthetic samples.
"""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "apps" / "star-roster"


class StarRosterDesktopRegressionTests(unittest.TestCase):
    def source(self, name):
        return (APP / name).read_text(encoding="utf-8")

    def test_build_includes_all_native_sources_and_required_resources(self):
        script = self.source("build.sh")
        swift_compilation = script.split("swiftc ", 1)[1].split('-o "$app/Contents/MacOS/StarRoster"', 1)[0]
        for source in APP.glob("*.swift"):
            if source.name not in ("make-icon.swift", "MetricsSchedulerAgent.swift"):
                self.assertIn(f'"$source_dir/{source.name}"', swift_compilation, source.name)
        self.assertIn('"$source_dir/MetricsSchedulerAgent.swift"', script)
        self.assertIn('Contents/Helpers/StarMetricsScheduler', script)
        self.assertIn('codesign --force --sign - "$app/Contents/Helpers/StarMetricsScheduler"', script)
        for resource in ("MetricsForecast.js", "MetricsCharts.js", "MetricsAtlasCharts.js",
                         "google_reports.py", "TrafficMap.json"):
            self.assertTrue((APP / resource).is_file(), resource)
            self.assertIn(f'cp "$source_dir/{resource}" "$app/Contents/Resources/{resource}"', script)
        for resource in ("cloudflare_metrics.py", "cloudflare_public_paths.json"):
            self.assertTrue((ROOT / "scripts" / resource).is_file(), resource)
            self.assertIn(f'cp "$source_dir/../../scripts/{resource}" "$app/Contents/Resources/{resource}"', script)

    def test_fourteen_modules_and_all_atlas_charts_remain_reachable(self):
        dashboard = self.source("ProjectDashboard.swift")
        cases = dict(re.findall(r'^    case (\w+) = "([^"]+)"', dashboard.split("var id:", 1)[0], re.M))
        self.assertEqual(cases, {
            "atlas": "运营图谱", "summary": "总览", "traffic": "流量", "websites": "官网访问",
            "acquisition": "搜索与下载", "downloadSources": "下载来源",
            "downloads": "下载", "downloadSlots": "下载栏目",
            "calendar": "日历图", "stars": "Star 趋势", "models": "模型",
            "reconciliation": "净增核对", "forks": "Fork", "git": "Git 记录",
        })
        groups = re.findall(r'\bmoduleGroup\("([^"]+)", \[([^\]]+)\]\)', dashboard)
        self.assertEqual([title for title, _ in groups], ["分析", "流量与下载", "Star 与仓库"])
        reachable = [name.strip().lstrip(".") for _, names in groups for name in names.split(",")]
        self.assertCountEqual(reachable, cases.keys())
        self.assertIn(".downloadSources", dict(groups)["流量与下载"].split(", "))
        self.assertIn("if dashboard.module == .downloadSources {", dashboard)
        self.assertIn("DownloadSourcesView(refreshID: refreshID, timeZone: timeZone)", dashboard)
        self.assertIn("self != .downloadSources", dashboard)
        self.assertIn('case .atlas: ["#desktop-operations-atlas"]', dashboard)
        # Forecast must be installed before both consumers, not just copied to the bundle.
        self.assertIn('for resource in ["MetricsForecast", "MetricsCharts", "MetricsAtlasCharts"]', dashboard)
        self.assertIn("window.setOperationsAtlasData?.(data)", dashboard)
        self.assertIn("window.setStarRosterBoundaryCounts?.(counts, true, starSamples)", dashboard)
        self.assertIn("#desktop-intraday-downloads", dashboard)
        self.assertIn("forecastStarSamples(in: roster)", dashboard)
        atlas = self.source("MetricsAtlasCharts.js").split("const catalogue=[", 1)[1].split("\n  ];", 1)[0]
        groups = {}
        group = None
        for line in atlas.splitlines():
            title = re.match(r"^    \['([^']+)',\[$", line)
            if title:
                group = title.group(1)
                groups[group] = 0
            elif group and re.match(r"^      \['[^']+',", line):
                groups[group] += 1
        self.assertEqual(groups, {"下载规模与时段": 8, "科目与资料形式": 14, "做题本、答题卡与单品": 9,
                                  "Star": 5, "流量与渠道": 7, "提交与自动化": 4})
        self.assertEqual(sum(groups.values()), 47)

    def test_dashboard_refresh_preserves_real_cached_snapshot_while_online_fetch_runs(self):
        dashboard = self.source("ProjectDashboard.swift")
        start = dashboard.split("private func startNavigation(", 1)[1].split("func changeModule(", 1)[0]
        self.assertNotIn("view.alphaValue = 0", start)
        self.assertIn("localSnapshot()", start)
        self.assertLess(start.index("localSnapshot()"), start.index("Self.onlineDashboard()"))
        self.assertIn("configuration.timeoutIntervalForResource = 90", dashboard)
        self.assertIn("fetchedStamp < displayedStamp", start)
        self.assertIn("captureStamp(html) != nil", dashboard)
        self.assertIn("data.count <= 64 * 1024 * 1024", dashboard)
        self.assertIn("self.cacheRenderedDashboard(html)", dashboard)
        self.assertIn("Data(html.utf8).write(to: url, options: .atomic)", dashboard)
        self.assertIn("本机真实快照", dashboard)
        self.assertIn("Bundle.main.bundleIdentifier", dashboard)

    def test_hourly_recovery_keeps_deduplication_and_stops_unconfirmed_retries(self):
        app = self.source("StarApp.swift")
        core = self.source("MetricsScheduler.swift")
        launch = self.source("MetricsSchedulerLaunchAgent.swift")
        controls = self.source("MetricsCollectionControls.swift")
        self.assertIn("MetricsCollectionPicker", app)
        self.assertIn('Picker("自动采集"', controls)
        self.assertIn('.accessibilityIdentifier("metrics-hourly-collection")', controls)
        self.assertIn("initialize(legacyEnabled: wasEnabled, legacyHour: legacyHour)", app)
        self.assertIn("MetricsScheduler().tick(manual: true)", app)
        self.assertNotIn("DispatchSourceTimer", app)
        self.assertIn('try locked("dispatch.lock")', core)
        self.assertIn('try locked("lifecycle.lock", body)', core)
        self.assertIn("phase: .pending", core)
        self.assertIn("try save(state, stateURL) // Crash", core)
        self.assertIn("--tick", self.source("MetricsSchedulerAgent.swift"))
        self.assertIn('"RunAtLoad": true', launch)
        self.assertIn('"StartCalendarInterval"', launch)
        self.assertNotIn("static func dispatch(", self.source("MetricsWorkflow.swift"))

    def test_git_worktree_check_and_cloudflare_default(self):
        git = self.source("GitHistory.swift")
        view = self.source("GitHistoryView.swift")
        self.assertIn("func workingTree() async throws -> GitWorktree", git)
        self.assertIn("GitWorktreeProbe(root: directory).run()", git)
        probe = self.source("GitWorktreeProbe.swift")
        self.assertIn('["ls-files", "--stage", "--debug", "-z"]', probe)
        self.assertIn('SF_DATALESS', probe)
        self.assertIn('ignoreAndUntrackedChecked: false', probe)
        self.assertIn('guard tree.partial == nil', view)
        self.assertIn("ReadFailure.timeout", git)
        self.assertIn("func checkTree() async", view)
        self.assertIn('accessibilityIdentifier("git-worktree-state")', view)
        self.assertIn("工作区检查超时", view)
        website = self.source("WebsiteView.swift")
        self.assertIn("@WebsiteState private var cloudflareDays = 0", website)
        self.assertIn("@WebsiteState private var googleDays = 28", website)
        self.assertIn("selection: reportMode == 0 ? $cloudflareDays : $googleDays", website)
        self.assertIn('n == 0 ? "近 24 小时"', website)
        for label in ("Cloudflare 流量", "GA4 访问与下载", "Google 搜索"):
            self.assertIn(label, website)
        self.assertIn("CloudflareLiveStore", website)
        self.assertIn("VisitorTrendCache", website)

    @unittest.skipUnless(shutil.which("node"), "Node is needed for the pure forecast check")
    def test_forecast_from_synthetic_samples_without_network(self):
        for resource in ("MetricsForecast.js", "MetricsCharts.js", "MetricsAtlasCharts.js"):
            subprocess.run(["node", "--check", str(APP / resource)], check=True)
        subprocess.run(["node", "-e", r"""
const assert = require('node:assert/strict');
const model = require(process.argv[1]);
const ts = (day, hour) => Date.UTC(2026, 5, day, hour);
assert.equal(model.beijingDay(ts(1, 16)), '2026-06-02');
const samples = [];
for (let day = 1; day <= 9; day++) {
  samples.push({time: ts(day, 4), count: (day - 1) * 10 + 4});
  samples.push({time: ts(day, 14), count: day * 10});
}
samples.push({time: ts(10, 4), count: 94});
const result = model.summarize(samples, '2026-06-10');
assert.equal(result.observed, 4);
assert.deepEqual(model.nowcast(result), {point: 10, band: [10, 10], days: 8});
assert.equal(model.nextWeek(result.closed, '2026-06-09').point, 70);
assert.equal(model.nowcast({observed: 2, tails: [1, 2]}), null);
assert.equal(model.nextWeek(result.closed, '2026-06-10'), null);
const downloads = {
  '2026-06-01T00:00:00Z': {total: 120, counts: {pdf: 100, anki: 20, other: 500}},
  '2026-06-01T01:00:00Z': {total: 135, counts: {pdf: 110, anki: 25, other: 501}},
  '2026-06-01T02:00:00Z': {total: 140, counts: {pdf: 115, anki: 25, added: 1500}},
  '2026-06-01T03:00:00Z': {total: 147, counts: {pdf: 117, anki: 30, added: 1500}},
};
const assets = {pdf: ['', 'paper.pdf'], anki: ['', 'cards.apkg'],
                other: ['', 'archive.zip'], added: ['', 'new.pdf']};
assert.deepEqual(model.downloadTimeline(downloads, assets).map(x => x.count), [0, 15, 20, 27]);
assert.deepEqual(model.downloadTimeline(downloads, assets, ['anki']).map(x => x.count), [0, 5, 5, 10]);
""", str(APP / "MetricsForecast.js")], check=True)


if __name__ == "__main__":
    unittest.main()
