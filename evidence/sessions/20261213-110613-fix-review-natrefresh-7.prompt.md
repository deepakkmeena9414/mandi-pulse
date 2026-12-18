FIX stage · continue on `fix/national-refresh` (head e3cf415). A delta `codex review --base 71de889` is saved at `evidence/sessions/20261213-110613-review-natrefresh-7.md`. Read it. Both findings are accepted. This is the final fix round for this PR: after it, the maintainer merges unless a P1 appears, and any further multi-failure edge cases become documented known issues for the national launch.

Keep the rules header in GrossPrices.tsx as the source of truth; update it if a rule changes, and keep every existing test passing unchanged.
1. [P2] Last-good rule for crop selection: when a crop selection's latest download fails, reopen the last saved copy of that crop (any validated release) with its original dates, a saved label and Retry. Release matching stays strict only for page-selector navigation.
2. [P2] The page selector keeps its release and stays visible through a failed reconnect until a replacement page actually loads; going offline again must never silently open another release's page.

One regression test per finding using the review's fixtures. Cold manual Ujjain Soybean comparison stays at six data requests. Gates: lint, typecheck, all web tests, both production builds, the three CI Python suites, the release-gate test. National entry JS at most 109,300 B gzip, CSS at most 8,355 B. No network, no git, no ledger writes, no absolute paths.

Evidence: stage `fix-review-natrefresh-7`, `gpt-6.2-sol`, `high`. Timestamp from the logger's `.prompt.md` filename. Add a Review row keyed `Review · 13 Dec 2026 · national refresh round 7` linking the review file above, and a Fix row keyed `Fix · 13 Dec 2026 · national refresh review round 7` linking `evidence/sessions/<that timestamp>-fix-review-natrefresh-7.md` with `see ledger`. Write no other summary file.
