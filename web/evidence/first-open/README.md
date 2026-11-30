# First-open review

The production build was served locally at `/mandi-pulse/` against the published 29 November 2026 release `594130c0ca38077975d46440cb0df185a49c0ed29d9a4966f09cac85cd00a8e1`. The first-open tests replay the unchanged published manifest and its required shards from [the offline fixture](../../fixtures/published-2026-11-29/). [Published manifest](https://deepakkmeena9414.github.io/mandi-pulse/data/v1/latest.json)

The Chromium screenshot runs used separate fresh profiles with empty localStorage before and after capture. They used the system theme and a fixed clock of 30 November 2026 at 12:42 IST. The capture failure banner comes from the published Health report for 30 November. The hero uses the dated 29 November quotes. [Published Health report](https://deepakkmeena9414.github.io/mandi-pulse/data/v1/health.json)

| Viewport | First open | Today scrolled | Gautampura detail |
|---|---|---|---|
| 430 × 932 light | [PNG](430-light-first-open.png) | [PNG](430-light-today-scrolled.png) | [PNG](430-light-detail.png) |
| 430 × 932 dark | [PNG](430-dark-first-open.png) | [PNG](430-dark-today-scrolled.png) | [PNG](430-dark-detail.png) |
| 320 × 932 light | [PNG](320-light-first-open.png) | [PNG](320-light-today-scrolled.png) | [PNG](320-light-detail.png) |

The fresh app opens Ujjain soybean and counts up to **+₹29,960 per trip** for Gautampura versus Ujjain. At 20 q, the estimates are ₹7,449/q and ₹5,951/q. The comparison uses ₹20 per tractor-trolley vehicle-km and a common 0% example fee.

The three browser runs verified the date, route, lot row, net and gain. They measured a 14 px gap between the hero and calculation, found zero horizontal document overflow and zero axe WCAG 2.1 A/AA findings on the captured views, and confirmed focus on the detail heading. A 320 px dark-mode run switched to Hindi, checked both example-cost labels and all three vehicle rates, and verified keyboard focus return after closing the trip editor. A separate run with an active service worker reopened the dated comparison offline with empty localStorage. The offline regression suite covers published and farmer-entered cost precedence, Dhar’s unknown Kukshi distance, and the field-verification gate.

The English first-route transfer was **149,761 bytes** in all three captures, including HTML, favicon, JavaScript, CSS, published data and active fonts. Text files were measured at gzip level 6 and WOFF2 at file size. The request set excludes service-worker precaching and resources fetched after scrolling.

`npm test` passed 152 tests across 16 files. `npm run lint`, `npm run typecheck` and `npm run build` passed.

| Stage | Execution | Model | Effort and tokens | Rationale |
|---|---|---|---|---|
| Review | Codex implementation, offline regressions and Chromium checks | GPT-6 family | Variant, effort and token counters unavailable in this runtime | Verify the deployed first-open failure using the same release and empty settings, including the unknown-distance boundary. |

Checks used desktop Chromium with mobile emulation. Android TalkBack and mobile Lighthouse were outside this verification.
