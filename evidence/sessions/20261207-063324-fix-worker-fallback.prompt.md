FIX stage · branch `perf/national-shell-budget` (PR #43). Maintainer review of your last fix pass found one regression. Fix only this.

In `web/src/main.tsx`, a cold national visit (no controlling worker) now registers the service worker only on the `mandi-comparison-painted` event, which `NationalToday` dispatches only after a comparison paints on the Today view. A farmer who never reaches a comparison on that visit (stays on the welcome or state/district/crop picker, opens a gross-price-only state, opens Settings, Data health or Onboarding, or hits a load error) never gets the worker: no offline shell and no shell-update checks.

Keep the deferral for the comparison journey, but add a bounded fallback so every cold national visit registers the worker: register on whichever comes first of the painted event or the page being idle a fixed time after `load` (choose the delay so it stays after a throttled first comparison in your audit, and put the reason in a comment). Register exactly once. The pilot build keeps registering on `load` exactly as before.

Add tests: a cold national visit that never paints a comparison still registers once after the fallback; a visit that paints registers once on the event and not again on the fallback; the pilot path is unchanged. Rerun web lint, typecheck, all tests, both production builds and the throttled audit (`--matrix --throttle --verify`; use `CHROME_PATH` if set) and confirm worker traffic still starts after the comparison paint in every worker-on case. Update `web/evidence/national-shell-budget/README.md` only where numbers or behaviour changed.

Constraints: no new dependencies, no git, no writes to `evidence/ledger.csv`, no secret or absolute local path in any file (the last summary linked absolute paths: use repository-relative links).

Evidence row: this run is `gpt-6.2-sol` at `medium` effort, stage `fix-worker-fallback`. Add one `EVIDENCE.md` Fix row with exactly that model and effort, link `evidence/sessions/<timestamp>-fix-worker-fallback.md`, and write `see ledger` in the token column.

Finish with: the change, the test names, and the worker-on timing range after the change.
