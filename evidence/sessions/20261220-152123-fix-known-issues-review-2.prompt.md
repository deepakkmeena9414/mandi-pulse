FIX stage, round 3 · same branch. A second `codex review` on gpt-6.3-astra is saved at `evidence/sessions/20261220-152113-review-known-issues-astra-2.md`. Read it. Findings 1–3 are accepted. Finding 4 (evidence paths) is already handled by the maintainer; do not touch existing evidence files.

1. [P2] Reconnect must reuse the validated state shard: pass the matching state and district from the shared reconnect result into `pickState()` so choosing Madhya Pradesh never downloads `states/mp.json` again.
2. [P2] Regression vs main: when refreshing a saved-directory selection, an authoritative removal of gross coverage (`hasGross: false` in a valid successor) must show the successor's no-reports message, not "update failed". Keep release isolation for offline pages; only a failed request keeps the old prices labelled as saved.
3. [P3] When two saved releases share a capture label, add a localized distinguishing detail (e.g. verification time or saved page) to the crop button and its accessible name, Hindi and English.

One regression test per finding, reproducing the review's scenario, failing before and passing after. Keep all twelve existing issue/review tests green. Same budget rule; report national and pilot entry gzip.

Gates: lint, typecheck, all web tests (also once shuffled), both production builds, the three CI Python suites, `python3 -m unittest scripts.regions.test_regions`, release-gate test. Don't launch Chrome. No network, no git, no absolute paths in anything you write.

Evidence: `gpt-6.3-astra`, `high`, stage `fix-known-issues-review-2`. Timestamp from the logger's `.prompt.md` filename. Add a Review row keyed `Review · 20 Dec 2026 · known-issues fix second pass (Astra)` linking the review file above, and a Fix row keyed `Fix · 20 Dec 2026 · known-issues second review findings` linking `evidence/sessions/<that timestamp>-fix-known-issues-review-2.md` with `see ledger`. Write no other summary file.
