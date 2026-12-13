FIX stage · continue on `fix/national-refresh` (head 71de889). A delta `codex review --base c5a32a6` is saved at `evidence/sessions/20261212-222851-review-natrefresh-6.md`. Read it. All three findings are accepted. This is the sixth round on the reported-prices offline/refresh logic and each round has introduced new edge cases; stop patching branches one by one.

First, restate in the GrossPrices.tsx header comment the small set of rules this screen follows (which release a route uses, when a pointer check runs, how saved pages are keyed by release and page, how Retry is consumed). Then make the code follow those rules with fewer special cases, so these hold together:
1. [P2] A dated fallback crop shard that returns 404 (retired) retries against the latest validated release, through the same retired-shard handler as the normal path.
2. [P2] Saved pages are matched by release and page: offline page changes stay within the release whose selector the farmer used; if that release's copy was not saved, say the page is unavailable (with the selector still visible) instead of opening another release's page.
3. [P3] After a failed Retry, allow one automatic follow-up pointer check, then wait for an explicit Retry or reconnect.

Keep every round-3, round-4 and round-5 regression test passing unchanged, plus one new test per finding. Cold manual Ujjain Soybean comparison stays at exactly six data requests. Gates: lint, typecheck, all web tests, both production builds, the three CI Python suites, the release-gate test. National entry JS at most 109,300 B gzip (now 109,059), CSS at most 8,355 B. No network, no git, no ledger writes, no absolute paths.

Evidence: stage `fix-review-natrefresh-6`, `gpt-6.2-sol`, `high`. Timestamp from the logger's `.prompt.md` filename. Add a Review row keyed `Review · 12 Dec 2026 · national refresh round 6` linking the review file above, and a Fix row keyed `Fix · 12 Dec 2026 · national refresh review round 6` linking `evidence/sessions/<that timestamp>-fix-review-natrefresh-6.md` with `see ledger`. Write no other summary file.

Finish with: the rules, each finding's fix and test, the request counts, and entry sizes.
