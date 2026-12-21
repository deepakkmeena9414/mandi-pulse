FIX stage · new branch `fix/known-issues-final` from main (PR #64 merged). A final `codex review` on gpt-6.3-astra of #64 is saved at `evidence/sessions/20261221-110252-review-known-issues-astra-4.md`. Read it (the third finding is duplicated). All three findings are accepted; each is a regression against #49, so fix them without reopening any of the twenty earlier issue/review tests in `web/src/NationalFlow.test.tsx`.

1. [P2] A delayed comparison refresh must not restore a superseded release as live after `confirm()` has verified a newer one: track release order (not just task identity), and keep the saved label or revalidate when a newer release was already observed.
2. [P2] In GrossPrices, an older parent refresh must not replace a crop the gross screen verified on a newer release: compare verification order before switching releases.
3. [P2] Carry the verified picker documents (catalogue, state, district) into crop confirmation, or reuse the compatible picker session when the release is unchanged, so choosing another crop never re-downloads them.

Fix the shared root: give every verified release an increasing order in the flow, and let only a newer-or-equal verification replace what is shown. One regression test per finding, reproducing the review's scenario, failing before and passing after. National cold path must stay under the Chrome gate (main peaks at 144,366 B of 145,000 B); report national and pilot entry gzip.

Gates: lint, typecheck, all web tests (also once shuffled), both production builds, the three CI Python suites, `python3 -m unittest scripts.regions.test_regions`, release-gate test. Don't launch Chrome. No network, no git, no absolute paths in anything you write.

Evidence: `gpt-6.3-astra`, `high`, stage `fix-known-issues-final`. Timestamp from the logger's `.prompt.md` filename. Add a Review row keyed `Review · 21 Dec 2026 · merged known-issues fix (Astra)` linking the review file above, and a Fix row keyed `Fix · 21 Dec 2026 · release-order guard for refreshes` linking `evidence/sessions/<that timestamp>-fix-known-issues-final.md` with `see ledger`. Write no other summary file.
