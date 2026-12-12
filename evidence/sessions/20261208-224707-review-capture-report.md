# Codex review · capture report fix

`codex review --base origin/main` · gpt-6.2-sol · high · 8 Dec 2026 · branch fix/capture-report at b0dfdeb

The workflow guards fix the duplicate outcome markers, and the offline CI, pipeline, geography, and workflow checks passed. Targeted replays still show that historical conflict handling can leave an alert open after verified recovery or create false live-failure alerts for archive recoveries and incomplete slots.

Full review comments:

- [P2] Let verified live success close historical conflict alerts — scripts/ci/alerts.py:1576-1582
  Extend `test_historical_conflict_without_newer_live_success_is_unscoped_failure` with a second delivery: after the no-op opens an issue for the December 7 daily conflict, report a verified December 8 daily success. The issue stays open because it has no scope and the successful capture has a different run ID. A normal daily capture should clear a superseded conflict without weakening the same-run requirement for genuine setup failures. Preserve enough provenance to distinguish the two and cover both deliveries offline ([AGENTS.md:51–52](AGENTS.md#L51-L52)).

- [P2] Keep successful archive recoveries out of live failure alerts — scripts/ci/alerts.py:1523-1524
  Replay a no-op immediately after a pre-fix archive recovery whose rebuild step succeeded and whose metadata contains both `verified-recovery` and the spurious `success` marker. The conflict handler bypasses `is_archive_request`, so the operator gets a `capture-failed` issue claiming the successful recovery failed. Use the independent rebuild step or dispatch input to keep historical archive requests out of live failure reconciliation, and cover this sequence offline ([AGENTS.md:52](AGENTS.md#L52)).

- [P2] Leave historical partial-slot alerts to the watchdog — scripts/ci/alerts.py:1522-1522
  In slot mode, replay an archive-only no-op after a pre-fix slot that saved partial health and emitted both success and failure markers. Clearing the scope bypasses the watchdog handoff, so the operator gets a `capture-failed` issue for an incomplete slot that `docs/operations.md:68` assigns to the watchdog. Preserve that handoff when the slot and bundle steps succeeded and the final outcome marker was the only failed step ([AGENTS.md:51–52](AGENTS.md#L51-L52)).




