Fixed both PR #46 findings in `archived_legacy_shell`. Both new `old_format_incident()` regressions failed before the fix and passed afterward.

All 35 release-bridge tests passed, including the four prior regressions and the live-path tests. Offline CI passed 81 tests with one skipped. Pipeline tests passed 312 with two skipped. The Ruby capture workflow check passed.

Updated the legacy recovery runbook, added the `fix-shell-retention-3` evidence row and linked the PR #46 review from the existing PR #45 row. [Session summary](evidence/sessions/20261207-143959-fix-shell-retention-3.md)

| Finding | Change | Test name |
|---|---|---|
| A later record could clear recovery when the first deployment JSON was missing. | Match the first rollout to the initial pilot pair in served history. Recovery stayed pending and restored the verified `About-CIJIJVyd.js` one second before expiry. | `test_missing_first_record_retries_after_restoration` |
| An abandoned ZIP could make the successful upload appear ambiguous. | Prefer the successful attempt’s unique candidate. Widen only when needed, skip ambiguity, and verify the selected pair before serving its assets. | `test_migration_prefers_successful_attempt_zip_over_abandoned_upload` |