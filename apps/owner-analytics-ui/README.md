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

## Full historical supplemental reports (v2)

The App-style topbar 日志 button opens optional `/api/v1/activity` (same v2 format) with application, background and scheduler-attempt summaries; it does not add another sidebar module or upload raw log messages.

The existing `forks`, `reconciliation`, `git`, `cloudflare`, `ga4`, and `search-console` APIs retain their v1 format. They can also return `{version:2,generatedAt,tables:[{id,label,timeZone,columns,rows,coverage}]}`. Each table has its own provider/report timezone and optional `coverage` (`null` for unknown, otherwise `{start,end,complete,note}`). `day` is an ISO date in the table timezone; `at` is an ISO timestamp with a timezone offset. Dimensions and metrics from distinct sources or observation intervals remain separate tables. Existing source attribution retains v1 and does not imply the dates before enablement were collected.

The browser defaults to the full recorded history. It paginates the actual row count, supports 7/30/90-day and custom date ranges, dimension filters and text search, and charts numeric observations with their underlying timestamps. An absent date is never filled with zero. Separate data rows at the same sampling time are not automatically summed. Very large chart selections can be narrowed without discarding any table records. Query text, account names, and commit titles are displayed as plain text within authenticated documents, not links or markup.

Optional `/api/v1/chart-context` is fetched only on demand and at most once per loaded manifest: `{version:1,generatedAt,atlas?:{events:[epochSeconds],runs:[{time,event,outcome,duration}],commits:[{time,bot}]},starRoster?:{counts:{date:{sampleCount,settledCount,sampleTime}},starSamples:[{time,count}]}}`. `sampleTime` uses epoch seconds and `starSamples.time` epoch milliseconds, matching the native scripts. Only producer-verified boundary counts are accepted; independent missing inputs are explicitly marked unknown. Existing chart scripts continue to use the original aggregate archive. No caller secrets, workstation data or raw identifiers are needed or loaded by the browser for chart context.

Run `node --test apps/owner-analytics-ui/tests/history-browser.cjs` with `OWNER_TEST_SOURCE_ROOT` if using a sparse checkout. This is a separate deterministic Chromium test: 1,300 timestamped synthetic observations, actual native chart-function delivery, explicit coverage, time-zone boundary, gaps, conflicting dimensions and session clearing. It neither reads live history nor accesses a production login.

## Attribution timestamps

Version 1 keeps the original Beijing daily `rows` as the *only authoritative totals*. The optional `events` array contains exact UTC-second buckets with `occurredAt`, `source`, `release`, `asset`, `subject`, `coverage`, `requests`; optional `asOf` gives the fixed collection cutoff and `eventsTruncated` describes older/incomplete detail sets. The browser joins exact rows by Beijing day and the same release/asset/source/subject/coverage dimensions, rejects duplicates, unmatched records, after-cutoff records or detail sums above the daily count, and renders the difference as “时刻未知”. This avoids adding exact details twice and never invents time for legacy daily-only rows. Exact times display both date and HH:mm:ss in the selected Beijing/UTC timezone. Day-range filters remain tied to the authoritative Beijing archive dates so an old day-only record is not silently reassigned to another UTC day. All delivered timestamp rows remain searchable and paginated; there is no 5,000-row display truncation.

`node --test apps/owner-analytics-ui/tests/download-source-time-browser.cjs` validates the older v1 report, source/date filters and retained selections on timezone changes, UTC/Beijing midnight boundaries, complete and truncated event details, malformed duplicate/over-count/cutoff data, 60,000 exact-second synthetic records and unauthorized clearing. Only aggregate counts and file dimensions appear; no visitor, request, account or network identity is read by the front end.

### Unknown (display-only reconciliation)

