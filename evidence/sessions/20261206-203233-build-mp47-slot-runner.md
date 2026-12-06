Implemented **MP-47 · Two-feed slot runner**. Daily mode remains the default, and Pages continues to serve the v1 pilot projection. Slot mode writes the merged day and version 2 checkpoint to Releases through `shadow_publish_v2_hook`, the handoff point for MP-42. AWS schedules remain disabled. Queued run titles were checked offline against the workflow definition, and hosted acceptance still needs the owner rehearsal. [Build evidence](EVIDENCE.md) · [Session summary](evidence/sessions/20261206-203233-build-mp47-slot-runner.md)

**Verification passed:** 273 pipeline tests, 39 CI tests including CloudFormation lint, 47 geography tests, the Ruby workflow checker, and both AWS template renders.

### Slot state machine

| State | Outcome |
|---|---|
| Validate and reserve | Pin the job-start clock in IST. Validate `main`, the reviewed slot, and the five-second future tolerance. Skip a satisfied slot before AWS role assumption. An unreadable journal stops capture. |
| Check historical D−1 | Require exact-date, nonempty, complete rows and an upstream update on or after the next midnight IST. Archive suspect complete revisions and hold promotion on a collapse. |
| Check daily D | Recheck the IST date before fetching. Discard an in-flight attempt that crosses midnight, repair the missed date through historical, and restart daily on the actual date. Empty or failed daily work retains the dated observation and reports the gap. A valid yesterday final can still advance the pointer to yesterday. |
| Reconcile | Probe D−2 and D−3. A changed total or token triggers a full fetch. Rotate one forced historical verification per day across D−1 through D−3. |
| Warm history | Once a promoted date P exists, check P−29 through P. Reuse verified receipts and fetch at most two older dates per job. Backfill leaves the active date and live failure health intact. |
| Commit | Checkpoint each complete raw blob before its receipt, then commit the pilot bundle and shadow artifacts. Update health independently by feed and date. Track the latest slot by scheduled clock and leave incomplete slots retryable. |

### Release journal

Append-only snapshots use `capture-control-YYYY-MM` and `journal-<sequence>-<sha256>.json`. The job reserves allowance before assuming the capture role. A completed job returns unused calls. An interrupted job leaves its reservation charged.

| Fields | Meaning |
|---|---|
| `schemaVersion`, `sequence` | Journal format and append order |
| `usage`, `reservations` | Charged calls by IST date. Each reservation records the run attempt, slot, start time and allowance by date. |
| `slots`, `latestSlot`, `attempts` | Slot satisfaction, latest scheduled key and independent live outcomes by source and date |
| `forced`, `history` | Rotating verification progress and backfill outcomes by date |
| `inventory`, `promotedDate` | Admitted receipt hashes by arrival date and the newest promoted date |
| `checkpoint`, `mergedDay` | Release tag and content-addressed asset name for each shadow artifact |

The slot limits are **32 full pages and 80 requests per source/date**, **160 proxy calls and 24 minutes of fetching per job**, and **480 calls per IST day** across slot dispatches, fallbacks and retries. The monthly allowance charges calls at the 4.4 MB response cap and stops at 17 GB.

### Workflow inputs and run titles

| Input | Exact contract |
|---|---|
| `arrival_date` | Optional string. `YYYY-MM-DD` for pilot mode. Blank resolves to today in IST. |
| `recover` | Boolean, default `false`. Pilot archive recovery requires `arrival_date`. |
| `scheduled_slot_ist` | Optional string. A reviewed primary instant at second precision with `+05:30`, such as `2026-12-11T06:15:00+05:30`. |
| `capture_mode` | Optional choice. `auto` defaults to normal trigger routing. `daily` selects the pilot. `slot` selects the two-feed runner. |

The display titles are **`Capture mandi data <scheduled_slot_ist>`**, **`Capture mandi data (cron)`**, and **`Capture mandi data (manual)`**. The pilot cron remains `45 1,11 * * *` UTC. Slot fallbacks run at 07:15, 16:15 and 22:15 IST when `CAPTURE_MODE=slot`.

### Offline fixtures

| Fixture | Expected outcome | Test |
|---|---|---|
| Early dispatch | Reject a slot beyond tolerance. Allow an expected empty morning daily probe. | `test_early_dispatch_validation_and_empty_probe` |
| Accepted but queued | The title carries the key before runner health exists. | `test_accepted_queued_slot_has_title_before_any_health` |
| Duplicate dispatch | Retry incomplete work. Coalesce a satisfied slot. | `test_duplicate_dispatch_retries_incomplete_then_coalesces` |
| Queue crosses midnight | Repair the missed date through historical and probe daily for the actual date. | `test_queued_delivery_repairs_missed_date_on_historical_only` |
| Daily attempt crosses midnight | Discard old-date daily rows and restart. | `test_in_flight_midnight_daily_is_discarded_and_restarted` |
| Cold start on 11 December | Promote 10 December, keep 11 December daily health empty, and include 11 November in the queue. | `test_cold_start_yesterday_promotes_with_30_day_window` |
| Historical late, daily good | Historical awaits final and daily advances independently. | `test_historical_late_with_good_daily` |
| Changed total | Start a new full capture. | `test_changed_total_restarts_from_offset_zero` |
| Changed token, equal total | Fetch again and retain a distinct receipt. | `test_changed_token_with_equal_total_creates_new_receipt` |
| Same-token forced check | Detect a silent edit on the rotating full read. | `test_same_token_forces_one_complete_read_per_day` |
| HTTP 429 | Meter the call and retain the rate-limit reason. | `test_429_is_metered_and_retains_reason` |
| Job cap and oversize | Stop at the cap and record oversize explicitly. | `test_per_job_cap_and_oversize_are_explicit` |
| Interrupted reservations | Keep reservations charged and deny work at the daily ceiling. | `test_interrupted_reservations_charge_shared_daily_ceiling` |
| OIDC failure | Record both feeds’ outcomes without fetching or promoting. | `test_oidc_failure_records_both_feeds_without_fetch_or_promotion` |
| Unreadable allowance | Stop before issuing a capture ticket. | `test_unreadable_allowance_fails_closed` |
| Satisfied fallback | Skip before AWS role assumption. | `test_fallback_skips_satisfied_primary_before_assuming_role` |
| Backfill after live failure | Preserve the active date and live failure. | `test_backfill_cannot_advance_or_mask_live_failure` |
| Release round trip | Verify raw → receipt → bundle ordering, the final merged day, the v2 checkpoint and fallback coalescing. | `test_two_feed_slot_commits_raw_receipt_bundle_and_shadow_through_release_interfaces` |

### Daily-mode proof and rollback

The default route still invokes the existing `pipeline run`, archive recovery and Release save commands. `test_routing_keeps_daily_mode_default_and_legacy_cron` verifies the routing. `test_sunday_golden_reproduces_understand` matched all **2,558 public file paths and bytes**, with inventory digest `879376c4fc203f302c81dccaaa46b8b27048991501e34351ab0c9e34e0ab166d`.

1. For one run, dispatch **Capture mandi data** on `main` with `capture_mode=daily`.
2. For automatic rollback, clear `CAPTURE_MODE` or set it to `daily`. If the Mumbai schedules have since been activated, disable them and inspect queued slot runs.
3. Keep the monthly archives and control Releases. If Pages also needs rollback, redeploy the known-good v1 bundle through **Deploy Pages**. [Operations and rollback](docs/operations.md#two-feed-slot-mode)