FIX stage · continue on `fix/national-refresh` (head c5a32a6). A delta `codex review --base d4c204f` is saved at `evidence/sessions/20261212-214719-review-natrefresh-5.md`. Read it. All four findings are accepted; two are regressions from your round-4 change, so re-read that diff first. The maintainer's Chrome gate passed on c5a32a6 (48 rows, max 144,511 B, cold manual comparison six data requests); keep it that way.

Fix each with one regression test, using the review's offline fixtures:
1. [P2] When a successor's state gross index fails and the picker falls back to the dated predecessor index, crop links from that fallback picker load the predecessor's shard (the dated fallback stays local to that state route; Back still shows the validated successor catalogue).
2. [P2] Offline page selector: an explicit first-page ID (`/001`) resolves to the saved first page (saved under `first`) when they are the same validated page.
3. [P3] A Retry whose pointer request fails does not consume the check; a later navigation or Retry may recheck (bounded: one check per navigation), while a successful check is still reused.
4. [P3] The offline saved directory does not show the comparison release's capture/feed header; omit it or show dates from the saved results themselves.

Before finishing, rerun all four round-4 regression tests and the round-3 ones; all must still pass. Gates: lint, typecheck, all web tests, both production builds, the three CI Python suites, the release-gate test. National entry JS at most 109,300 B gzip (now 109,064), CSS at most 8,355 B. No network, no git, no ledger writes, no absolute paths.

Evidence: this run is `gpt-6.2-sol` at `high` effort, stage `fix-review-natrefresh-5`. Take the session timestamp from the logger's `.prompt.md` filename. Add a Review row keyed `Review · 12 Dec 2026 · national refresh round 5` linking the review file above, and a Fix row keyed `Fix · 12 Dec 2026 · national refresh review round 5` linking `evidence/sessions/<that timestamp>-fix-review-natrefresh-5.md` with `see ledger`. Write no other summary file.

Finish with: each finding's fix and test, the request-count tests, and the entry sizes.