The optional `download-sources.reconciliation` is `{version:1,method:'release_delta_minus_requests',coverageSince:UTC_ISO_or_null,asOf:UTC_ISO,assets:{id:{release,asset,subject,coverage}},intervals:[{start,end,rows:[{assetId,status,rawDelta,tracked,unknown}]}]}`. An `estimated` row is valid only for an aligned, nonoverlapping `(start,end]` window within explicit instrumentation coverage, with matching stable asset identity and nonnegative `rawDelta - tracked = unknown`. Non-comparable rows retain nullable values and a reason; in particular, negative residuals, counter resets, asset replacement, before-instrumentation coverage, and unsplittable legacy day-only records are never treated as zero. The dashboard verifies the contract and arithmetic without reconstructing a fourth event stream. A bad reconciliation leaves the three measured source counts unaffected.

The top-level cards are 官网 (measured current and old official website combined), 主 README, and `Unknown` (separate estimate). It is an estimate shown separately from the three tracked-source shares/total, with aggregate raw versus attributed values and the underlying sample windows. Filters exclude partial windows instead of prorating or changing the estimate's denominator; partial data is explicitly marked. Unknown has no per-request timestamp and no fabricated exact records. GitHub raw asset download counts and tracked requests are not the same measurement. The synthetic `unknown-attribution-browser.cjs` test verifies the three top-level cards and all three measured source rows, partial filters, zero versus unavailable, incompatible windows, old reports and authorization denial.

### Native project visualizations

The six formerly native modules now have dedicated visual projections above their complete, independently filterable archive tables. Cloudflare provides the four native-style KPI cards, normalized multi-metric visitor trends, two-site comparison, eight independent archived-window distributions and the same Natural Earth country-map geometry as the desktop source. GA4 provides official interval KPI/unique-visitor values where present, actual daily PV bars and host/page/source rankings. Search Console shows official interval totals, actual daily impressions/clicks and visible keywords. Search & downloads brings the GSC, GA4 download-click and actual GitHub Release-column statistics together without mixing their units or provider day boundaries. Fork displays the latest daily Beijing sample and current/changed roster views; Star reconciliation displays adjacent-day net change and verified matching boundary corrections, plus expandable per-day run/events. Git presents the observed default-branch trend and official commit timeline with branch/search filters; it does not fabricate missing parent topology, workstation status or file diffs. Download-source charts use measured tracked requests only; Unknown is a separate estimate.

Known limitations are explicitly presented in the UI: no direct workstation OAuth/settings or collection commands; no historical metric absent from supplied archives; no sum of overlapping dimension windows or distinct visitor counts; no fake Git DAG or private workstation details. The actual local Chromium `native-visual-worker-browser.cjs` test is synthetic end-to-end through the v2 Python bundle builder and Worker, checking cards, plotted marks, map, eight distributions, provider switches, acquisition slot chart, roster/chart history, official commit timeline and the legacy 47-chart catalogue under CSP. Optional `OWNER_VISUAL_SCREENSHOT` captures the synthetic page for visual review. No real App history is used by this test.

The 官网 card has distinct new/old subrows, plus the 主 README card; their detail rows display click-safe fixed entry-root URLs (current website, old GitHub Pages, main README), not the precise clicked webpage. Source-report optional `activeAssets:[{release,asset}]` is a backend-projected current published-asset allowlist; only those safe names receive direct original GitHub Release download URLs. Historical/unverified filenames remain literal text. No tracked redirect or Unknown source link is introduced. Optional `reconciliation.intervals[].zeroAssetIds` is a lossless set of proven covered zero-delta asset identifiers: the frontend validates disjointness and coverage, groups these zero rows by interval after applying filters, and includes every covered asset-window in the denominator without allocating one displayed row per zero asset.

The official site top-level card adds the `website` and `legacy` measured requests; both child domains and their root links remain independently visible, with percentages labeled both relative to the official-site subtotal and the full measured-source total. 主 README remains separate. The Unknown estimate remains independent with no link or invented click; the measured trend can toggle the official-site combined series versus the separately displayed new and old sites. All filters retain the original three underlying source identifiers and never infer a specific click-page URL.
