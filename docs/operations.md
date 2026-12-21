# Mandi Pulse operations

Regenerate the [Codex Evidence Pack](../evidence/EVIDENCE_PACK.md) from the repository root with `python3 scripts/evidence/build_pack.py` after the logger closes.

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
| Watch published data freshness | Existing GitHub cron and dispatch on `main`, including the Mumbai clock when enabled | `actions: read` for run and attempt records, `issues: write` for incident reconciliation, and `contents: read` for checkout and verified Release inputs |
| Report capture result | Completed capture on `main`, on a GitHub-hosted runner | `contents: read`, `actions: read` for the workflow and attempt's step metadata, `issues: write` |

Capture runs wait in a single Actions concurrency queue. Each run restores the previous public bundle and relevant raw revisions, queries the exact IST arrival date, screens the rows, archives complete revisions, and uploads a new bundle. The live pilot and slot collection steps use the masked data.gov.in secret and temporary AWS session credentials. If the role assumption fails, inspect the role ARN, OIDC audience and trust subject. An upstream failure after role assumption appears in the collection result and in the proxy's CloudWatch status logs. A failed or partial pilot collection retains the previous manifest, uploads the changed health when storage is available, and leaves the capture run marked failed. Pages can then deploy that health alongside the last complete prices. Use `attemptedAt`, `targetDate` and `nextAttemptAt` in health to distinguish a late run from a failed attempt. Attempt timestamps are UTC. The watchdog derives the pilot and primary capture slots from `config/capture-schedule.json`. [GitHub Actions concurrency](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)

The collector retries timeouts, connection errors, truncated HTTP bodies, HTTP 408 and 5xx with 2, 4 and 8 seconds of backoff. HTTP 429 uses 30, 60 and 120 seconds. A longer valid `Retry-After` takes precedence up to 120 seconds, and a server request to wait longer ends that attempt. Each page gets at most four requests. A pilot capture has an 80-request budget and a 30-minute workflow timeout.

### Two-feed slot mode

The pilot remains the default. A dispatch with `scheduled_slot_ist` selects slot mode and shows the same IST key in the Actions run title as soon as GitHub accepts the run. Use an exact reviewed primary time with seconds and the `+05:30` offset. A manual shadow run can select `capture_mode=slot` with both arrival date and slot blank. It resolves the most recent primary slot using the job clock. Slot runs use the IST date when the job starts and recheck it before collecting daily rows. The pilot bundle continues to be served on Pages alongside the slot attempt health.

