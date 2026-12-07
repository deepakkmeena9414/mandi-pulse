Cold national visits now register the service worker exactly once. Registration starts when the first comparison paints and its fonts settle, or at browser idle 12 seconds after `load`, whichever comes first. The idle callback has a one-second timeout. The pilot still registers on `load`. A cold Welcome visit installed the worker once and reopened offline without painting a comparison.

Web lint, typecheck, all 344 tests, both production builds, and the throttled audit passed. I updated the [budget evidence](web/evidence/national-shell-budget/README.md) and added one Fix row to [EVIDENCE.md](EVIDENCE.md).

**New tests**

- `registers once at the idle fallback when a cold national comparison never paints`
- `registers once on the cold national comparison paint and skips the fallback`
- `uses the national fallback timer if the browser has no idle callback`
- `keeps pilot registration on load only`

In all **24 worker-on cases**, worker traffic started **3.3–465.2 ms after comparison paint**.