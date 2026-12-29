# Owner dashboard: separate from public exam downloads

This is an **inactive, fail-closed** deployment component. Checking it into Git
does not turn off the current public dashboard or deploy a new Worker. Do not
publish the old Pages report, root metrics JSON, raw branch snapshots or a
private bundle simply because a login page exists at another URL.

## What is private

The Worker has no fallback origin, and requires an explicit single authentication
mode. `OWNER_AUTH_MODE=github` is the no-billing recommendation. Missing/unknown
mode, missing configuration, wrong host, wrong account or an invalid session
denies before **any** report KV read. Do not trust identity headers or change
auth providers on failed login. Do not deploy static `[assets]` or a service
binding for these routes. Disable `workers_dev`, `preview_urls`, and all request
logs, traces, and Logpush for this dedicated Worker.

### GitHub owner login (on the existing free Workers/KV plan)

1. In the verified project owner's GitHub personal settings → Developer
   settings → OAuth Apps → New OAuth App, register a fresh identity-only
   application. Its homepage is the exact reviewed dedicated HTTPS stats host
   in this project zone; its one callback is that same host plus
   `/auth/callback`. Leave device flow and callback wildcards disabled;
   enable expiring user tokens. Do not install a paid Marketplace application.
   GitHub's documented creation workflow does not require a billing method.
2. Read the existing authorized `GET /user` and the target repository's
   `owner.id`. Check the exact matching **numeric** ID. Do not assume a handle
   or an email is immutable. Configure dedicated Worker variables
   `OWNER_AUTH_MODE=github`, `OWNER_ORIGIN=https://<dedicated-host>` (no slash),
   `OWNER_GITHUB_ID=<verified number as a string>`, and
   `OWNER_GITHUB_CLIENT_ID=<new application ID>`. Set the new
   `OWNER_GITHUB_CLIENT_SECRET` and independent `OWNER_SESSION_KEY` as Worker
   secrets. Generate the latter from 32 cryptographically random bytes
   encoded as 64 lowercase hex digits. Never put secrets into Git,
   CI report publisher credentials, chat, application HTML, or logs.
3. The exact no-data login entry is HTTP 200; the login form POST validates the exact
   Origin. State and S256 PKCE are browser-bound by a signed 5-minute
   `__Host-` Secure, HttpOnly, SameSite=Lax cookie. The callback is fixed,
   verifies state before exchange, and permits only the exact code
   and state parameters, optionally with the exact official RFC 9207 GitHub issuer `https://github.com/login/oauth` (unknown, duplicate or incorrect issuer/parameters reject). It exchanges server-side at GitHub, optionally
   asks `offline_access` **solely** for expiring tokens (no API scopes),
   independently verifies the returned zero-scope token against `GET /user`,
   then compares the immutable owner ID. Provider fetches explicitly use compatible manual redirect mode and reject all 3xx without following or forwarding credentials. A broader user/repo/email scope,
   wrong owner, redirect or failed identity query cannot grant access.
   The server never serializes or persists access or refresh tokens. During synthetic deployment troubleshooting only, `OWNER_AUTH_DIAGNOSTICS=1` enables fixed callback failure categories, never provider fields, cookies, secrets, identifiers or logs. Unset it once login is verified.
4. A fresh HMAC-signed browser session expires after one hour and is
   bound to the configured origin, OAuth app and numeric owner.
   Every request verifies it before reading storage. No token in
   JS, URL or localStorage. Logout is an exact-origin POST clearing
   cookies and the UI; timers and visibility checks also wipe expired
   chart content. GitHub makes authorization codes single-use; the
   stateless signed state cookie is not a separate atomic replay store.
   A copied signed session is usable until expiry or key rotation.
   Rotate `OWNER_SESSION_KEY` to invalidate all sessions immediately;
   revoke the affected dedicated OAuth app if needed, not unrelated tokens.
