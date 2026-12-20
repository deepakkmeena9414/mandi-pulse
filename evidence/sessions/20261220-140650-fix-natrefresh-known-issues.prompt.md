FIX stage · new branch `fix/natrefresh-known-issues` from main (PR #49 is merged). National v2 is not live yet; we want it launch-ready. `docs/03-nationwide-plan.md` section "Known issues · national refresh" lists nine deferred issues found by two `codex review` runs on gpt-6.3-astra:
- `evidence/sessions/20261218-153450-review-natrefresh-astra.md` (issues 1–5)
- `evidence/sessions/20261220-072801-review-natrefresh-astra-2.md` (issues 6–9)

Read both review files and the table. Fix all nine, using the "Intended fix" column as the contract:

1. [P2] Change area → Madhya Pradesh while reconnecting: wait for the reconnect check, then show the new district list, or label the dated fallback if the check fails.
2. [P2] Reported prices → Tur while reconnecting: refresh Tur from the new release, or label the old prices as saved until replaced.
3. [P2] Tur pages saved from different releases: open the latest validated release first and keep pages from different releases separate (never mix page 1 of release A with page 2 of release B; never claim a page is unsaved when a validated copy exists).
4. [P2] Offline Soybean → Wheat in Ujjain: remember the offline choice and persist it once the same state, district and crop are verified online, so reload keeps Wheat.
5. [P3] Unsaved Dewas tapped offline from Ujjain's no-quotes screen: keep the current comparison visible and say Dewas wasn't saved for offline use.
6. [P2] Retry after Ujjain Soybean failed while the next release dropped Soybean: recheck the current release on Retry and label any older quote as saved, never live.
7. [P2] Dewas unavailable + release check failed: returning to Ujjain Soybean and switching to Wheat offline must open a validated saved comparison even though the picker's release check failed.
8. [P2] Nearby Dewas tapped, then Change area while Dewas loads: cancel the pending nearby selection when Change area opens; nothing is saved and Today is not left without confirmation.
9. [P3] Offline Change area → Reported prices with only a Ujjain comparison saved: list only states with validated saved price pages; show the no-saved-prices message when the list is empty.

Add one focused regression test per issue (name each test after its issue number) that fails on main and passes after the fix. Keep the pilot (non-national) build behaviour unchanged. Any new user-facing text needs Hindi and English strings in the existing i18n files, plain words a farmer understands.

Budgets: the national cold path must stay within the Chrome gate (max 145,000 B for any matrix row; main currently peaks at 144,064 B). Prefer putting new logic in lazily-loaded modules already off the cold path; mark pilot-only code `/* @__PURE__ */` where needed. Report national and pilot entry gzip before/after.

Docs: replace the "Known issues · national refresh" table in `docs/03-nationwide-plan.md` with a short "Resolved · national refresh (20 Dec 2026)" note listing the nine issues as fixed with their test names, keeping the links to both review files. Plain English, no hype.

Gates: lint, typecheck, all web tests (also once shuffled), both production builds, the three CI Python suites, `python3 -m unittest scripts.regions.test_regions`, release-gate test. Don't launch Chrome. No network, no git, no absolute paths.

Evidence: `gpt-6.3-astra`, `high`, stage `fix-natrefresh-known-issues`. Timestamp from the logger's `.prompt.md` filename. Add a Fix row keyed `Fix · 20 Dec 2026 · national refresh known issues (nine)` linking `evidence/sessions/<that timestamp>-fix-natrefresh-known-issues.md` with `see ledger`. Write no other summary file.
