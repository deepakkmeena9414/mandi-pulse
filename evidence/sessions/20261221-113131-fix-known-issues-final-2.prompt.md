FIX stage, round 2 · same branch. A `codex review` of your release-order guard is saved at `evidence/sessions/20261221-113131-review-known-issues-astra-5.md`. Read it (the second finding is duplicated). Both findings are accepted and both are regressions introduced by your patch:

1. [P2] Track release identity with verification order: a delayed comparison that verified the same release as the latest check must be accepted (equal release = apply), without overwriting newer verification metadata. Add a duplicate-delivery regression test.
2. [P2] When reusing a supplied district document, seed it into the release-scoped picker document cache (`preparePicker`), so later offline navigation back to that district opens the saved comparison without a request.

One regression test per finding, reproducing the review's scenario. Keep all 23 earlier issue/review tests green. National cold path must stay under the Chrome gate (this branch peaks at 144,570 B of 145,000 B); report national and pilot entry gzip.

Gates: lint, typecheck, all web tests (also once shuffled), both production builds, the three CI Python suites, `python3 -m unittest scripts.regions.test_regions`, release-gate test. Don't launch Chrome. No network, no git, no absolute paths in anything you write.

Evidence: `gpt-6.3-astra`, `high`, stage `fix-known-issues-final-2`. Timestamp from the logger's `.prompt.md` filename. Add a Review row keyed `Review · 21 Dec 2026 · release-order guard (Astra)` linking the review file above, and a Fix row keyed `Fix · 21 Dec 2026 · same-release refresh and district cache` linking `evidence/sessions/<that timestamp>-fix-known-issues-final-2.md` with `see ledger`. Write no other summary file.
