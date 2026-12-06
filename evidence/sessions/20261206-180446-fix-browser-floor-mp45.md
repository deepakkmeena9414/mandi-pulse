Fixed the MP-45 offline compatibility finding. The documented JavaScript and offline floor is **Chrome 107, Edge 107, Firefox 104, and Safari 16.0, including iOS 16.0**. Vite now targets those versions explicitly. The service worker ships without transpilation, so its syntax and APIs must support that floor directly. [Web README](~/Desktop/mandi-pulse-worktrees/mp45/web/README.md:3) · [Vite 7 browser targets](https://v7.vite.dev/guide/migration.html#default-browser-target-change)

All four cache writes now use `new Response(JSON.stringify(value), ...)` with `Content-Type: application/json`. The page readers share a helper, and the worker uses an inline equivalent. Existing cache entries remain readable.

| Replaced call | Regression coverage |
|---|---|
| Worker install marker | With the static factory disabled, writes and reads the marker and starts the worker again. [Worker tests](~/Desktop/mandi-pulse-worktrees/mp45/web/src/service-worker.test.ts:106) |
| Worker activation marker | Checks the activation number, tab control and offline lazy assets. A retention test also reads a legacy marker. |
| V1 saved comparison | Reopens newly written and legacy cache entries offline. [V1 tests](~/Desktop/mandi-pulse-worktrees/mp45/web/src/lib/published.test.ts:68) |
| V2 cache writer | Verifies the checked-at header, warm-pointer revalidation and offline reopening of new and legacy entries with Web Locks explicitly disabled. [V2 tests](~/Desktop/mandi-pulse-worktrees/mp45/web/src/lib/published-v2.test.ts:139) |

The [source guard](~/Desktop/mandi-pulse-worktrees/mp45/web/build/browser-floor.test.ts:8) flags `Response.json`, `Object.groupBy`, `Map.groupBy`, `Promise.withResolvers`, `AbortSignal.any`, `URL.canParse`, `URL.parse`, and `Array.fromAsync`. It also covers the seven newer Set methods and iterator construction, static helpers and instance helpers. It checks the raw worker as an ES2022 classic script and rejects regexp lookbehind, which Safari added in 16.4. The offline-path audit found no other required API above the floor. [Safari 16.4 release notes](https://webkit.org/blog/13966/webkit-features-in-safari-16-4/)

`npm run lint`, `npm run typecheck`, `npm run test`, and `npm run build` passed. **268 tests passed.** Local Chromium also verified fresh worker installation and offline reopening of v1 and v2 comparisons with the static factory and Web Locks disabled.

| Production measurement | Bytes |
|---|---:|
| English first route, 320 and 430 px | 137,906 |
| Hindi first route, 320 and 430 px | 147,271 |
| `sw.js`, raw / gzip | 10,748 / 4,818 |

Both first routes met the **150,000-byte** budget. One Review row records `gpt-6.2-sol`, `medium`, and `see ledger`. [Evidence index](~/Desktop/mandi-pulse-worktrees/mp45/EVIDENCE.md:24) · [Session summary](~/Desktop/mandi-pulse-worktrees/mp45/evidence/sessions/20261206-180446-fix-browser-floor-mp45.md)

Safari 16 device verification remains open for worker installation, cache persistence across restarts, offline reopening and rendering. Tailwind v4 lists Safari 16.4 as its upstream CSS floor. [Tailwind browser support](https://tailwindcss.com/docs/compatibility#browser-support)