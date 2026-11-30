# Review of the 30 November first open

The production build replayed the unchanged public 30 November release from the India runner. The fixture keeps the manifest, catalogue, Ujjain routes, state market registry, Madhya Pradesh soybean quotes, accompanying rules and boundaries, Health report, and history for the local matching quotes. The capture timestamp is 30 November 2026 at 22:10 IST. [Offline fixture](../../fixtures/published-2026-11-30/) · [Public manifest](https://deepakkmeena9414.github.io/mandi-pulse/data/v1/latest.json)

The app opens on Ujjain soybean FAQ with a 20 q load, a ₹20 per vehicle-km tractor-trolley rate and a 0% fee. Ujjain is the nearest covered mandi at 25 km and has the highest estimated net at ₹7,450/q. Sailana reports ₹7,600/q gross. Its 96 km route brings the estimate to ₹7,408/q, leaving Ujjain ahead by ₹840 per trip. The screen labels the costs as examples.

Indore and Badnawar reported the same Soyabeen FAQ lot at ₹7,600/q and ₹7,488/q. The release includes both in the market registry and provides Ujjain route distances of 89 km and 68 km. Neither market's list of covered crops includes soybean. Their reported modal prices appear under “Outside trip coverage for this crop.” Quotes such as Ujjain Yellow FAQ appear with their own variety and grade under “Other varieties or grades.”

## Fresh-profile screenshots

Captured with Playwright 1.65.1 and Chromium Headless Shell 159.0.8154.6 in mobile emulation. Each run started with an empty browser profile and used English, system theme and the app's example costs. The test clock was set to 22:20 IST on the release date.

| Viewport | Today | Today scrolled |
|---|---|---|
| 430 × 932 light | [PNG](430-light-today.png) | [PNG](430-light-today-scrolled.png) |
| 430 × 932 dark | [PNG](430-dark-today.png) | [PNG](430-dark-today-scrolled.png) |
| 320 × 932 light | [PNG](320-light-today.png) | [PNG](320-light-today-scrolled.png) |

[Other varieties or grades, 430 light](430-light-other-lots.png)

All six requested views had zero horizontal document overflow and zero axe 4.14.1 WCAG 2.1 A/AA findings. A separate browser run reopened the comparison with an active service worker and networking disabled, then switched to Hindi and repeated the layout and axe checks. Android TalkBack and mobile Lighthouse were outside this verification.

## First-route budget

The English first-route payload measured **149,131 bytes** at either 430 px theme and **147,813 bytes** at 320 px light. The totals include HTML, favicon, CSS, JavaScript, the selected published data and Health files, and the active WOFF2 assets. Text sizes use gzip level 6. WOFF2 uses file size. The broader viewport also requested the sparkline and history code. Background service-worker precaching and requests after scrolling are outside the totals.

Hindi messages and secondary-screen styles now load on demand. The Latin display face keeps the same glyphs and tabular numerals with a smaller subset that omits the kerning table.

`npm test` passed 160 tests in 16 files. `npm run lint`, `npm run typecheck` and `npm run build` passed.

| Stage | Execution | Model | Effort and tokens | Rationale |
|---|---|---|---|---|
| Review | Codex implementation, offline regressions, production build and Chromium checks | GPT-6 family | Exact variant, effort and token counters unavailable in this runtime | Replay the first live release to verify the nearest-mandi result, every displayed grouping reason and the mobile transfer budget. |
