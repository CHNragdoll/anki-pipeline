# Owner dashboard UI

A small, data-free shell for the **private** Star record dashboard. Serve it only through the owner-authorizing gateway. Authentication or upload of private data is not implemented in JavaScript. Do not copy an unredacted report to GitHub Pages or embed an API token in this directory.

**Delivery boundary:** package `owner-dashboard.html`, `owner-dashboard.css`, and `owner-dashboard.js` only. Tests use synthetic data and are not public routes. All fetches are same-origin with `no-store`; the site must send its own correct cache, authentication, and referrer headers on *every* protected route. The browser reads no profile, workspace, secret, or local application database. Archiving a data provider is independent of adding a menu item.

## Routes

* `/` or `/analystic/` serves the shell; `/ui/owner-dashboard.{css,js}` serves assets.
* `GET /api/v1/manifest`: `{version:1, generatedAt, available: string[], summary?, reportBytes?}`. The optional summary fields `stars`, `forks`, `pdfDownloads`, `ankiDownloads` are non-negative integer counts. Missing is not zero.
* `/report/` is an authenticated, index-free HTML report rendered with the existing dashboard template, then the same three trusted App scripts: `MetricsForecast.js`, `MetricsCharts.js`, `MetricsAtlasCharts.js` (in order). Permit same-origin framing; do not proxy arbitrary URLs. Only one report is loaded per refresh, on explicit detail navigation. The lightweight overview does not fetch a second multi-megabyte snapshot or run archive.
* `/api/v1/download-sources` follows the PR #149 archive contract: version, collectedAt, zone, start/end Beijing dates and rows (day/source/release/asset/subject/coverage/requests). Distinct visits, transferred bytes and GitHub asset totals are *other* metrics. No retroactive attribution.
* Other optional datasets (`cloudflare`, `ga4`, `search-console`, `reconciliation`, `forks`, `git`) are private, explicitly curated table views: `{version:1, generatedAt, columns:[{key,label}], rows:[{...}]}`. Values must be scalars; render using text nodes, not HTML, links or script. Absence from manifest, unavailable data, zero-count records and session expiration are distinguished. No privileged collection, account modification, OAuth configuration or repository commands are exposed.

## Native ↔ web matrix

| Module | Browser source and scope |
| --- | --- |
| 总览 | Lightweight manifest and optional detailed project summary, books and activity |
| 运营图谱 | Native 47-chart catalogue; workstation events/workflow details remain unknown without an authorized aggregate |
| 模型 | Existing private trend model and native intraday panel, no guessed private roster corrections |
| 流量 | Original traffic/referrer panels; GitHub UTC and rolling-window definitions unchanged |
| 官网访问 | Cloudflare/GA4/Search Console curated datasets, separated by provider |
| 搜索与下载 | Private search and GA4 tables; no cross-platform user/conversion guessing |
| 下载来源 | Attributed requests; 1/7/30 days ending at report end with subject, coverage, format and release filters |
| 下载 | Existing GitHub Release counts and trends |
| 下载栏目 | Existing cross-version slot/filter/asset details |
| Star 趋势 | Original time series and aggregate roster comparisons |
| 净增核对 | Aggregate comparison since the previous fully captured roster, not a natural-day count; no reconstructed cancellations, per-person list or local credentials |
| Fork | Recorded current Fork total, not a complete list or day-by-day deltas |
| 日历图 | Original default-branch UTC heatmap |
| Git 记录 | Default-branch daily commit totals in UTC; the Mac’s local changes, status and secrets do not go online |

The App’s native OAuth setup, local Git/worktree diagnostics and half-hour scheduler are not browser features. The browser’s refresh button reads an existing archive; it does not dispatch workflows. If a producer is not connected, the UI explicitly marks it unavailable instead of showing synthetic data. Data already accessed by an authorized browser cannot be withdrawn retroactively.

## Verification

From a full checkout: `node --test apps/owner-analytics-ui/tests/browser.cjs`, with an installed Chromium (`CHROME_PATH` to override). A sparse checkout can set `OWNER_TEST_SOURCE_ROOT` to a checkout with the native chart scripts and dashboard template. Uses a loopback HTTP fixture, a new temporary browser profile, synthetic metrics and no production credentials. Tests fourteen routes, native charts, one-time report load, accurate 1/7 day and format filters, table search/pagination, invalid data, denial and clearing prior content. It does not test a real production login or private provider availability.

When the owner gateway and Python bundle builder coexist in the checkout, also run `node --test apps/owner-analytics-ui/tests/worker-browser.cjs` (or set `OWNER_TEST_BACKEND_ROOT` to the backend checkout). This second browser test builds deterministic private synthetic metrics with the real bundle builder, runs the actual Worker through a loopback HTTP adapter with an in-memory KV and trusted synthetic Access context, then verifies 14 modules, the 47-chart catalogue, CSP with four actual script hashes and no CSP violation, denial before storage, generation mismatch, and loaded-data clearing on session expiry. It does not call the Cloudflare network or establish an actual production owner identity.
