FIX stage · continue on `fix/national-refresh`. A third `codex review` is saved at `evidence/sessions/20261208-052558-review-natrefresh-3.md`. Read it. All five findings are accepted. The maintainer's real Chrome gate passed on d817971 (48 rows, max 144,434 B of 145,000, cold manual comparison exactly six data requests); keep it that way.

Fix each finding with one regression test:
1. [P2] When a refresh removes the saved district but keeps the crop the farmer just tried to choose, keep that attempted crop and ask only for the missing district. Choosing the replacement district must open and save the attempted crop, never `initial.current.cropId`.
2. [P2] The nearby-district shortcut must not commit a district against an unvalidated or superseded pointer. Apply Rule A: reuse the displayed pointer only if this page validated it, connectivity stayed uninterrupted and it is still current; otherwise revalidate (sharing any in-flight check) and, if the district is gone from the validated release, send the farmer to the district picker. The cold manual flow stays at exactly six data requests.
3. [P2] A state choice made while a Change area refresh is in flight awaits that check, then loads the state from the validated release (the renamed district must appear). If the check fails, fall back to the saved release with its saved label.
4. [P2] Reported prices: when a refresh's `gross/<state>/index.json` fails, keep the last validated index with its original date, labelled saved, with Retry. Generalise the cache fallback rather than duplicating it.
5. [P3] When a refresh removes the reported crop list while focus is inside it, move focus to the screen heading (or Back button).

Keep the change small and reuse the existing pointer-check and fallback helpers. Gates: lint, typecheck, all web tests, both production builds, the three CI Python suites, the release-gate test. National entry JS at most 109,300 B gzip (now 108,984) and CSS at most 8,355 B; report both. No network, no git, no ledger writes, no absolute paths. The maintainer will rerun the Chrome gate.

Evidence: this run is `gpt-6.2-sol` at `high` effort, stage `fix-review-natrefresh-3`. Take the session timestamp from the logger's `.prompt.md` filename, not the clock. Add a Review row keyed `Review · 8 Dec 2026 · national refresh round 3` linking the review file above, and a Fix row keyed `Fix · 8 Dec 2026 · national refresh review round 3` linking `evidence/sessions/<that timestamp>-fix-review-natrefresh-3.md` with `see ledger`. Write no other summary file.

Finish with: each finding's fix and test, the request-count tests still at six, and the entry sizes.
