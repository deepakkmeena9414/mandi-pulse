# Build and Review · 2 December 2026 quote carry-forward

A fresh Chromium profile reproduced the deployed Ujjain soybean screen at 09:30 IST. The page said “Today’s prices are in” and “Today’s quotes · 2 Dec” and showed “No matching quotes.” The active capture completed at 09:09 IST with 238 national rows and a source timestamp of 08:30 IST. The 1 December capture had 5,746 rows. [Deployed app](https://deepakkmeena9414.github.io/mandi-pulse/) · [Public release pointer](https://deepakkmeena9414.github.io/mandi-pulse/data/v1/latest.json)

The replay restored the public November and December archive assets and verified their SHA-256 digests against the GitHub Releases metadata. It used the existing archive recovery command for 2 December. The rebuilt release is `fa3170c8f2285821052229a96463eaf81b9343ba4d199b636cfd07e0197ae604`. Its active capture has the same raw checksum as the deployed release. Data health records 238 raw rows, 234 screened rows and 1,755 carried price rows across the pilot. [November archive](https://github.com/deepakkmeena9414/mandi-pulse/releases/tag/data-archive-2026-11) · [December archive](https://github.com/deepakkmeena9414/mandi-pulse/releases/tag/data-archive-2026-12)

The app’s quote validator and trip calculator measured the exact lot `Soyabeen` / `FAQ` with the same 20 q load and ₹20 per vehicle-km in each release. Rankable mandis have eligible wholesale routes and quote and cost inputs.

| Ujjain soybean release | Rankable mandis | Quote dates |
|---|---:|---|
| Published 30 Nov fixture | 6 | Six on 30 Nov |
| Deployed 2 Dec | 0 | None |
| Rebuilt 2 Dec | 14 | Twelve on 30 Nov and two on 29 Nov |

The rebuilt catalogue kept Ujjain soybean for first open and recorded 14 rankable mandis. The leading estimate and nearest covered mandi are both Ujjain. The hero and detail display its 30 November quote date. [Published 30 November fixture](../../fixtures/published-2026-11-30/)

## Fresh-profile screenshots

Chromium 159.0.8154.6 used mobile emulation, empty storage, the production build and the rebuilt data. Each screenshot set starts in a new English profile at 09:30 IST on 2 December.

| Viewport and theme | Today | Today scrolled | Mandi detail |
|---|---|---|---|
| 430 × 932 light | [PNG](430-light-today.png) | [PNG](430-light-today-scrolled.png) | [PNG](430-light-detail.png) |
| 430 × 932 dark | [PNG](430-dark-today.png) | [PNG](430-dark-today-scrolled.png) | [PNG](430-dark-detail.png) |
| 320 × 932 light | [PNG](320-light-today.png) | [PNG](320-light-today-scrolled.png) | [PNG](320-light-detail.png) |

## Verification

- 67 pipeline tests, 26 release and operations tests, and 184 web tests passed. ESLint, TypeScript and the production build passed.
- Offline coverage exercised the seven-day boundary, expiry, exact lots, fresh prices, bundle restoration, same-day retention and recovery, first-open defaults, one-tap alternatives, quote dates, current-claim and alert gating, and health wording.
- Browser checks confirmed visible dates, keyboard opening and heading focus in detail, 48 px or larger links, and zero horizontal document overflow in the nine views. Hindi Today and detail reopened offline at 320 px in dark mode. The browser checks used desktop Chromium mobile emulation.
- Cold first-route transfer measured **134,854 bytes in English** and **143,960 bytes in Hindi**. The measurements include foreground HTML, JavaScript, CSS, data and fonts through font readiness and network idle. Text uses gzip level 6 and fonts use the encoded WOFF2 size. The measurement starts with an empty network cache and excludes the service worker’s background precache.
- At 400 kbps, 400 ms RTT and 4× CPU slowdown, a single cold navigation per language reached the usable hero in 5.34 seconds in English and 5.91 seconds in Hindi. The Chromium accessibility tree exposed the stale quote label in both runs.
- Build and review used Codex in the GPT-6 family. The exact variant, reasoning effort and token counters were unavailable. The review focused on quote provenance, retention on a fresh runner, current-price claims and the first-open transfer budget. [Run ledger](../../../evidence/ledger.csv)