Set the Actions repository variable `CAPTURE_MODE=slot` at cutover to route the GitHub crons through the slot journal. The 07:15, 16:15 and 22:15 IST fallback checks resolve the corresponding primary slot. The retained 17:15 IST cron can retry the afternoon slot. A satisfied slot skips restore and AWS role assumption. The additional crons skip collection while the repository uses daily mode. Configure and enable the Mumbai clock through the separate owner activation procedure. [Dispatcher activation](../infra/aws/dispatcher/README.md#deploy-and-activate)

Check `data/v1/health.json` for `slotHealth`, `sourceAttempts` and `captureHistory`. Source attempt health is keyed by feed and target date. Admitted historical corrections replace the affected date's prices and reporting evidence while preserving reports from other dates, a newer active date and the live attempt status. A queued run has a title before it has runner health. The early slot can finish with a valid yesterday final and an empty daily result. Later empty daily results remain retryable. A slot that misses its IST date stays incomplete with `missed_slot_date`. An admitted historical repair and a successful daily check for the new date are recorded independently by source and target date. For an incomplete slot, `nextAttemptAt` includes the next eligible GitHub retry when `CAPTURE_MODE=slot`. The history summary counts observed dates in the 30-day window ending at the newest promoted date.

The public v1 prices come from the dated receipt used for that day's capture time. The winning feed, commodity code and market or state scope must pass the registry's comparable-unit review for the quote date. Reporting presence is projected separately, so a reporting-only mandi can still be the nearest covered mandi. Quotes from other receipts, including daily-only lots on a historical final, stay in the shadow merged day and replay checkpoint with their original capture times. Unverified prices stay in the source archives and the shadow replay. V1 supports one capture time per date.

The monthly `capture-control-YYYY-MM` Releases hold append-only journal snapshots, merged-day shadow files and versioned replay checkpoints. The runner saves a reservation before it assumes the capture role. A finished job reclaims unused calls. An interrupted job keeps its reservation charged. Slot budgets allow 32 full pages and 80 requests per feed/date, 160 proxy calls and up to 24 minutes of fetching per job, and 480 reserved or used calls per IST day. The monthly response allowance charges each call at the proxy's 4.4 MB maximum and suspends new work at 17 GB. An unreadable journal stops slot captures. Preserve existing journal assets while investigating budget and storage failures.

To roll back one run, dispatch **Capture mandi data** with `capture_mode=daily`. To return automatic capture to the pilot, clear `CAPTURE_MODE` or set it to `daily`, disable the Mumbai schedules through the dispatcher runbook and inspect queued runs with slot titles. Keep the source archives and control Releases for later replay. Use the existing known-good bundle procedure if Pages also needs rollback. [Dispatcher rollback](../infra/aws/dispatcher/README.md#deploy-and-activate)

## Freshness and failure alerts

On the repository, open **Watch → Custom** and select **Issues**. Keep notification routing in the GitHub notification settings and use the test incident in the cutover rehearsal to confirm that the owner receives it. Configure the existing AWS billing and operations notifications independently of GitHub's dispatch token. Keep addresses and contact details in the respective account settings.

The watchdog uses the reviewed primary times and fallback delay in [capture-schedule.json](../config/capture-schedule.json). It takes the Mumbai watchdog times from the [dispatcher template](../infra/aws/dispatcher/dispatcher.json). The 60-minute delay is the national deadline/grace. The pilot still uses its legacy cron with four hours of grace. An unchanged complete receipt satisfies a check only for the same source, target date and slot. The watchdog uses prior verified journal snapshots to find the first qualifying check across retries. A subsequent failed recheck remains visible. If the journal is unavailable, determine the outcome only for slots explicitly covered by public health. Other slots show `unknown`. Receipt capture time remains separate from the check time.

| Incident label | Trigger | Grace | What closes it |
|---|---|---|---|
| `primary-clock` | With `PRIMARY_CLOCK_ACTIVE=true`, a complete Actions lookup finds no exact scheduled title for capture or watchdog on `main`. Fresh fallback data does not resolve this incident. | Reviewed fallback delay after the primary slot | Actions records the exact missing title or a later verified dispatch on the same target and recurring IST slot. All listed paths must recover. |
| `historical-final` | Yesterday's final check is absent, empty, failed, awaiting a qualifying historical update, or first verified after deadline. A final at 07:16 is late. A collapse hold is tracked separately. | 07:15 IST | A newer on-time qualifying morning final with matching live public release evidence. |
| `daily-observation` | Today's affirmative daily check or dated observation is missing at the afternoon deadline. A Sunday empty result is a dated muted-Sunday gap. | 16:15 IST | Matching live daily check and public observation for the afternoon path, including a late retry or a later day's afternoon slot. |
| `daily-evening` | Today's evening daily check or dated observation is missing. An afternoon check cannot satisfy it. | 22:15 IST | Matching live evening check and public observation, including a later evening slot. |
| `historical-collapse` | Slot health reports `historical_collapse_hold`. Raw rows or distinct reporting markets are below 30% of the applicable comparison, or the cold-start final has one row without a baseline. | On observed hold | Newer admitted live historical check of the same date and matching public evidence. |
| `source-attempt` | A real failed or partial morning daily probe or D−2/D−3 historical check. A missing pre-deadline probe and an empty morning probe are normal. | On recorded failed attempt | Newer live success on the matching supplemental path with public evidence. |
| `state-reporting` | A normally reporting state (median ≥10 raw rows) has zero, or is down ≥70% for two comparable complete checks. One issue lists affected states. | At the due check, with at least 3 prior comparable checks | Newer matching live check for that state, source and slot, with rows above 30% of the median and matching public evidence. |
| `screening-anomaly` | A complete receipt crosses the configured threshold for conflict keys, newly seen pending unit labels or unresolved identities in its comparable window. Stable raw row counts can still trigger a warning. | At the due check, with at least 3 prior comparable checks | Newer matching live check for the source and slot passes the same screening comparison and is visible on Pages. |
| `pages-publish` | A required public pointer, health, immutable manifest or catalogue is invalid or missing, a step fails after assembly, or a verified source check fails to reach the served release. | On confirmed bad pointer or post-assembly failure. Source publication inherits its slot deadline. | The same schema, source or deploy path has newer verified live public evidence. |
| `release-budget` | Deploy Pages rejects restore, integrity or budget before upload. The deploy job owns this issue. | On gate failure | A newer automatic deploy passes the gate and serves verified live evidence newer than the issue. Inspect and verify the corrected deploy if an owner closes it. |
| `data-stale` | Pilot Pages lacks a live capture for the expected legacy slot. | Four hours after the expected pilot cron | Valid pointer, catalogue and health tied to a fresh live pilot capture. |
| `capture-failed` | A pilot capture or slot workflow/setup step fails, times out or fails to start. An incomplete slot with saved source health is handled by the watchdog. | At completion | Newer live success for the same slot or daily path. For unscoped setup errors rerun the original attempt. |
| `archive-recovery` | A dispatch with `recover=true` fails during restore, rebuild or bundle save. | At completion | Verified rerun of the same archive request, identified by the run ID. |

The scheduled and dispatcher watchdogs share one concurrency group. Bot-owned issues use a stable label and retain unresolved paths when another path recovers. Run listings that fail, exceed the lookup bound or have missing pages are `unknown`. The watchdog summary says `primary clock not activated` when the variable is unset or differs from `true`. Source and pilot freshness alerts still run. On GitHub cron, additional slot-mode schedules are successful **no-ops** in daily mode. These runs and archive-only runs give no live recovery evidence. A public rollback or seed gives no live recovery evidence.

For state and screening checks, read the same slot and feed, with weekday targets compared to weekdays and weekend targets to weekends. The watchdog uses up to eight preceding complete checks. Under three, it reports **learning baseline**. The [screening thresholds](../config/capture-schedule.json) warn at ten or more conflict keys and strictly above twice the median, at one newly seen pending unit label, or at one more unresolved identity than the median. The feeds supply commodity labels without an explicit unit column. The watchdog uses dated registry decisions to identify pending unit labels and compares them with the labels seen anywhere in the comparable window. It counts distinct unresolved identities from the source lots and dated registry. An unavailable raw asset leaves the affected comparison unknown. A single empty morning daily query is normal. Keep Sunday gaps dated and keep genuine collapse holds until rechecked.

### Watchdog API access

- With the workflow's `GITHUB_TOKEN`, list runs at `GET /repos/{owner}/{repo}/actions/workflows/{workflow}/runs`. Clock delivery uses only `capture.yml` and `freshness-watchdog.yml`, `branch=main`, `event=workflow_dispatch`, a bounded UTC `created=start..end` window, `per_page=100` and up to five pages. Match the whole display title and reject a truncated or inconsistent result. The watchdog also reads the pilot's scheduled capture attempts and the deployed workflow's `push`, `workflow_run` and `workflow_dispatch` attempts using the same bounded listing. It reads job steps at `GET /repos/{owner}/{repo}/actions/runs/{run_id}/attempts/{run_attempt}/jobs`.
- Use `GET /repos/{owner}/{repo}/issues?state=open&labels={label}` and the issue comments API for reconciliation. Issue writes are `POST /issues`, `PATCH /issues/{number}`, and `POST /issues/{number}/comments` under the same repository. Use `GET /labels/{label}` and create a label with `POST /labels` when required. The existing deploy incident job owns creation of `release-budget`.
- Read Pages directly without credentials. Read the MP-47 journal and source receipts with the read-only Release API used by `gh api`. The endpoints are `GET /releases`, `GET /releases/{release_id}/assets`, and `GET /releases/assets/{asset_id}` under the repository. Verify asset hashes and raw row counts before using them. Capture-result uses the same Actions and issue permissions it had for the pilot.
- Use the verified served `retention.json` chains to identify required schemas. A pilot-only pin can withdraw v2 while `PAGES_PROMOTE_V2` is still set. Check the target date against v1 `missingDates` and v2 manifest `days`. A v2 historical final must name the verified historical receipt. For live recovery, match the served pointer and health to a capture bundle and verify the attempt named in that bundle using its own start and completion times. When retention is available, use its deployment Release record to bound the search to captures available at assembly. Unavailable provenance leaves recovery open for rechecking.
- For dispatch failures, the reporter reads the `recover` input when it is present in the run record. The generic manual title omits the input. The reporter can read the boolean from the attempt's trigger or restore step environment through `GET /repos/{owner}/{repo}/actions/jobs/{job_id}/logs`. It extracts the boolean in memory and publishes only the classified outcome. If a failure occurs before any input evidence is available, it remains a setup failure.

### Diagnose in reading order

1. Fetch Pages from a clean profile or use these commands. Select `v1` for the pilot and run them again with `schema=v2` when v2 is advertised.

   ```sh
   pages=https://deepakkmeena9414.github.io/mandi-pulse
   schema=v1
   curl -fsS -H 'Cache-Control: no-cache' "$pages/data/$schema/latest.json?check=$(date +%s)" | python3 -m json.tool
   curl -fsS -H 'Cache-Control: no-cache' "$pages/data/$schema/health.json?check=$(date +%s)" | python3 -m json.tool
   curl -fsS -H 'Cache-Control: no-cache' "$pages/data/v1/retention.json?check=$(date +%s)" | python3 -m json.tool
   ```

   Paste the pointer's `basePath` plus `manifest.json`, then its `cataloguePath`, after the project URL. Expect the same schema and release ID throughout and the same date/fetch time under `health.lastComplete`. Read `slotHealth` and `sourceAttempts` in v1 and `dueSlot` and `feeds` in v2. Record the target, attempt time, source token, expected/received rows, reason, next attempt and affected state IDs. After a failed collection expect the previous complete quotes and the newer failed-attempt health. Check the public “The latest update did not complete” message and its disappearance after verified live recovery.
2. Open **Actions → Capture mandi data**, **Watch published data freshness**, and **Deploy Pages** on `main`. Match the exact scheduled IST key for both primary workflows. Compare the run creation time, runner start and completion, and open the job steps. A queued or in-progress matching title proves delivery, including before Pages has a marker. A run starting hours after an intended slot has a launch or queue delay. Count a source failure only from an actual failed source attempt. For a GitHub cron with no displayed slot key, compare its creation/start and the capture slot health before attributing delay. GitHub's run record has no cron expression for individual runs. Inspect **Confirm capture bundle saved**, the deploy gate summary and the Pages deployment result. A saved bundle can carry failed-attempt health. A successful no-op has no bundle and does not change public health.
3. Open **CloudWatch → Metrics** in Mumbai and check Lambda `Errors`, `Throttles` and `AsyncEventsDropped`, plus Scheduler target errors and dropped invocations. Use the redacted dispatch stream and the proxy status, duration and byte counts to correlate the run ID and timing.

   ```sh
   aws logs tail /aws/lambda/mandi-pulse-dispatcher --region ap-south-1 \
     --log-stream-names dispatch --since 6h
   ```

   Expect a sanitized result per invocation and a run ID on HTTP 200. HTTP 204 requires checking Actions acceptance separately. If AWS reports ambiguous acceptance or a log-write failure, look for an existing run before resending. During a GitHub outage monitor these AWS metrics and the owner notifications.
4. For a deploy failure, open **Deploy Pages → failed run** and confirm the last successful served pair from `retention.json`. For an integrity or budget failure use the open `release-budget` issue and the family totals in the build summary. Fix the candidate and rerun **all jobs** after a stale assembly or changed origin. Check the public release and health after deployment. Use the sticky pair rollback below if public data or the shell is wrong.

### Token rotation and backoff

1. For dispatcher HTTP 401, a permission 403 or missing SecureString, set `PRIMARY_CLOCK_ACTIVE=false` in **Settings → Secrets and variables → Actions → Variables** and run `bash infra/aws/dispatcher/deploy.sh --disable`. Confirm all capture and watchdog schedules show Disabled in Mumbai. For disclosure, revoke the exposed token immediately.
2. In GitHub **Settings → Developer settings → Fine-grained tokens**, create a 30-day replacement for this repository only with Actions read/write and Metadata read. In **AWS Systems Manager → Parameter Store** in Mumbai, overwrite `/mandi-pulse/dispatcher/github-token` as a Standard SecureString using `alias/aws/ssm`. Enter the token only in the console value field. Repeat both signed-in tests in the activation checklist, then revoke the old token. Set a reminder a week before expiry. For a proxy/data.gov.in authorization error, check the capture role/proxy status first. Replace the upstream key using `gh secret set DATA_GOV_IN_API_KEY` at its prompt when the data.gov.in key is the cause, then verify the next live capture and public health.
3. For 429 inspect the redacted status and `nextAttemptAt`, and let the bounded retries honor `Retry-After`. For 5xx inspect any exhausted backoff and let the next eligible slot retry. The dispatcher allows up to two jittered retries within its delivery age and invocation budget. Wait for a visible retry or the applicable rate-limit reset, then check Actions for an accepted run before starting a duplicate. The collector backs off per page as described above and ends a source attempt that exceeds its time, request or byte budget. Expect complete row counts and a successful live check after recovery.

### Primary clock activation checklist

1. Keep `PRIMARY_CLOCK_ACTIVE` unset or false and leave the AWS schedules disabled. Confirm both optional `scheduled_slot_ist` inputs and their titles on `main`. Deploy the stack disabled with both markers and check the parameter's name and type without decryption.

   ```sh
   bash infra/aws/dispatcher/deploy.sh --deploy --capture-slot-marker --watchdog-slot-marker
   aws ssm get-parameter --region ap-south-1 --name /mandi-pulse/dispatcher/github-token \
     --no-with-decryption --query 'Parameter.[Name,Type]' --output text
   ```

   Expect the exact name and `SecureString`. Confirm the MP-47 and MP-48 gates, test the alert destination and complete the headroom check.
2. Run `bash infra/aws/dispatcher/deploy.sh --test capture "$CAPTURE_SLOT_UTC"` and `bash infra/aws/dispatcher/deploy.sh --test watchdog "$WATCHDOG_SLOT_UTC"`. Set each variable to its actual recent scheduled UTC instant in `YYYY-MM-DDTHH:MM:SSZ` form. Test within the documented slot window. In each workflow's Actions list, check the run ID, `main`, event `workflow_dispatch` and exact IST title **while queued**. Then check both job outcomes, source health and Pages independently.
3. Run `bash infra/aws/dispatcher/deploy.sh --enable`. Confirm all four schedules show Enabled and watch the first real invocations of both targets. Before enabling alerting, allow one verified cycle through all recurring times so the 24-hour per-target lookback covers active schedules. In **Settings → Secrets and variables → Actions → Variables**, set `PRIMARY_CLOCK_ACTIVE=true`. Run the watchdog on `main` and confirm the summary checks delivery and shows any remaining delays separately. To deactivate, set it back to false before running `--disable`; check for already queued jobs.

### Free-tier headroom and cutover rehearsal

1. Open **Billing and Cost Management → Free Tier** and the Mumbai CloudWatch metrics before activation, weekly and after backfill/retry batches. Compare account-wide remaining allowances with the `capture-control-YYYY-MM` journal's `usage` and `reservations` and with proxy response bytes, Lambda invocations and GB-s, Scheduler deliveries, Standard SSM reads/KMS uses and 14-day log ingestion/storage. Confirm Standard tier/throughput, AWS-managed key and current concurrency quota with the [proxy](../infra/aws/README.md) and [dispatcher](../infra/aws/dispatcher/README.md#cost-and-offline-checks) estimates. Reserve each proxy call at 4.4 MB. Start at 20 GB/month proxy response traffic and 0.25 GB/month app logs, lowered by shared workload headroom. Warn at 70% and suspend automatic AWS work at 85% of the smaller internal cap or available allowance. If the allowance cannot be verified, hold activation. If work is already active, disable the dispatcher and, if required, temporarily disable **Capture mandi data** in Actions to stop cron use too. Inspect queued work and retain reservations. Replay stored data before spending more calls.
2. On a rehearsal environment, verify two consecutive operational days with expected feed outcomes or explained source gaps. Exercise one duplicate/fallback, one stale or failed capture notification and recovery, a failed deploy gate and a successful retry. In the release gate summary verify file/byte totals, foreground byte and request tests, compatible predecessors, ZIP allowlists and deployment time under eight minutes. Test the alert notification from the repository settings. Hold promotion if the current slot writer has not supplied a validated v2 stage or the MP-49 checker is absent. Record dates, shell and config hashes, immutable IDs, exceptions and the owner hold/go decision for MP-50.
3. Keep the v1 reader and writer through the first dual deployment. Save the pilot `pair`, `bridge.sunset`, current and predecessor release IDs, and the 48-hour shell inventory. Test an installed pilot client with a saved trip and an open tab. After MP-50 accepts the staged v2 release, set `PAGES_PROMOTE_V2=true` and `PAGES_FREEZE_V1=true` in Actions variables. Dispatch Deploy Pages. Verify the frozen v1 dates and both v2 pointers and health, the active and served predecessor, and the retained pilot and shell paths. Open a clean handset and the installed pilot, exercise the update and the saved trip, then reopen offline. Keep the pilot bridge for at least 14 full days after the last relevant rollout, as shown in the retention record.
4. Rehearse rollback using the saved known-good pilot pair. Clear `PAGES_PROMOTE_V2`, pin and redeploy per [manual recovery](#manual-capture-and-recovery), and verify the `operator_rollback` note, matching public health, old hashed paths and both clients. Rerun with the pin still set and confirm it survives an automatic deploy. Rehearse clearing the pin only after a corrected candidate passes. Return capture to `daily` and disable the primary clock if its path is suspect. Keep the original monthly archives and journal through these steps.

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

4. After the corrected shell and capture pass their gates, clear the pin and redeploy in one dispatch. Leave the bundle input empty. Verify the new public pair, an empty `pin`, the compatible predecessors and stable health. Check that the existing `release-budget` issue closes after the next verified live deploy, or close it after confirming the corrected gate and served pair.

   ```sh
   gh workflow run deploy.yml --ref main -f clear_pin=true
   ```

### Bad date, missing raw and bundle-only restore

1. On a bad arrival date, pin the prior verified Pages pair using the procedure above. Download the affected months' raw and receipt assets into a disposable workspace. Run `gh auth status` to confirm the operator session. With a saved Pages bundle for the date, use the verified restore commands.

   ```sh
   work="$(mktemp -d)"
   export GITHUB_REPOSITORY=deepakkmeena9414/mandi-pulse
   python3 -m scripts.ci.releases get-bundle "$work/site"
   python3 -m scripts.ci.releases restore-archive "$work/archive" "$work/site" YYYY-MM-DD
   ```

   Run the restore for the target and ensure the 30-date horizon is present across both monthly Releases. Check receipt IDs, raw hashes and totals, and use the pinned registry for shadow replay. Compare dates, exact lot keys and quarantine/count changes against the previous dated output. Only dispatch the archive recovery for the corrected date once these checks pass. Check the served release after one deploy.
2. For a receipt with missing raw, use the failed restore message and match `recordsSha256` to the raw filename in **Releases → data-archive-YYYY-MM**. Restore the original verified raw asset from a backup, then rerun the restore and compare hashes and totals. If raw is unavailable, keep the gap and the good public pair. A new admissible receipt for a past date is a correction with its actual capture time.
3. Rehearse bundle-only restore in a fresh workspace using `get-bundle` or by dispatching Deploy Pages with the verified pair. Keep the archive directory empty. Expect the public pointer, catalogue, health and saved trip to work from the ZIP. Verify archive replay fails cleanly for missing raw and the same public pair stays served. Check that neither a restored seed nor the manual reconstruction closes a live capture or freshness issue.

## History and Pages data contract

GitHub Releases named `data-archive-YYYY-MM` store raw assets named `YYYY-MM-DD-<records-sha256>.json.gz` and receipts named `YYYY-MM-DD-capture-<receipt-sha256>.json` by IST arrival month. Both receipt formats link to their raw asset by `recordsSha256`. V2 also records the source, resource UUID, adapter version, upstream tokens, expected and received totals, page size and capture kind. Identical raw rows for the same day reuse a raw asset, even after the source version changes. Daily mode publishes and manually recovers from v1 daily receipts. Slot mode archives source-aware receipts and keeps serving the pilot projection with the existing v1 publisher. [ADR 0002](adr/0002-dated-history.md) · [ADR 0010](adr/0010-two-feed-capture-and-schedule.md) · [GitHub Releases limits](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases#storage-and-bandwidth-quotas)

Archive restore requires `site/data/v1/latest.json` to establish the active date before it downloads history. It downloads receipt metadata first across the requested months, stages files inside the archive, and verifies raw hashes and receipt counts before installing files. Uploads commit raw assets first, then receipts, then the Pages bundle. After a raw-only upload, retry the capture. The verified raw asset can be reused when the completed receipt has the same rows. After a receipt upload, a matching source probe can reuse the latest live receipt for that source and day with its original fetch time. To roll back slot capture, return to daily mode and retain the monthly assets. Use the last known-good v1 bundle if the public release needs rollback. Keep the dual-format reader for mixed archives.

Each `bundle-YYYY-MM-<run-id>-<run-attempt>.zip` contains the active pilot and its preceding stored release when available. The release helper also accepts MP-42's site-shaped output through `save --v2-stage STAGE` or a combined input tree. A staged v2 contributes its active revision and matching stable health. New capture ZIPs and content-addressed Pages pairs include `bundle-inventory.json` with SHA-256 for every payload object. Pre-carry pilot ZIPs omitted the receipt list used to derive their release IDs. Restore verifies the downloaded ZIP against its monthly Release SHA-256 and checks each revision’s shard scopes and provenance links. Carry-forward revisions retain their content-hash check, including when an older release shares the ZIP. Only the shell and public data enter the Pages artifact.

The serialized deploy workflow checks the queued main SHA and capture marker. It builds the selected shell, restores the latest capture at assembly time and prepares the site in a temporary directory. Rollback restores the archived shell instead. The served retention record identifies the active and preceding IDs for each schema. Each referenced monthly bulk asset is downloaded once per preparation. During the first migration, range reads inspect the central directories of older pilot ZIPs for IDs in the pre-bridge deployment index. Only a matching asset is restored. The first deployment also recovers the live shell listed in `sw.js`, verifies its file digests and retains its hashed assets for open tabs. A missing or changed file blocks the deployment. Stable pointers, release identities, object digests, shard scopes and the worker's shell inventory must agree. Family totals, immutable revision totals, retained site totals and the planned sunset appear in the run summary. A monthly `deployment-<sha256>.json` asset preserves the retention inventory and sunset. Its digest must match the public record to identify a served deployment. A failed restore or gate keeps Pages on the previous artifact and opens one `release-budget` issue. Equal shell, data, health and retention state skips the artifact upload. The job rechecks the origin before deployment. Rerun **all jobs** after a race or an expired assembly, including when a served stable pointer is missing from the retention record.

Vite writes two inventories for both builds. The worker checks the install
shell, including `apple-touch-icon.png`. The separate `optional-assets.json`
lists SHA-256 digests for deferred scene code and images, the regional manifest
and its named art and photos, and the standalone favicon. The worker's build
binds the optional inventory by its digest and includes that digest in its cache
version. The browser still requests regional files on demand after paint.

Pages verifies both inventories and the SHA-256 prefixes in regional filenames
before copying files. Each archived shell and data pair includes the exact
regional manifest and its assets, so rollback restores the matching images and
credits. The bridge keeps superseded content-addressed regional files beside the
active manifest for open tabs and records them in `retainedRegionAssets`. They
follow the same retained pair windows as other hashed assets. Only the active
pair supplies the mutable regional manifest. Older pairs created before the
optional inventory remain valid.

At publication, `photoVariants` in the retention record preserves each region’s
verified SHA-256 pairs in full-size, compact order, including superseded pairs.
For a rights-holder withdrawal, `publish_review --remove <state>` records both
hashes in `scripts/regions/withdrawn.json`. Assembly reads the committed list
even when a rollback skips the build. It carries forward earlier withdrawals
and resolves either hash to its companions. For unindexed hashes it checks
only matching photos in pairs required for the deployment. Neither the active
pair nor retained pairs can contribute a withdrawn JPEG to the live artifact.
On rollback,
assembly strips the affected photo and credit from the selected manifest,
rebinds the optional inventory and worker, and archives the resulting pair.
The fallback illustration stays available. Ordinary replacement continues to
retain superseded images within the normal window. Coordinate take-downs of
historical Release ZIPs and cached copies separately. [Regional imagery](regional-imagery.md)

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
