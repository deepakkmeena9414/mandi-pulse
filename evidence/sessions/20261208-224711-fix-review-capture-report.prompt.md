FIX stage · continue on `fix/capture-report`. A `codex review` is saved at `evidence/sessions/20261208-224707-review-capture-report.md`. Read it. All three findings are accepted.

Suggested direction (adopt it unless you find a concrete problem): do not drop a historical conflict's scope. Both contradicting markers name the same scope, so resolve the contradiction from facts that are independent of the markers: the run's own `conclusion`, and the archive and slot steps. A conflicting historical run whose conclusion is `failure` becomes a `failure` outcome **with that scope**; one whose conclusion is `success` becomes `success` with that scope. If the markers disagree on scope, fall back to unknown scope as now. Then let the run go through the normal paths unchanged: `is_archive_request` (so archive recoveries never become live failures), the slot partial-health watchdog handoff, and scoped recovery (so a later verified daily success closes the issue). A conflicting **event** run still raises.

One offline test per finding:
1. A conflict opens an issue, then a later verified daily success closes it.
2. A pre-fix archive recovery with both `verified-recovery` and spurious `success` markers never produces a `capture-failed` issue.
3. A pre-fix partial slot with both markers is left to the watchdog.

Keep the existing tests green, including the replay of the observed 6–8 December sequence with zero issue writes.

Gates: `python3 -m unittest discover -s scripts/ci`, `-s pipeline/tests`, `-s scripts/geo/tests`, and `ruby scripts/ci/check_capture_workflow.rb`. No network, no git, no ledger writes, no absolute paths.

Evidence: this run is `gpt-6.2-sol` at `high` effort, stage `fix-review-capture-report`. Take the session timestamp from the logger's `.prompt.md` filename. Add a Review row keyed `Review · 8 Dec 2026 · capture report fix` linking the review file above, and a Fix row keyed `Fix · 8 Dec 2026 · capture report review` linking `evidence/sessions/<that timestamp>-fix-review-capture-report.md` with `see ledger`. Write no other summary file.

Finish with: how a contradiction is now resolved, and each finding's test.