5. Initially publish only fictional year-2000 test data. Test real owner
   login and a genuinely unrelated authorized identity (or explicitly note
   that only an independent simulation was possible; never solicit an
   unapproved person's credentials), invalid state, callback replay, logout,
   fresh anonymous browser and direct GET/HEAD of all report assets.
   Confirm no provider extra scopes. Test HTTPS host/alias denial and
   no-store. The anonymous entry probe verifies the exact reviewed data-free HTML hash and marker; all direct report/data/assets are 403 with empty body. Do not enable genuine report uploads before these checks.

GitHub references: [register an OAuth app](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/creating-an-oauth-app),
[web flow and PKCE](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps),
[minimal scopes](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/scopes-for-oauth-apps),
[stable identity](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/best-practices-for-creating-an-oauth-app).
The [free Workers/KV quota](https://developers.cloudflare.com/kv/platform/pricing/)
fails closed at its limits; this path does not register the Zero Trust plan
or require accepting a new billing agreement.

### Optional separately approved Cloudflare Access

Use `OWNER_AUTH_MODE=access` **instead** only after reviewing the whole-host
Access policy. Restrict to one approved email and OTP, no bypass/everyone/
service token. Store the exact `OWNER_ACCESS_AUD` and `OWNER_EMAIL` as Worker
secrets. Runtime `ctx.access.getIdentity()` and audience are checked per
protected request. Never enable Access's billing onboarding absent approval.
There is no automatic fallback between providers.

Attach a dedicated, non-public KV namespace as `OWNER_REPORTS`. No public
listing, service worker, CORS sharing, public CDN cache, request logs containing
content, or client-side report token. Validate the login itself before adding
owner data. All responses including errors are `private, no-store`, with separate
CDN no-store headers and `no-transform`, preventing host-level automatic script injection. If a Cloudflare Web Analytics rule still rewrites HTML, disable its RUM only for this exact dedicated host, not unrelated public sites. The private report iframe uses pinned hashes of the
reviewed chart scripts; the data is inserted as escaped/inert JSON.

[Access configuration](https://developers.cloudflare.com/workers/configuration/cloudflare-access/)
· [KV read consistency and limits](https://developers.cloudflare.com/kv/platform/limits/).

## Build from an existing trusted metrics run, without uploading

Run from repository root with Python 3.11+ and Node 20+. Include the isolated UI
change in `apps/owner-analytics-ui` and the existing Star app chart scripts.
Use a private temporary directory outside the checkout; none of these outputs
belong in Pages, a public branch, a PR artifact, a workflow log, or a client bundle.

    umask 077
    python3 -m scripts.owner_dashboard.bundle --render /private/metrics-render --output /private/new-generation
    python3 -m scripts.owner_dashboard.publish /private/new-generation

Required: trusted producer's `snapshot.json` and `history.json`. Hidden/private
archives and local folders are never globbed. A changed metrics schema aborts
instead of publishing unexpected fields. Optional `--extra KEY=/private/data.json`
accepts explicit aggregate reports only, never credentials.

| Visible module | Data available to this component |
| --- | --- |
| Summary/atlas/models/traffic/downloads/download slots/star trends/calendar | Protected report using current metrics and 3 original Star app chart libraries. |
| Git | UTC daily default-branch commit counts. Local workspace paths, commits and author identities are not copied. |
| Forks | Snapshot's observed total; not a list of accounts or complete history. |
| Reconciliation | Difference between two comparable samples; not presented as the entire day's result. |
| Website | Optional `--extra cloudflare=…` can consume the standard Cloudflare collector output. Only daily per-host requests/HTML/visits/host UV are projected; no raw paths, IP, zone-wide UV mislabeled as per-host. |
| Search/download | Optional `--google-export` accepts a *Google-only* structured export from Star App. It projects GSC property daily totals (not query rows; Pacific time) and GA4 download-click counts (property timezone). It never reads Keychain or reuses a Mac OAuth token. No background data source means no fabricated figures. |
| Download sources | `--extra download-sources=…` takes PR149's collector schema (website, legacy, readme), not Release download counts. No public proxy for the report token. |

Unavailable data is omitted from the manifest, not shown as zero. Default JSON
paths `/api/v1/snapshot` and `/api/v1/history` are owner-only. Every report
resource lives on the same private origin as its UI. One generation uses at
a bounded set of core values plus one pointer and the Cloudflare history
partitions described below. KV values are bounded to 24 MiB and encoded bulk
requests to 70 MiB per request. Two fixed storage slots retain the core
generations; metadata and pointer must identify the same generation, else 503. After an unsuccessful staging
verification the active generation stays the same. Edges can be briefly stale
while KV converges; do not fall back to public reports. Single publisher only
(use a serialized Actions concurrency group; do not publish concurrently from a Mac).
Wait for a reported ambiguous PUT result to be verified before retrying.

Enabling production writes intentionally requires `publish ... --apply`, the
fixed Cloudflare API host, a dedicated account/namespace pair (`OWNER_CF_ACCOUNT`,
`OWNER_KV_NAMESPACE`) and a server-side scoped `OWNER_KV_WRITE_TOKEN`. Keep these
in restricted CI secrets, never in the browser, shell history or public artifacts.
Build and validate first; read back each object's digest/metadata, then promote
the pointer and confirm it. A new namespace should be entirely empty.

## Cutover gates (not performed by the above)

1. Deploy the private Worker separately, with the selected owner-auth mode and
   exact one-person policy configured first. Anonymous GET/HEAD on the report, JSON, styles,
   the login alias and alternative hostnames must produce only the reviewed login
   or denial, never dashboard bytes. Wrong-account session denied; real owner
   login and authenticated dashboard data must work. Re-test anonymously after
   viewing an authorized report. Keep operators' real identities out of logs.
2. Migrate **both** the live macOS App and its export path off public `snapshot.json`,
   `history.json`, and per-run snapshots. Prefer the existing authenticated
   encrypted archive mechanism and test two sample dates. The App's native
   timer, offline rendering and a current install must still work. A Mac can
   keep local-only roster, working-tree and OAuth source details.
3. Adjust the collection workflow jointly with current download-attribution
   changes. Preserve the collected history in private storage / confirmed
   encrypted archive *before* disabling public writes. Never copy a complete
   render folder to a public branch or Pages artifact. Build a new public catalog,
   retaining only release identity/count/version info needed by downloads:

       python3 -m scripts.owner_dashboard.public_stage --snapshot /private/metrics-render/snapshot.json --output /tmp/new-public-site --owner-url https://YOUR-DEDICATED-HOST/

   Use the existing supervised public library metadata/preview cache adjacent to
   the staging location. Only upload this new, validated directory. Missing
   routes/catalog on the public site, missing backups, or absent private auth
   are release blockers. Ensure source attribution/Release fallbacks still work.
4. In the *current* public Pages/data-branch/main views and README, replace the
   dashboard/metrics JSON/traffic and visitor SVGs and raw data links; handle
   `runs/<id>/<attempt>/snapshot.json` specifically, not just the root alias.
   Keep published release badges public. Skip sensitive artifacts entirely or
   use approved encryption; never upload private plaintext to Actions artifacts.
   Do not rewrite public Git history or invalidate released download URLs.
5. Verify public subject pages/downloads/attribution, the historical `/analystic/`
   and `/stats.html` redirect, known old JSONs/alternate domains/Worker preview
   aliases, sampled old raw paths, the real owner and an unrelated browser
   session. Only then call the new data private. Already public commits, caches,
   previously downloaded public snapshots and externally archived copies cannot
   be revoked by changing a view or a branch's HEAD.

Tests:

    PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests/owner_dashboard -v
    node --test deploy/owner-dashboard/worker.test.mjs
    node --test apps/owner-analytics-ui/tests/browser.cjs

Local fixtures or layout tests cannot prove that the production identity provider, real owner
sign-in, remote rollout or data producers have been provisioned.

## Collector / App mode gates

Unset `OWNER_DASHBOARD_MODE` = legacy (existing live behavior). `stage` runs a
parallel private publication and still leaves the public App endpoints working.
`private` stops publishing detailed plaintext. Once the private latch exists
on the data branch, unset/legacy/stage is refused. Never re-run a historic
workflow from a pre-guard commit: old code cannot enforce a marker it does not
know about. Use a fresh dispatch on the latest protected main instead. Limit
Actions/branch-management permissions to the owner/approved CI; a repository
administrator can always manually override this project-level gate.

Before `stage`, provision and test the chosen owner identity provider against **synthetic** data with the
correct owner and an unrelated session. Set `OWNER_WEB_AUTH_PROVIDER=github` (or approved `access`), `OWNER_WEB_AUTH_VERIFIED=1`, exact
`OWNER_ALLOWED_DASHBOARD_HOST` and matching `OWNER_DASHBOARD_URL` only after
the chosen unoccupied domain and single-owner policy are verified. No host is
silently registered. Anonymous GET/HEAD /login-or-deny checks run each stage
and private collection. `private` additionally requires
`OWNER_APP_ARCHIVE_VERIFIED=1`, `OWNER_HISTORY_BACKUP_VERIFIED=1`, a real
previous encrypted artifact pointer, retirement of tracked main fixtures, and
encrypted historical run coverage. Every gate is opt-in; never set flags
based solely on local tests.

Each run outside legacy mode produces a 3-day standard GitHub Actions artifact
(`owner-app-metrics-RUN_ID-ATTEMPT`), ZIP root containing exactly:

- `latest-owner-dashboard.html.gpg` – original native-compatible catalog-free HTML.
- `latest-owner-snapshot.json.gpg` – complete snapshot.
- `latest-owner-history.json.gpg` – complete rolling history.

The three members use the existing provisioned GnuPG credential; each is
decrypted and compared locally before upload. The app uses its already authorized
GitHub read path and its existing local decryption path. Small
`project-metrics:latest-owner-bundle.json` contains version, positive
`artifactId`, `runId`, `collectedAt`, uploaded ZIP `sha256`, normalized JSON
`historySha256`, exact decrypted original history file bytes `historyFileSha256`, the verified `dashboardURL`, and optionally the prior artifact
ID. Verify ZIP digest before opening and accept only the three fixed names.
Owner mode never treats an unverified login document or an expired artifact as
statistics. The private KV retains the exact last history beyond the 3-day
artifact expiry; collection restores only a checksummed match, never an empty
or stale replacement.

Per run, `runs/ID/ATTEMPT/owner-snapshot.json.gpg` holds the small current
sample, current slot values and history windows used by the native exporter.
The complete rolling histories aren't recommitted to Git as randomized
ciphertext three times per run. A staged run additionally migrates and compares
up to 24 old samples, controlled by `OWNER_MIGRATION_BATCH` (1–100). Old
plaintext is not retired without comparable encrypted samples. Retiring files
from HEAD does not revoke their old public Git commit IDs or third-party copies.

Only once both real clients and recovery are proven, prepare a separate
cutover PR with the harmless replacement files from:

    OWNER_ALLOWED_DASHBOARD_HOST=YOUR-DOMAIN python3 -m scripts.owner_dashboard.retire_main --output /private/new-overlay --owner-url https://YOUR-DOMAIN/

Review the overlay: it replaces known static performance artifacts with inert
stubs and public catalog fixture metadata, removes detailed graph/raw links in
README, and keeps public download badges, published materials, metadata and
public release identities intact. It removes the old timestamped download seed records only after the true complete private history has been verified. It does not edit the checkout or any server.
Merge and confirm these reviewed replacements before switching to private.
Full historical copies already published remain retrievable from past commits.

### Faster exact historic backup / privacy cutover

The incremental `--limit 24` path is a compatibility fallback, not a
requirement to wait for 54 scheduled jobs. The fast path is an authorized,
resumable offline backup and native-sample prebuild. A snapshot compilation of
1,297 legacy runs was about 14.8 GB *uncompressed*; do not materialize that
plaintext on disk. Check available space before creating durable encrypted
output. The local tool reads one original Git blob at a time, writes only
encrypted part archives, encrypted compact companions, and a non-sensitive
inventory receipt; it verifies Git blob identity, SHA-256 and **full plaintext**
read-back against each immutable original. Store the completed encrypted folder
in the owner's chosen private location, keep a second owner-approved backup
where appropriate, and retain the existing GnuPG passphrase. Never upload the
original JSONs, key, report, or bulk backup to public Git/Pages. Even though
source data was already public, local privacy still applies. No key is read
from the Mac Keychain automatically.

1. Complete synthetic authorization and a real dual-write and App validation. Run
   `python3 -m scripts.owner_dashboard.bootstrap inventory` to inspect metadata
   only. Prefer an uninterrupted backup: pin the source and subsequently use the
   incremental extension below. Only if writers cannot be coordinated for the
   very last install/cutover window, explicitly set `OWNER_BOOTSTRAP_FREEZE=1`
   **with owner approval**, wait for in-flight Actions to finish and refresh
   `origin/project-metrics`. This pauses *new* project metrics jobs; public
   downloads and the last good reports remain available. Do not silently pause
   collection or rerun workflow code from an older commit.
2. On the owner's Mac, provide the existing archive passphrase through the
   trusted local credential mechanism (never type it into a command line or
   commit). On the already authorized Mac, set `OWNER_BOOTSTRAP_USE_NATIVE_GPG=1`
   so only GnuPG opens the exact same existing credential as the installed App;
   the helper never opens or copies it. Set `OWNER_BOOTSTRAP_RESERVE_GIB=9` for
   a hard disk reserve. Outside the repository (0700 folder, plain data in RAM):

       python3 -m scripts.owner_dashboard.bootstrap build --output /private/owner-legacy-backup
       python3 -m scripts.owner_dashboard.bootstrap verify --output /private/owner-legacy-backup

   `build` resumes the same pinned immutable revision and chunk size after an
   interruption. After fetching the next immutable ref, `bootstrap extend
   --output … --ref NEW_REF` encrypts only append-only new runs and rechecks
   the prior ciphertext digests against the already verified sealed receipt;
   the following full `verify`/`install` rechecks all bytes. Earlier runs
   changed/reordered or a different source inventory must be reviewed; the
   cutover gate refuses a newly added or altered run. Read-back decrypts and
   verifies every full chunk, every per-file digest, every native sample, and
   the encrypted proof; it does not treat mere presence of a file as proof.
3. Create a separate detached data-branch worktree at that exact ref, then run
   `bootstrap install --output … --data-worktree …`. This **only copies** verified
   encrypted compact run samples and an encrypted `owner-legacy-backup-proof.gpg`;
   it does not push or delete anything. The coordinator reviews the change,
   commits/pushes **only** those ciphertext files to the existing data branch
   without force, and verifies the remote inventory/owner restore. The full
   exact backup remains in the owner's authorized private location.
4. Prepare/merge the separately reviewed main retirement overlay once the
   owner-only web page, native App and new public catalog have all passed live
   verification. Configure `private` and the confirmed flags, release the
   temporary freeze, dispatch a fresh main-branch collection. Before any old
   HEAD snapshot removal, the workflow verifies the proof was decrypted with
   the existing owner key, the complete source path/Git-blob inventory checksum
   matches, each current run has its encrypted native companion, and the main
   repository no longer serves its old detailed fixtures. A missing/mismatched
   backup, policy, local client or public projection is a stop, not permission
   to erase or to resume public writes. If a previous pointer cannot be recovered
   from its artifact/KV, restore the **exact** bytes from the confirmed owner
   backup, verify against its manifest, then resume; never fill a gap with zeros.

### Real encrypted App rehearsal **before staged publication**

The existing `project-metrics.yml` is registered on main and has
`workflow_dispatch`. The existing `STAR_ROSTER_PASSPHRASE` is restricted to the
`github-pages` environment whose branch policy permits **main only**. Do not
copy/move the secret or widen that branch policy. After passing the approved
fictional-data identity gate and exact code CI, merge the implementation with
**legacy publishing still selected** (no stage/private flags, no public retirement).
The read-only rehearsal intentionally reuses the protected environment on
main. The rehearsal job allows only `workflow_dispatch` on exact main; its
individual permissions override the workflow's normal write grants with
only `contents: read` and `actions: read`. The environment is used only to
obtain the existing archive credential. No Pages action, publishing permission,
ID token, KV writer token or git push is present in this rehearsal job.

After the ordinary main collection finishes, set the exact reviewed merged
main commit as `OWNER_REHEARSAL_APPROVED_SHA` and confirm the verified auth
provider variables. Dispatch only:

    gh workflow run project-metrics.yml --repo CHNragdoll/anki-pipeline --ref main -f owner_validation_only=true

The ordinary update job must display **skipped**. The rehearsal reads only a
single pinned already-public legacy snapshot/history/HTML by SHA (refuses a
private-latched branch), seals/round-trips three exact members and uploads
two 1-day artifacts: the encrypted App bundle and its tiny `validationOnly`
pointer. That pointer deliberately omits `dashboardURL` and
`previousArtifactId`: it must not activate the live native app or restore a
production history checkpoint. It never writes `project-metrics`, calls the
website download endpoint, deploys Pages, or uploads plaintext. Native QA
consumes the pointer only in an isolated audit, never production UI state.
Validate owner ZIP checksum, raw history digest, actual native chart data,
login denial and offline fallback; remove the temporary approval SHA afterwards.

If the protected environment lacks the existing key or rejects the approved
main run, or a runner cannot verify the private gate, stop. Do not broaden
branch policy, create new environments with the secret or substitute an
ordinary production workflow. Local-only real or synthetic fixtures do not
prove the hosted rehearsal. Only after the actual native artifact works may
the owner explicitly enable the separately gated stage dual-write.

Use `python3 -m scripts.owner_dashboard.synthetic --output /private/new-fake-generation` for first sign-in. It only uses fixed year-2000 fictional counters, labels its HTML as a test, and does not accept real input files. Run the default publish validation; use the deliberate publisher apply mode on the separate private namespace only after the empty verified-auth gate is in place.

## Restoring complete owner-local and historical reports

This is a **separate, reviewed private import**, not part of public Pages.
A fixed private KV namespace may contain GPG-encrypted supplementary source
objects at `owner/v1/local-import/{google,operational,historical}-v1.gpg`.
Those keys and the fixed `owner/v1/local-import/manifest-v1.json` (version,
exact SHA-256, byte length and fixed key for each source) are **not** Worker
routes and never serve raw import objects to browsers. Upload the owner-
authorized ciphertexts first, read back and verify each byte/hash,
then write and read back the manifest last. Do not write plaintext, keys,
personal messages, credentials or arbitrary input locations.

The protected CI job explicitly selects `OWNER_LOCAL_IMPORT_REQUIRED=1`
only after real identity, real baseline chart data, encrypted source
readback and the reviewed implementation have been validated. It uses
the existing scoped KV token and protected GPG archive credential to
authenticate/decrypt inside the runner. It verifies the complete import
manifest, projects typed v2 tables and native chart context, recovers any
unrepresented run from its existing encrypted per-run archive, then merges
prior verified v2 reports and the new collection. Missing/corrupt source,
unexpected data, invalid dimensions or capacity failures never replace the
active generation with partial or fabricated statistics. Once a generation
with `historyImportVersion:1` is active, the publisher refuses to downgrade
or omit the imported history.

Imported coverage includes all observed prior project snapshot/Fork/Star
runs and existing complete roster-change observations, official committed
main and metrics branch history, historical Cloudflare aggregate dimensions,
owner-authorized Google Search Console and GA4 reports (per actual site,
including the legacy study-room property), and the recorded local operation
categories/timestamps but **not** log messages, local file paths, tokens,
Keychain contents or unrelated temporary refs. Incomplete roster runs,
Google suppressed query rows and absent provider dates remain explicitly
unknown. The source-v1 exact event expansion never assigns clock times to
old date-only data; optional interval Unknown is validated as a real aligned
counter residual, not an additional measured source. Active attachment direct
links are whitelisted using the current published manifest only.

The existing 24 MiB compressed KV value and explicit row budgets are
hard safety limits, never silently truncate measured historical records.
Should later data exceed a budget, preserve the previous verified
generation and implement a reviewed lossless partition rather than
claiming partial data is complete. Keep the encrypted archival sources and
backups unchanged. `chart-context` and `activity` are authenticated parsed
reports, not credentials or raw private KV access.


### Lossless Cloudflare archive partition transport (v3)

The former 200,000-row v2 report safety limit was reached in production. The
Cloudflare report is now assembled from its verified v2 predecessor and the
same immutable encrypted history import. No observed row is dropped to satisfy
a cap. Exact duplicate observations are canonicalized independently of JSON
field order; definitive daily/hourly/UV rows retain the original replacement
semantics. Other reports keep their existing safety limits.

Dense dimension history is partitioned by collection day and at most 25,000
rows per gzip object; small daily/hourly/UV tables stay inline to minimize KV
writes, and grow into month-based chunks when needed. Content-addressed
immutable objects are staged at `owner/v1/cloudflare-parts/<sha256>`, and
unchanged objects are verified/reused rather than rewritten. Each new part is
read back and checked before the core A/B pointer can advance. Existing v2
history is read directly and migrated on the first successful v3 publication.
The browser retrieves only parts listed in the active generation's manifest
through the same owner gate; missing, stale or malformed parts fail closed.
The full table filters, charts and row counts remain available.

**Rollout order:** deploy the backward-compatible owner-dashboard Worker
first (preserving all auth variables, bindings and secrets), verify old v2
and unauthenticated denial including `/api/v1/cloudflare-part/<hash>`, then
merge/trigger the revised collector. Verify its real run, private dashboard
charts and full historical counts before declaring recovery. Do not roll back
to a v2-only collector after the v3 pointer is activated; the publisher rejects
a downgrade. No public Pages paths or Release links are changed.

The original encrypted source archives remain unchanged. The fix removes the
single-report row budget, not the provider's physical storage or request quotas.
The immutable parts are not automatically garbage-collected in this change;
monitor namespace usage, and only garbage-collect unreferenced hashes after
verified backup, staged-generation and current/rollback manifest retention
checks. Each individual part and write request remains bounded. Historical
failed cycles may have unavailable exact samples, which are never invented.

## Public announcements (separate owner mutation)
See [announcement center and deployment](../../docs/ANNOUNCEMENTS.md). Only the
exact JSON endpoint accepts an authenticated same-origin POST; it never reads
private report KV, never reuses the OAuth identity token, and only creates a
single-file candidate/PR through a dedicated least-privilege GitHub App. The
protected main branch and required checks remain mandatory.
