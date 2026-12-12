FIX stage · continue on `fix/national-refresh`. A fourth `codex review` (base d817971, head d4c204f) is saved at `evidence/sessions/20261212-211410-review-natrefresh-4.md`. Read it. All four findings are accepted. The maintainer's real Chrome gate passed on d4c204f (48 rows, max 144,504 B of 145,000, cold manual comparison exactly six data requests); keep it that way.

Fix each finding with one regression test, keeping the change small and local:
1. [P2] Reported prices offline: when the in-memory index and the validated saved directory (`listSavedGross()`) both exist for a state, the saved directory's entries win for picking which page to reopen offline, so a farmer who saved only page 2 of Tur reopens page 2, not a missing page 1.
2. [P2] A failed `gross/<state>/index.json` fallback stays local to that route. Never overwrite the shared validated `latest` entry with the predecessor; Back must show the validated successor's state directory. Retry that still fails keeps the saved notice and Retry visible.
3. [P2] Change area: a state choice awaits only a pointer check that belongs to the current area change. A check cancelled by Back-to-saved is not awaited; offline, use the saved validated district list immediately.
4. [P2] Reported-prices Retry is consumed once. After a successful Retry, later navigation (choosing a crop) must not refetch `latest.json`, stable health or the catalogue. Add a request-count assertion.

Gates: lint, typecheck, all web tests, both production builds, the three CI Python suites, the release-gate test. National entry JS at most 109,300 B gzip (now 109,057) and CSS at most 8,355 B; report both. No network, no git, no ledger writes, no absolute paths. The maintainer will rerun the Chrome gate.

Evidence: this run is `gpt-6.2-sol` at `high` effort, stage `fix-review-natrefresh-4`. Take the session timestamp from the logger's `.prompt.md` filename, not the clock. Add a Review row keyed `Review · 12 Dec 2026 · national refresh round 4` linking the review file above, and a Fix row keyed `Fix · 12 Dec 2026 · national refresh review round 4` linking `evidence/sessions/<that timestamp>-fix-review-natrefresh-4.md` with `see ledger`. Write no other summary file.

Finish with: each finding's fix and test, the request-count tests still at six, and the entry sizes.
