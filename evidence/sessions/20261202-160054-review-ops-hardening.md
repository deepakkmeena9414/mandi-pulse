All 77 existing offline tests passed, but additional fixtures showed that both operational alerts can close without a valid recovery and that an explicit unknown market fee can be published as confirmed zero.

Full review comments:

- [P2] Preserve the last completed result while a capture reruns — ~/Desktop/mandi-pulse-worktrees/ops/scripts/ci/alerts.py:168-175
  If a failed capture is queued for a rerun when an archive-only recovery finishes, GitHub’s `status=completed` filter omits the failed run because its current attempt is queued. With an older live success still listed, the reporter skips the archive recovery and closes `capture-failed` even though no live capture has succeeded since the failure. Include the previous completed attempt of queued or running reruns, or leave the issue unchanged when its outcome cannot be established. Cover this ordering in an offline fixture (`AGENTS.md:48–49`; `docs/operations.md:33`).

- [P2] Validate the public manifest before closing freshness alerts — ~/Desktop/mandi-pulse-worktrees/ops/scripts/ci/alerts.py:70-74
  The `PAGES_MANIFEST` fixture in `scripts/ci/test_alerts.py` is enough to reproduce a false recovery: at 13:00 IST on 2 Dec it passes the watchdog, even though it has no release ID or shard paths and the app rejects it. An existing `data-stale` issue can therefore close while farmers still cannot load the new data. Validate the required v1 fields and path relationships before treating timestamps as proof of recovery (`AGENTS.md:41`; `docs/02-plan.md:97–101`).

- [P3] Preserve explicit unknown market fee overrides — ~/Desktop/mandi-pulse-worktrees/ops/pipeline/coverage.py:184-187
  Adding an explicit market fee record with all three fields set to `null` for Indore APMC publishes Madhya Pradesh’s confirmed 0% instead. Farmers then see a sourced zero rather than a labelled example, contrary to the market-override contract. Distinguish absent fee fields from explicit nulls, and remove legacy null placeholders where inheritance is intended (`AGENTS.md:41`; `docs/adr/0008-mandi-fees.md:17`).
