FIX stage · **National picker and refresh hardening** (branch `fix/national-refresh`, cut from `main` after PR #48, the v10 UI with regional imagery, merged). National v2 is not live yet (`PAGES_PROMOTE_V2` off); this must be solid before it is enabled.

Read first: root `AGENTS.md`, `web/AGENTS.md`, the national picker contract in `docs/03-nationwide-plan.md`, then `web/src/components/NationalFlow.tsx`, `NationalChoices.tsx`, `NationalToday.tsx`, `web/src/lib/v2-comparison.ts` and `web/src/NationalFlow.test.tsx`. The last delta review of PR #48 is saved in the newest `evidence/sessions/*-review-v10-ui-6.md`. Read it: four open findings, all accepted.

The pattern behind them: a background release refresh (`ready()`) can land while the farmer is anywhere in the national flow (Today, crop picker, district picker, location request, Data Health), and several pieces of release-scoped state (picker entry, coverage date, crop and category options, show-more paging, location session, saved-selection fallback) are updated separately. Fix the class, not only the four instances:

1. Make one explicit, immutable "displayed release" snapshot the single source for every release-scoped value the flow reads, and swap it atomically when a refresh lands. Keep user state (route, search text, focus, open sheet) separate from it, and never change the route as a side effect of a refresh.
2. A selection made from a saved fallback must revalidate `latest.json` before it is treated as live. Seed the picker only from a successfully refreshed entry. Keep the saved-data warning until a live release has actually been confirmed. (Review finding 1.)
3. "Use my location" must work after a refresh in any picker step: create the picker session for the displayed release when location is requested. (Finding 2.)
4. When a refresh removes the selected crop category, reset the filter to All categories while keeping the search text. (Finding 3.)
5. When a refresh removes "Show more" or the focused option, move focus to the search field. (Finding 4.)
6. Add a small refresh-race test harness: a controllable delayed `latest.json` plus a successor release fixture that removes a crop, a category and enough crops to drop "Show more". Run every national screen through "refresh lands here": Today, crop picker with search, district picker, location request, Data Health and the saved fallback. Assert route, search, focus and release consistency for each.

Gates: lint, typecheck, all web tests, both production builds, the three CI Python suites, and the release-gate test. National entry JS and CSS within +600 B gzip of the PR #48 sizes (108,110 / 8,255 B); report them. No network, no git, no ledger writes, no absolute paths.

Evidence: this run is `gpt-6.2-sol` at `high` effort, stage `fix-national-refresh`. Add one `EVIDENCE.md` Fix row keyed `Fix · 8 Dec 2026 · national refresh hardening` linking `evidence/sessions/<timestamp>-fix-national-refresh.md` with `see ledger`.

Finish with: the snapshot design, each finding's fix, the harness and its scenario table, and the entry sizes.
