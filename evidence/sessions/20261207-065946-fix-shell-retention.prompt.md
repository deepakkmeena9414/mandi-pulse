FIX stage · new branch `fix/shell-retention-48h`, cut from `main` (MP-44 and PR #43 are merged and live). Production found a retention bug in `scripts/ci/releases.py`.

What happened on 7 December (all times UTC):
- 01:19 deploy #1 (first MP-44 deployment over the legacy origin) correctly recovered the legacy shell listed in the live `sw.js`, archived it as its own pair (`pages-2026-12-3cfe41…zip`) and served its hashed assets beside the new shell. Its record set no `previousShell` pointing at the legacy pair.
- 01:27 deploy #2 (new shell from PR #43) set `previousShell` to deploy #1's pair only. Every hashed asset of the legacy shell (for example `assets/About-CIJIJVyd.js`) now returns 404, about 8 minutes after that shell stopped being advertised.

ADR 0011 and `docs/operations.md` require hashed shell assets advertised in the preceding 48 hours (and the actually served predecessor) to stay resolvable, so a tab without a controlling worker never gets a 404 on a lazy chunk.

Read first: root `AGENTS.md`, `docs/adr/0011-nationwide-registry-and-bundle.md` (retention and old-tab rows), the retention section of `docs/operations.md`, `scripts/ci/releases.py` (`assemble`, `retention_plan`, `shell_inventory`, the legacy-shell recovery added for the first bridge deployment) and `scripts/ci/test_release_bridge.py`.

Fix:
1. Record shell retention as a list of distinct shell pairs with an `until` time, like the pilot `recent` list: every shell that was served stays retained until at least 48 hours after it stopped being advertised, plus always the actually served predecessor shell. The legacy shell recovered on the first bridge deployment enters this list exactly like any other served shell. Keep the existing `previousShell` field readable for records written by the current code, and migrate it into the new list.
2. Recovery for today's live record: on the next deployment, a record whose `previousShell` exists but whose list is missing must also re-admit the recovered legacy shell pair if it is still inside its 48-hour window. The live record has no direct link to that pair; derive it deterministically from the Release assets (the legacy pair uploaded together with the first bridge deployment record, verified by its inventory and the digests in its `sw.js`) and verify every object before serving it. If it cannot be verified, do not guess: log it and continue without it.
3. Expiry: a shell pair leaves the list only after its window has passed and it is not the served predecessor. Data-only and repeated deployments must not shorten any window.

Tests (each must fail on `main` and pass after the fix): reproduce the exact sequence above (legacy origin → deploy #1 → shell-changing deploy #2) and assert every legacy hashed asset is still present after #2 and after a following data-only deploy; a third distinct shell inside 48 hours keeps all three; the window expires at 48 hours and not before; migration from a record that has only `previousShell`; the recovery in item 2 with a matching and with a tampered legacy pair.

Then run `python3 -m unittest discover -s scripts/ci`, `python3 -m unittest discover -s pipeline/tests`, `ruby scripts/ci/check_capture_workflow.rb`, and update `docs/operations.md` only where behaviour changed.

Constraints: Python standard library only, no live network, no git, no writes to `evidence/ledger.csv`, no secret or absolute local path in any file. Write exactly one session summary, the one the logger names.

Evidence row: this run is `gpt-6.2-astra` at `high` effort, stage `fix-shell-retention`. Add one `EVIDENCE.md` Fix row with exactly that model and effort, link `evidence/sessions/<timestamp>-fix-shell-retention.md` (the logger wrote the `.prompt.md` beside it), and write `see ledger` in the token column.

Finish with: the new record field, the migration, finding → test name, and anything unverified.
