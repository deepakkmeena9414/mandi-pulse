FIX stage · branch `fix/shell-retention-migration`, cut from `main` after PR #45 (your previous run, `fix/shell-retention-48h`) was merged. A `gpt-6.2-sol` high review (`evidence/sessions/20261207-071133-review-shell-retention.md`) found three migration edge cases. Read it in full and fix all three. Each needs a regression fixture that fails now and passes after the fix. Never serve unverified bytes, and do not widen scope.

1. **Keep legacy recovery retryable after a download failure.** A failed ZIP download during migration must not permanently drop the legacy pair: record that recovery is still pending (with its original deadline) so a later deployment retries until the deadline passes.
2. **Include reused ZIPs when identifying the first bridge rollout.** A rerun can reuse content-addressed ZIPs uploaded by an earlier attempt that never reached Pages, so filtering by the successful attempt's `trackedSince` can exclude both. Prefer verified record links where they exist, and account for earlier upload attempts when identifying an unlinked pair. Ambiguity still means log and skip.
3. **Recover when the first record has no predecessor.** A first old-format bridge record can have `legacyAt` but neither `previousShell` nor `recentShells`. Trigger discovery from `legacyAt` independently of `previousShell`.

Keep today's live path working: a record with `previousShell`, `legacyAt` and no `recentShells` must still re-admit the legacy pair exactly as now (the existing `test_migration_recovers_unlinked_first_bridge_pair` and `test_legacy_chunks_survive_second_shell_and_data_only_deploy` must still pass).

Then run `python3 -m unittest discover -s scripts/ci`, `python3 -m unittest discover -s pipeline/tests` and `ruby scripts/ci/check_capture_workflow.rb`. Update `docs/operations.md` only where behaviour changed.

Constraints: Python standard library only, no live network, no git, no writes to `evidence/ledger.csv`, no secret or absolute local path. Write exactly one session summary, the one the logger names.

Evidence row: this run is `gpt-6.2-astra` at `high` effort, stage `fix-shell-retention-2`. Add one `EVIDENCE.md` Fix row with exactly that model and effort, link `evidence/sessions/<timestamp>-fix-shell-retention-2.md`, write `see ledger` in the token column, and list the review record `evidence/sessions/20261207-071133-review-shell-retention.md` in the Reviews table as earlier reviews are listed.

Finish with: finding → change → test name.
