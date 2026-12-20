FIX stage, round 2 · same branch. A `codex review` on gpt-6.3-astra of your nine-issue fix is saved at `evidence/sessions/20261220-145324-review-known-issues-astra.md`. Read it. All three findings are accepted; two are regressions against main, so fix them without reopening any of the nine issues.

1. [P2] Back to saved must not cancel a comparison refresh. Keep comparison refreshes separate from the cancellable area checks, so returning to Today still applies the verified successor (or shows the saved-data warning).
2. [P2] A failed request must not throw away valid picker shards. Invalidate the picker only when its session is really unusable; still recheck the pointer on Retry.
3. [P3] Pass the selection's activity guard into the write callback and check it immediately before `cache.put()`, so a cancelled Dewas selection is never saved even if `save()` waited on a Web Lock.

Add one regression test per finding (reproduce the review's scenario) that fails before and passes after. Keep all nine issue tests green. Same budget rule: national cold path must stay under the Chrome gate; report national and pilot entry gzip.

Gates: lint, typecheck, all web tests (also once shuffled), both production builds, the three CI Python suites, `python3 -m unittest scripts.regions.test_regions`, release-gate test. Don't launch Chrome. No network, no git, no absolute paths.

Evidence: `gpt-6.3-astra`, `high`, stage `fix-known-issues-review`. Timestamp from the logger's `.prompt.md` filename. Add a Review row keyed `Review · 20 Dec 2026 · national refresh known-issues fix (Astra)` linking the review file above, and a Fix row keyed `Fix · 20 Dec 2026 · known-issues review findings` linking `evidence/sessions/<that timestamp>-fix-known-issues-review.md` with `see ledger`. Write no other summary file.
