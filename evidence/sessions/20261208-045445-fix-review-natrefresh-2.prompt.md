FIX stage · continue on `fix/national-refresh`. A second `codex review` is saved at `evidence/sessions/20261208-045445-review-natrefresh-2.md`. Read it. All six findings are accepted.

**The P1 is confirmed in a real browser.** The maintainer ran `node web/scripts/measure-national-shell.mjs --verify --matrix --throttle` on the frozen replay, and it failed at its own assertion (`8 !== 6` data requests). The logged cold manual Ujjain soybean waterfall was:

`latest.json, health.json, catalogue.json, states/mp.json, districts/mp-ujjain.json, latest.json, health.json, quotes/mp/soybean.json`

Rule A must not re-fetch a pointer that this page validated moments ago in the same uninterrupted flow. Refine it: a selection may reuse the displayed release's pointer check when that check succeeded in this page session, no offline/online transition or failed check has happened since, the entry did not come from a saved fallback, and no refresh is in flight. Otherwise revalidate (sharing any in-flight check). Keep the cold first comparison at exactly six data requests. **Restore any test expectation you relaxed to seven requests back to six**, and add a test asserting the six-request waterfall for a cold manual visit, plus one that a selection after an offline→online transition does revalidate.

Then fix the remaining findings, one test each:
2. [P2] When reconnect validation rejects a removed crop, keep the last-good comparison parked but update the picker to the validated successor (Wheat gone, Buckwheat offered; Retry must not resubmit Wheat).
3. [P2] Data Health: track whether the stable `health.json` status was validated separately from coverage. If it fails, label the shown status as saved with its time and keep a Retry for the live check; never show the previous slot's "Complete" as current.
4. [P2] Reported prices opened directly revalidate on reconnect, and use the dated fallback only if the check fails.
5. [P3] After a successful GPS retry replaces the focused retry button, move focus to the shortlist heading or first suggestion.
6. [P3] After a successful exclusions Retry, move focus to the exclusions search field or disclosure trigger.

Gates: lint, typecheck, all web tests, both production builds, the three CI Python suites, the release-gate test. National entry JS within +900 B gzip of 108,110 (PR #48) and CSS within +100 B of 8,255; report them. No network, no git, no ledger writes, no absolute paths. The maintainer will rerun the Chrome gate.

Evidence: this run is `gpt-6.2-sol` at `high` effort, stage `fix-review-natrefresh-2`. Take the session timestamp from the logger's `.prompt.md` filename, not the clock. Add a Review row keyed `Review · 8 Dec 2026 · national refresh round 2` linking the review file above, and a Fix row keyed `Fix · 8 Dec 2026 · national refresh review round 2` linking `evidence/sessions/<that timestamp>-fix-review-natrefresh-2.md` with `see ledger`. Write no other summary file.

Finish with: the refined Rule A, each finding's fix and test, the restored request-count tests, and the entry sizes.
