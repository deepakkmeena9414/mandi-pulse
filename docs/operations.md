# Mandi Pulse operations

## Owner setup

1. Enable repository Actions. Deploy the Mumbai proxy and set the Actions repository variables `AWS_CAPTURE_ROLE_ARN` and `CAPTURE_PROXY_URL` before merging the capture workflow into `main`. [AWS deployment](../infra/aws/README.md#deploy)
2. In **Settings → Pages → Build and deployment**, set **Source** to **GitHub Actions**. Keep the `github-pages` deployment environment restricted to `main` if branch restrictions are configured.
3. Set the repository Actions secret from an authenticated GitHub CLI checkout. Enter the key at the prompt.

   ```sh
   gh secret set DATA_GOV_IN_API_KEY
   ```

4. Keep release immutability enforcement disabled for this repository. The publisher appends new assets to each month's releases and leaves uploaded records and receipts in place.
5. Run **Deploy Pages** on `main` if the merge deployment ran before Pages was enabled. Run **Capture mandi data** once on `main` and check `data/v1/latest.json` and `data/v1/health.json` after Pages deploys the capture. Verify the proxy and both scheduled slots before removing the Mac runner. [Proxy verification](../infra/aws/README.md#verify-after-merging-to-main)

6. Enable **Private vulnerability reporting** in repository security settings and check the private report form from the Security tab. Use the repository’s CodeQL workflow for advanced setup, with GitHub’s default CodeQL setup disabled if it was enabled. Confirm the first CodeQL, Dependabot and high-severity dependency review runs on GitHub. [Private reporting setup](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/configure-vulnerability-reporting/configure-for-a-repository)

## Triggers and permissions

Deploy the separate Mumbai IST dispatcher with all schedules disabled. Follow the owner activation sequence and verify both targets before enabling Scheduler. [IST dispatcher runbook](../infra/aws/dispatcher/README.md#deploy-and-activate)

| Workflow | Triggers | Token permissions |
|---|---|---|
| CI | Pull requests and pushes to `main` | `contents: read` |
| CodeQL | Pull requests to and pushes to `main`, and Mondays at 03:23 UTC | `contents: read`, `security-events: write`, `actions: read` |
| Capture mandi data | Pilot cron at 07:15 and 17:15 IST, optional slot fallback at 07:15, 16:15 and 22:15 IST, and dispatch on `main`, on GitHub-hosted Ubuntu | `contents: write` for Release assets and `id-token: write` for AWS OIDC in the capture job |
| Deploy Pages | Pushes to `main`, completed captures on `main` that saved a bundle, and manual dispatch on `main` | The revision job uses `contents: read` and `actions: read` to verify main and the saved-bundle marker. The build job uses `contents: write` to store verified shell/data pairs and operator decisions in monthly Releases, and `pages: read` for the origin URL. Only the incident job has `issues: write` for the release-budget issue. The deployment job uses `pages: write` and `id-token: write`. |
| Watch published data freshness | Every three hours at minute 47 UTC and manual dispatch on `main`, on a GitHub-hosted runner | `contents: read`, `issues: write` |
| Report capture result | Completed capture on `main`, on a GitHub-hosted runner | `contents: read`, `actions: read` for the workflow and attempt's step metadata, `issues: write` |

Capture runs wait in a single Actions concurrency queue. Each run restores the previous public bundle and relevant raw revisions, queries the exact IST arrival date, screens the rows, archives complete revisions, and uploads a new bundle. The live pilot and slot collection steps use the masked data.gov.in secret and temporary AWS session credentials. If the role assumption fails, inspect the role ARN, OIDC audience and trust subject. An upstream failure after role assumption appears in the collection result and in the proxy's CloudWatch status logs. A failed or partial pilot collection retains the previous manifest, uploads the changed health when storage is available, and leaves the capture run marked failed. Pages can then deploy that health alongside the last complete prices. Use `attemptedAt`, `targetDate` and `nextAttemptAt` in health to distinguish a late run from a failed attempt. Attempt timestamps are UTC. Keep the pilot cron and `scheduleIST` in `config/coverage.json` aligned. The primary slot clock and fallback delay are in `config/capture-schedule.json`. [GitHub Actions concurrency](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)

The collector retries timeouts, connection errors, truncated HTTP bodies, HTTP 408 and 5xx with 2, 4 and 8 seconds of backoff. HTTP 429 uses 30, 60 and 120 seconds. A longer valid `Retry-After` takes precedence up to 120 seconds, and a server request to wait longer ends that attempt. Each page gets at most four requests. A pilot capture has an 80-request budget and a 30-minute workflow timeout.

### Two-feed slot mode

The pilot remains the default. A dispatch with `scheduled_slot_ist` selects slot mode and shows the same IST key in the Actions run title as soon as GitHub accepts the run. Use an exact reviewed primary time with seconds and the `+05:30` offset. A manual shadow run can select `capture_mode=slot` with both arrival date and slot blank. It resolves the most recent primary slot using the job clock. Slot runs use the IST date when the job starts and recheck it before collecting daily rows. The pilot bundle continues to be served on Pages alongside the slot attempt health.

Set the Actions repository variable `CAPTURE_MODE=slot` at cutover to route the GitHub crons through the slot journal. The 07:15, 16:15 and 22:15 IST fallback checks resolve the corresponding primary slot. The retained 17:15 IST cron can retry the afternoon slot. A satisfied slot skips restore and AWS role assumption. The additional crons skip collection while the repository uses daily mode. Configure and enable the Mumbai clock through the separate owner activation procedure. [Dispatcher activation](../infra/aws/dispatcher/README.md#deploy-and-activate)

Check `data/v1/health.json` for `slotHealth`, `sourceAttempts` and `captureHistory`. Source attempt health is keyed by feed and target date. Admitted historical corrections replace the affected date's prices and reporting evidence while preserving reports from other dates, a newer active date and the live attempt status. A queued run has a title before it has runner health. The early slot can finish with a valid yesterday final and an empty daily result. Later empty daily results remain retryable. A slot that misses its IST date stays incomplete with `missed_slot_date`. An admitted historical repair and a successful daily check for the new date are recorded independently by source and target date. For an incomplete slot, `nextAttemptAt` includes the next eligible GitHub retry when `CAPTURE_MODE=slot`. The history summary counts observed dates in the 30-day window ending at the newest promoted date.

The public v1 prices come from the dated receipt used for that day's capture time. The winning feed, commodity code and market or state scope must pass the registry's comparable-unit review for the quote date. Reporting presence is projected separately, so a reporting-only mandi can still be the nearest covered mandi. Quotes from other receipts, including daily-only lots on a historical final, stay in the shadow merged day and replay checkpoint with their original capture times. Unverified prices stay in the source archives and the shadow replay. V1 supports one capture time per date.

The monthly `capture-control-YYYY-MM` Releases hold append-only journal snapshots, merged-day shadow files and versioned replay checkpoints. The runner saves a reservation before it assumes the capture role. A finished job reclaims unused calls. An interrupted job keeps its reservation charged. Slot budgets allow 32 full pages and 80 requests per feed/date, 160 proxy calls and up to 24 minutes of fetching per job, and 480 reserved or used calls per IST day. The monthly response allowance charges each call at the proxy's 4.4 MB maximum and suspends new work at 17 GB. An unreadable journal stops slot captures. Preserve existing journal assets while investigating budget and storage failures.

To roll back one run, dispatch **Capture mandi data** with `capture_mode=daily`. To return automatic capture to the pilot, clear `CAPTURE_MODE` or set it to `daily`, disable the Mumbai schedules through the dispatcher runbook and inspect queued runs with slot titles. Keep the source archives and control Releases for later replay. Use the existing known-good bundle procedure if Pages also needs rollback. [Dispatcher rollback](../infra/aws/dispatcher/README.md#deploy-and-activate)

## Freshness and failure alerts

- **`data-stale`** tracks what Pages serves. The watchdog reads `data/v1/latest.json` directly, validates the public v1 pointer, and fetches the referenced catalogue to verify its release identity. It checks the most recent scheduled IST slot with **four hours of grace elapsed**. A live fetch must be at or after that slot and its arrival date must be at least the slot's IST date. With the current schedule, checks expect the morning slot starting at 11:15 IST and the evening slot starting at 21:15 IST. For instance, at 06:00 IST the expected slot is still the previous day's 17:15. The issue appears on the next watchdog run after the grace window and may arrive later if GitHub delays its schedule. A seed or late backfill with an older arrival date cannot satisfy the slot. An invalid pointer or an unavailable or mismatched catalogue fails the watchdog job and leaves any current issue open.
- **`capture-failed`** tracks capture workflow errors. The workflow reports live success, verified archive recovery, no-op or failure. The reporter orders attempts by completion update and checks preceding attempts when a no-op or recovery rerun replaces the earlier result. A later verified live success closes a scoped incident for the same daily arrival date or primary IST slot, even when the run listing also contains an older failure for a different slot. A verified live rerun can also resolve its own setup failure when setup stopped before recording scope. No-ops, archive-only recovery and unavailable outcomes leave live incidents open. [GitHub workflow attempt API](https://docs.github.com/en/rest/actions/workflow-runs#get-a-workflow-run-attempt)

A capture-triggered Pages build requires a successful **Confirm capture bundle saved** step on the triggering run attempt. A failed capture can qualify by saving updated failure health. Skipped fallback runs leave the served release in place.

Both workflows use the automatic `GITHUB_TOKEN` and create their incident labels on first use. Each maintains one open bot-managed issue for its label. The watchdog includes the latest public capture run's status when available. Inspect that run and the Mumbai proxy logs, then dispatch **Capture mandi data** on `main`. If capture succeeds and freshness stays overdue, check **Deploy Pages** and the public manifest. Dispatch **Watch published data freshness** to recheck immediately. [Proxy verification](../infra/aws/README.md#verify-after-merging-to-main) · [GitHub schedule behavior](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

## Retire the Mac runner

Once a hosted live capture and both scheduled slots have succeeded with the Mac offline, open **Settings → Actions → Runners** in the repository. Select the runner labelled `india-capture` and choose **Remove**. On the Mac, run these commands from that runner's installation directory:

```sh
./svc.sh stop
./svc.sh uninstall
```

Run the `./config.sh remove --token …` command shown by GitHub for that runner and confirm it disappears from the runners list. Keep the short-lived removal token out of logs and evidence. [Remove a self-hosted runner](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/remove-runners)

## Manual capture and recovery

Run **Actions → Capture mandi data → Run workflow** and select `main`. A blank arrival date uses the current IST date when the job resolves its target. Enter `YYYY-MM-DD` to retry a specific date, including after midnight. The upstream may no longer serve older dates.

```sh
gh workflow run capture.yml --ref main
gh workflow run capture.yml --ref main -f arrival_date=2026-11-29
```

1. Check the capture run and its Release bundle name. Compare `data/v1/health.json` with `data/v1/latest.json`. For an upstream failure, expect the attempt status and reason in health and the previous release ID in both `lastComplete` and the manifest. Fix the cause and dispatch the appropriate date again. Save the run URL, public release ID, outcome and `nextAttemptAt` for the first hosted run and recovery rehearsal.
2. If raw records and receipts were uploaded before a bundle upload failed, dispatch **Capture mandi data** with the original `arrival_date` and **recover** enabled. Select `capture_mode=slot` when the date has an admissible source-aware receipt or `capture_mode=daily` when it has pilot receipts only. Slot recovery verifies the stored hashes and counts, applies the historical admission checks, and replays eligible legacy daily receipts for the same date to retain their lots and reporting presence. It preserves live failure health and the original capture times. It works after midnight through archive restore and uses no AWS role or upstream API key. A target outside the serving window is verified in the archive and leaves the current bundle in place. Use a live retry for the same slot or date to verify recovery of a live incident. If the bundle already exists, dispatch **Deploy Pages** on `main` with the bundle input blank. Check the deployment URL and both JSON endpoints afterward.

   ```sh
   gh workflow run capture.yml --ref main -f arrival_date=2026-11-29 -f recover=true
   gh workflow run capture.yml --ref main -f capture_mode=slot -f arrival_date=YYYY-MM-DD -f recover=true
   ```

3. For a Pages rollback, take the full `pages-YYYY-MM-<sha256>.zip` name from the `pair` field saved from a **successful, verified** deployment's `data/v1/retention.json`. Its monthly Release contains the exact shell and the active data pointers for that build. Set `PAIR` to that filename and dispatch on main.

   ```sh
   gh workflow run deploy.yml --ref main -f bundle="$PAIR"
   ```

   The workflow records a pin or clear decision once per dispatch, before attempting the restore. Pushes, captures and reruns use the newest decision by workflow run ID. A failed rollback keeps the pin for the retry. Verify the public retention record's `pin` and each pinned schema's pointer and matching `health.lastComplete`. A pilot-only rollback withdraws v2 latest and health. The displaced v2 immutable paths stay available to open tabs. Check the pilot's `deploymentNote` for `operator_rollback`. Open the known-good shell in a clean profile and fetch a retained shard and hashed asset from a previously opened tab.

4. After the corrected shell and capture pass their gates, clear the pin and redeploy in one dispatch. Leave the bundle input empty. Verify the new public pair, an empty `pin`, the compatible predecessors and stable health. Close the open `release-budget` issue after confirming recovery.

   ```sh
   gh workflow run deploy.yml --ref main -f clear_pin=true
   ```

## History and Pages data contract

GitHub Releases named `data-archive-YYYY-MM` store raw assets named `YYYY-MM-DD-<records-sha256>.json.gz` and receipts named `YYYY-MM-DD-capture-<receipt-sha256>.json` by IST arrival month. Both receipt formats link to their raw asset by `recordsSha256`. V2 also records the source, resource UUID, adapter version, upstream tokens, expected and received totals, page size and capture kind. Identical raw rows for the same day reuse a raw asset, even after the source version changes. Daily mode publishes and manually recovers from v1 daily receipts. Slot mode archives source-aware receipts and keeps serving the pilot projection with the existing v1 publisher. [ADR 0002](adr/0002-dated-history.md) · [ADR 0010](adr/0010-two-feed-capture-and-schedule.md) · [GitHub Releases limits](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases#storage-and-bandwidth-quotas)

Archive restore requires `site/data/v1/latest.json` to establish the active date before it downloads history. It downloads receipt metadata first across the requested months, stages files inside the archive, and verifies raw hashes and receipt counts before installing files. Uploads commit raw assets first, then receipts, then the Pages bundle. After a raw-only upload, retry the capture. The verified raw asset can be reused when the completed receipt has the same rows. After a receipt upload, a matching source probe can reuse the latest live receipt for that source and day with its original fetch time. To roll back slot capture, return to daily mode and retain the monthly assets. Use the last known-good v1 bundle if the public release needs rollback. Keep the dual-format reader for mixed archives.

Each `bundle-YYYY-MM-<run-id>-<run-attempt>.zip` contains the active pilot and its preceding stored release when available. The release helper also accepts MP-42's site-shaped output through `save --v2-stage STAGE` or a combined input tree. A staged v2 contributes its active revision and matching stable health. New capture ZIPs and content-addressed Pages pairs include `bundle-inventory.json` with SHA-256 for every payload object. Pre-carry pilot ZIPs omitted the receipt list used to derive their release IDs. Restore verifies the downloaded ZIP against its monthly Release SHA-256 and checks each revision’s shard scopes and provenance links. Carry-forward revisions retain their content-hash check, including when an older release shares the ZIP. Only the shell and public data enter the Pages artifact.

The serialized deploy workflow checks the queued main SHA and capture marker. It builds the selected shell, restores the latest capture at assembly time and prepares the site in a temporary directory. Rollback restores the archived shell instead. The served retention record identifies the active and preceding IDs for each schema. Each referenced monthly bulk asset is downloaded once per preparation. During the first migration, range reads inspect the central directories of older pilot ZIPs for IDs in the pre-bridge deployment index. Only a matching asset is restored. The first deployment also recovers the live shell listed in `sw.js`, verifies its file digests and retains its hashed assets for open tabs. A missing or changed file blocks the deployment. Stable pointers, release identities, object digests, shard scopes and the worker's shell inventory must agree. Family totals, immutable revision totals, retained site totals and the planned sunset appear in the run summary. A monthly `deployment-<sha256>.json` asset preserves the retention inventory and sunset. Its digest must match the public record to identify a served deployment. A failed restore or gate keeps Pages on the previous artifact and opens one `release-budget` issue. Equal shell, data, health and retention state skips the artifact upload. The job rechecks the origin before deployment. Rerun **all jobs** after a race or an expired assembly, including when a served stable pointer is missing from the retention record.

For open tabs, `data/v1/retention.json` lists displaced shell pairs in `recentShells`. Each entry names the Release ZIP in `asset`. Its UTC `until` is 48 hours after the latest allowed rollout time. Assembly retains every listed shell’s hashed assets up to that deadline and keeps the actually served predecessor (`previousShell`) until a different shell replaces it. Data-only deployments and retries preserve the deadlines. An assembly that only changes retention still publishes the updated artifact.

When upgrading a record without `recentShells`, assembly gives any `previousShell` a full window from migration. Independently, `legacyAt` starts a 48-hour window for recovering the legacy shell. Assembly identifies the first bridge record in the monthly Release by matching its pair to the initial pilot in the served deployment history and checking that the record has no displaced pilot. If that record is missing, recovery stays pending. When available, assembly follows its verified predecessor link. Without a link, assembly excludes the bridge ZIP and first looks for a single Pages ZIP uploaded between `trackedSince` and the first record. If that search yields zero or multiple ZIPs, assembly includes earlier uploads and requires exactly one candidate overall. Recovery verifies the record’s content address, both pair inventories, the pilot identity and the legacy worker’s file digests.

If a download fails or the archive evidence is missing, ambiguous or invalid, assembly logs `Skipping legacy shell recovery` and publishes only verified pairs. The retention record’s `legacyRecoveryUntil` field keeps recovery pending until the original `legacyAt` plus 48 hours. Later deployments retry within that window. Success clears the field and retains the recovered pair through its original window. At expiry, assembly clears the field without retrying.

**Pilot and bridge controls**

- Leave `PAGES_PROMOTE_V2` unset for the pilot. Setting it to `true` builds the shell in Vite’s `national` mode and gates the assembled Pages artifact. Promotion requires staged v2 data and MP-49's offline cold-journey checker at `scripts/ci/nationwide-budget/check_deployment.py`. The checker receives `--site SITE --report FILE`. It must produce a JSON array of observed foreground waterfalls. Each row has `language` (en/hi), `width` (320/430), `selection` (typical/largest), `user` (new/saved), state, district, crop and an ordered `requests` array of project-relative paths. The bridge measures the emitted files for every scenario. A missing checker or failed gate holds the deployment. MP-47 currently saves its checkpoint and merged day after the pilot capture ZIP. The slot producer still needs to supply MP-42's staged tree to this interface.
- Record pilot deployments before dual rollout. Pre-bridge capture ZIPs carry data only. When migrating an existing Pages origin, allow 48 hours of inventoried pilot service and confirm that every required pilot release has an archived shell pair. From the first dual rollout, keep pilot pairs advertised during the preceding 48 hours and every pilot and changed shell subsequently served. The retention record uses a conservative rollout window for its timestamps. A delayed approval requires a fresh assembly if the deployment could finish outside that window.
- At cutover set `PAGES_FREEZE_V1=true` to keep serving the last complete pilot pointer and stable health with their original dates. The retention record names this snapshot in `frozenPilotPair`. Clearing a rollback pin while the freeze is active restores those cutover bytes. `data/v1/deployment-files.json` keeps its legacy active/predecessor shape. `data/v1/retention.json` records the extra pilot pins, both schema chains, paired assets and `bridge.sunset` in IST. Each pilot update, shell rollout, rollback or freeze change starts another minimum of 14 full days. V2-only revisions preserve the sunset.
- After the installed-v1/upgrade rehearsal, set `PAGES_BRIDGE_REHEARSED=true` and dispatch Deploy Pages with the pilot frozen. Extra pins become eligible at midnight IST on the recorded sunset date. The pilot's stable paths and active/served predecessor continue to resolve. Clear the rehearsal variable before a later transition. Monthly recovery assets remain available after Pages retention ends.

Before the first stored bundle, both workflows can build from `data/snapshots/2026-11-29.json` offline. The manifest and health's `lastComplete` report `captureKind: seed` with the original date and fetch time. The first capture run can retain that seed as history. A normal live capture is used once a live revision becomes active.

### Shadow history recovery (MP-36)

Restore the monthly raw assets covering both ends of the 30-date window. Use the admitted receipt inventory and pinned registry revision with `replay_window`. Supply older contributing dates when rebuilding older last-quote context. A verified Release-only checkpoint can supply receipt dispositions for already restored history. An inventory gap, missing required input or corrupt raw hash stops reconstruction. Keep serving the last good bundle and health while restoring inputs. A public v1 observation shard supplies one fetch time per day and lacks the receipt dispositions needed for this replay.

For shadow rollback, keep v1 selected, discard the derived checkpoint, and replay the admitted raw receipts with the corrected algorithm and intended registry. Compare changed dates, blocked lots, counts and receipt references before passing the rebuilt window to a shadow consumer. The current capture and deploy commands continue to serve v1. [Shadow API and schemas](../pipeline/README.md#shadow-daily-merge-and-replay)

## Public trust checks after deploy

- Open `/mandi-pulse/#/about` in a fresh browser profile before choosing a crop or district. Switch to Hindi and dark mode. Compare the data date, capture time and release ID with `data/v1/latest.json`. Check that the app build matches the first seven characters of the deployed commit.
- Check the same route offline once the service worker finishes installing. In a spare profile, open the app in two tabs and cancel, then confirm “Clear data on this phone” while offline. Both tabs should return to the first screen with the shell still available. Check that the app’s preferences, install dismissal and saved prices are cleared and that storage for other Pages projects survives. Reconnect to download prices again.
- Verify the two government links, OpenStreetMap attribution, both font licence files and all three issue forms. Check the Pages URL preview and 512 px icon.
- In DevTools, reload the built site with saved language and theme. Check there is exactly one CSP meta before the startup script and there are no CSP violations during Today, Settings, About, map, detail and offline reload. Check service worker registration and the same-origin data and font requests.

### Changing Content Security Policy

Edit the directives in `web/build/csp.ts`. The production build hashes the final inline script and injects its policy before the script. The service worker then fingerprints the resulting HTML and precaches it with the matching assets. Edit the script in `web/index.html` and rebuild so both hashes update. Keep resource allowances scoped to what each feature loads. The startup style block and inline dynamic styles use the style exception. The ranking pattern uses an embedded SVG image. The same-origin worker uses Cache Storage through the browser API. No separate source for Cache Storage or a `blob:` allowance is needed.

Run `npm --prefix web test` and `npm --prefix web run build`. Preview the production build and repeat the DevTools checks before deploying. Avoid hand-editing the generated HTML or using the Vite dev server to verify the policy. If a deploy blocks a required resource, diagnose the blocked URL and directive, correct the policy or feature and deploy a fresh build. The HTML meta policy cannot enforce `frame-ancestors` or CSP reporting.

## Offline rehearsal

From the repository root, use a fresh temporary workspace for the archive and public output.

```sh
python3 -m unittest discover -s pipeline/tests
python3 -m unittest discover -s scripts/ci
LANG=C ruby scripts/ci/check_capture_workflow.rb

mkdir -p pipeline/.tmp
work="$(mktemp -d pipeline/.tmp/rehearsal.XXXXXX)"
python3 -m pipeline run --date 2026-11-29 --offline data/snapshots/2026-11-29.json \
  --seed --archive-dir "$work/archive" --output-dir "$work/site"
cp "$work/site/data/v1/latest.json" "$work/prior.json"
DATA_GOV_IN_API_KEY= python3 -m pipeline run --date 2026-11-29 \
  --archive-dir "$work/archive" --output-dir "$work/site"
cmp "$work/prior.json" "$work/site/data/v1/latest.json"
```

The empty-key command exits 1 and records `missing_or_invalid_api_key`. Check that the manifest is unchanged and that `health.json` reports the failed attempt. The Release tests exercise restore, duplicate content, rollback and retained public health on fresh temporary runners using an offline stand-in for GitHub.

## Automate and Build evidence

| Date | Model and effort | Rationale | Usage at verification | Evidence |
|---|---|---|---|---|
| 2 Dec 2026 | `gpt-6.2-sol`, high | Review issue ordering across two runners, publication safeguards and which party pays the statutory fee. | 3,989,643 input tokens including 3,838,336 cached, and 24,803 output tokens including 7,144 reasoning. | 58 offline pipeline tests and 19 offline operations and Release tests passed. Both workflow definitions were checked locally. A read-only Pages check found the 2 Dec arrival date, fetched at 09:09 IST, sufficient for the 07:15 IST slot. Hosted issue writes await activation on the default branch. [Alert tests](../scripts/ci/test_alerts.py), [Pipeline tests](../pipeline/tests/test_pipeline.py), [Fee sources](adr/0008-mandi-fees.md) |
| 2 Dec 2026 | GPT-6-based Codex session. Exact model and effort unavailable. | Fix the three PR #13 review findings using the recorded reproductions and offline fixtures. | Token counts unavailable in this session. | 59 offline pipeline tests and 25 offline operations and Release tests passed. [Review findings](../evidence/sessions/20261202-160054-review-ops-hardening.md), [Alert tests](../scripts/ci/test_alerts.py), [Pipeline tests](../pipeline/tests/test_pipeline.py) |
