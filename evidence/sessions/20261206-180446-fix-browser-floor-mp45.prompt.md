REVIEW stage, second fix pass for **MP-45** (PR #25, branch `feat/mp45-v2-loading`). One portability finding from the maintainer's read of the fixed worker.

Read first: root `AGENTS.md`, `web/AGENTS.md`, `web/README.md`, `web/vite.config.ts`, `web/src/service-worker.js`, `web/src/lib/published.ts`, `web/src/lib/published-v2.ts` and their tests.

## Finding

**[P2] The offline path uses an API newer than the browsers the app is built for.** The static `Response.json()` exists only from Chrome 105 and Safari 17. The build has no explicit target, so Vite's default applies, which includes Safari 16. The service worker source is shipped as written, without transpiling.

- `web/src/service-worker.js` calls `Response.json()` twice in `install` and `activate`. On Safari 16 (every iPhone that cannot move past iOS 16) the install throws, so the worker never installs and the app silently has no offline shell.
- `web/src/lib/published.ts` (live in the pilot today) and `web/src/lib/published-v2.ts` use it to store saved comparisons, so on those phones a saved comparison cannot be reopened offline.

Required:

1. Replace every use with a response built from `JSON.stringify` with an explicit `Content-Type: application/json`, through one small shared helper for the page code and an equivalent inline helper in the worker. Stored responses must read back exactly as before (`response.json()`), and existing saved entries stay readable.
2. State the supported browser floor once, in `web/README.md` and `web/AGENTS.md`, and make the build agree with it: set an explicit `build.target` in `web/vite.config.ts` equal to the floor you document (keep Safari 16 and the current Chrome floor unless a measured reason says otherwise), and say that `service-worker.js` is not transpiled, so its syntax and APIs must be written for that floor by hand.
3. Add a guard test that fails when `web/src` (tests excluded) uses an API from a short, explicit list of ones newer than the floor: at least `Response.json(`, `Object.groupBy`, `Map.groupBy`, `Promise.withResolvers`, `AbortSignal.any`, `URL.canParse`, `URL.parse(`, `Array.fromAsync`, the `Set` methods `union`/`intersection`/`difference`, and iterator helpers. Check the list against the floor you document and adjust it. Read the worker source in the same test for syntax or APIs newer than the floor.
4. Check every other use of a newer API on the offline and saved-comparison paths (`navigator.locks` is already optional: confirm the fallback is tested).

## Constraints

No new runtime dependency and no polyfill bundle. The first route stays within 150,000 bytes (137,814 English, 147,179 Hindi today). Run `npm run lint`, `npm run typecheck`, `npm run test` and `npm run build` in `web/` and report the route sizes and the size of `sw.js`. Do not change the published v1 contract or any pipeline file. No git, no writes to `evidence/ledger.csv`, no secret or absolute local path in any file.

## Evidence row

This run is `gpt-6.2-sol` at `medium` effort, recorded by the session logger as stage `fix-browser-floor-mp45`. Add one `EVIDENCE.md` Review row with exactly that model and effort, link this session's summary (`evidence/sessions/<timestamp>-fix-browser-floor-mp45.md`; the logger has already written `<timestamp>-fix-browser-floor-mp45.prompt.md` there, which gives you the timestamp), and write `see ledger` in the token column. Never write "GPT-6 family" or "unavailable".

Finish with: the documented floor, each replaced call with its test, the guard test's list, the sizes, and anything you could not verify without a Safari 16 device.
