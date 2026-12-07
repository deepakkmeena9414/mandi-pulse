Fixed all three migration findings. Four regression fixtures failed against the pre-fix code and passed with the fix. Both existing live-path tests passed. Ambiguous and tampered archives were skipped without serving their bytes.

Offline checks passed: 79 CI tests passed with one skipped, 312 pipeline tests passed with two skipped, and the Ruby capture workflow check passed. The single Fix row and the PR #45 review entry link to the [resumed session summary](evidence/sessions/20261207-142834-fix-shell-retention-2.md).

| Finding | Change | Regression test |
|---|---|---|
| A failed ZIP download ended recovery permanently | Persist `legacyRecoveryUntil` at `legacyAt + 48 hours`. Retry on later deployments and clear the marker on success or expiry. | `test_legacy_download_failure_retries_until_original_deadline` |
| A rerun overlooked ZIPs uploaded before `trackedSince` | Follow verified record links. For an unlinked pair, include earlier uploads and require a unique candidate before verifying its bytes. | `test_migration_recovers_reused_first_bridge_zips`, `test_migration_prefers_first_record_link_over_upload_order` |
| A first record without `previousShell` skipped recovery | Trigger discovery from `legacyAt` independently of `previousShell`. | `test_migration_recovers_first_record_without_previous_shell` |