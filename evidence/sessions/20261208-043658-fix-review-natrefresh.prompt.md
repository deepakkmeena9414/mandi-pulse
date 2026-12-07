FIX stage · continue on `fix/national-refresh` (your snapshot work is committed; Chrome matrix 48/48 at 143,859 B max). A `codex review` of it is saved at `evidence/sessions/20261208-043642-review-natrefresh.md`. Read it. All seven findings are accepted. Several are **regressions against `main`**, so start by writing down the two rules your design must keep, then fix every finding under them:

- **Rule A, committing:** a selection is saved and shown as live only after it has been validated against a fresh pointer check (`latest.json`). A pending refresh must either be awaited or re-run before committing; a predecessor still marked live must never win over an in-flight successor check.
- **Rule B, browsing:** when the pointer check fails (offline, 503), every read-only surface (reported prices directory, district shortlist from location, picker browsing, Data Health) keeps using the last validated displayed release, labelled as saved data with its date. Losing the pointer must never turn usable fallback data into an error.

Findings (one test each, extending your race harness where it fits):
1. [P2] Picker choice made during a reconnect refresh validates against the refresh (Rule A).
2. [P2] "Change area" rechecks `latest.json` on entry when no check is in flight, so a renamed or changed catalogue is picked up online.
3. [P2] Reported prices stay browsable from the last-good entry with a saved-data label when the pointer is unavailable (Rule B). Restore what `main` did here.
4. [P2] Location shortlists resolve from the validated displayed release when a reconnect check fails (Rule B), keeping the fresh-pointer requirement only for committing (Rule A).
5. [P3] When a refresh removes a focused shortlist suggestion, focus moves to "Use my current location".
6. [P3] Activating "Excluded crops" by keyboard keeps focus: keep the trigger mounted as a disclosure, or focus the panel heading or search field.
7. [P3] Data Health Retry keeps or restores focus across a release change, without showing the predecessor's count under the successor's date.

Also add one regression test per rule that compares against behaviour on `main` for: offline reopen of a saved selection, then Reported prices, then location, then picker browsing.

Gates: lint, typecheck, all web tests, both production builds, the three CI Python suites, the release-gate test. National entry JS within +900 B gzip of 108,110 (PR #48) and CSS within +100 B of 8,255; report them. No network, no git, no ledger writes, no absolute paths.

Evidence: this run is `gpt-6.2-sol` at `high` effort, stage `fix-review-natrefresh`. The session timestamp is in the logger's `.prompt.md` filename; do not read the clock for it. Add a Review row keyed `Review · 8 Dec 2026 · national refresh` linking the review file above, and a Fix row keyed `Fix · 8 Dec 2026 · national refresh review` linking `evidence/sessions/<that timestamp>-fix-review-natrefresh.md` with `see ledger`. Do not write any other session summary file.

Finish with: the two rules as implemented, each finding's fix and test, the main-parity tests, and the entry sizes.
