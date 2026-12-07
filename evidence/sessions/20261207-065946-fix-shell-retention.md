Fixed shell retention on `fix/shell-retention-48h`. In the offline December 7 replay, every legacy hashed asset, including `assets/About-CIJIJVyd.js`, remained available after the 01:27 shell change and the following data-only deployment.

**New record field.** `recentShells` lists distinct `{asset, until}` pairs. Each deadline is 48 hours after the latest allowed rollout time. Data-only deployments and retries preserve it. The actually served predecessor stays available beyond its deadline until another shell displaces it.

**Migration.** Existing `previousShell` records remain readable. Migration gives that pair a conservative full window because the old record omitted its displacement time. For the unlinked legacy pair, assembly identifies the first bridge upload from monthly Release metadata, verifies the record, inventories, pilot identity and worker digests, and uses `legacyAt + 48 hours` as its deadline. Ambiguous or damaged uploads are logged and skipped.

All seven regressions failed on `main` and passed with the fix.

| Finding | Regression test |
|---|---|
| Legacy chunks disappeared after deploy #2 | `test_legacy_chunks_survive_second_shell_and_data_only_deploy` |
| A third shell displaced earlier in-window shells | `test_three_shell_changes_keep_all_recent_pairs` |
| Expiry must respect both the deadline and the served predecessor | `test_window_expires_at_deadline_except_served_predecessor` |
| An unchanged build skipped migration | `test_previous_shell_migrates_on_unchanged_deployment` |
| The live record omitted the legacy pair | `test_migration_recovers_unlinked_first_bridge_pair` |
| Legacy bytes disagreed with the inventory or worker | `test_migration_logs_and_skips_tampered_legacy_pair` |
| Multiple uploads made the legacy pair ambiguous | `test_migration_skips_ambiguous_first_bridge_upload` |

**Verification.** CI had 75 passes and one skip. Pipeline had 312 passes and two skips. The Ruby workflow check passed. [Session summary](evidence/sessions/20261207-065946-fix-shell-retention.md)

**Unverified.** Production Release metadata and the live Pages response remain unverified under the offline constraint. The three skipped checks require `cfn-lint`, paired November audit inputs, and measured Hindi cold-shell bytes.