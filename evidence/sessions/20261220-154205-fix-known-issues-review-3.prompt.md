FIX stage, round 4 (final) · same branch. A third `codex review` on gpt-6.3-astra is saved at `evidence/sessions/20261220-154205-review-known-issues-astra-3.md`. Read it. All five findings are accepted:

1. [P2] Cancelling a state selection (Back to saved) must not drop a comparison refresh: apply its verified result or mark the retained snapshot as saved.
2. [P2] When the successor release has fewer gross pages, an obsolete part ID must fall back to the successor's available page, not "No matching quotes".
3. [P2] Keep the validated district from reconnect for the next picker step, so choosing Ujjain does not download it again.
4. [P2] Persist a verified offline choice even when the farmer navigates Change area before the refresh finishes, when no replacement selection was confirmed.
5. [P3] Deduplicate saved states keeping the first (newest) entry, so the offline directory uses the newest labels.

Root-cause it once: make the comparison refresh an independent task owned by the flow (not by picker navigation), with one place that either applies a verified successor (and persists exact IDs when nothing replaced it) or marks the snapshot saved. Then the picker only reuses validated state/district data. One regression test per finding, reproducing the review's scenario. Keep all fifteen earlier tests green. Same budget rule; report national and pilot entry gzip.

Gates: lint, typecheck, all web tests (also once shuffled), both production builds, the three CI Python suites, `python3 -m unittest scripts.regions.test_regions`, release-gate test. Don't launch Chrome. No network, no git, no absolute paths in anything you write.

Evidence: `gpt-6.3-astra`, `high`, stage `fix-known-issues-review-3`. Timestamp from the logger's `.prompt.md` filename. Add a Review row keyed `Review · 20 Dec 2026 · known-issues fix third pass (Astra)` linking the review file above, and a Fix row keyed `Fix · 20 Dec 2026 · known-issues third review findings` linking `evidence/sessions/<that timestamp>-fix-known-issues-review-3.md` with `see ledger`. Write no other summary file.
