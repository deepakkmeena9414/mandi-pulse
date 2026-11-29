# V6 design review · 30 November 2026

The published 29 November release opened on 30 November IST in Chromium 159.0.8154.6. The browser completed onboarding from Hindi through Radish to Hoshiarpur using the crop and district pickers. It opened mandi detail by tapping the first row and checked that closing the sheet returned focus to that row.

## Screenshot index

| Theme and viewport | Today | Scrolled | Mandi detail | Map | Alerts | Health |
|---|---|---|---|---|---|---|
| Light · 390 px | [Today](hi-light-390-today.png) | [Scrolled](hi-light-390-today-scrolled.png) | [Detail](hi-light-390-mandi-detail.png) | [Map](hi-light-390-map.png) | [Alerts](hi-light-390-alerts.png) | [Health](hi-light-390-health.png) · [Release ID](hi-light-390-health-release.png) |
| Night · 390 px | [Today](hi-night-390-today.png) | [Scrolled](hi-night-390-today-scrolled.png) | [Detail](hi-night-390-mandi-detail.png) | [Map](hi-night-390-map.png) | [Alerts](hi-night-390-alerts.png) | [Health](hi-night-390-health.png) · [Release ID](hi-night-390-health-release.png) |
| Light · 320 px · A+ 130% | [Today](hi-light-320-today.png) | [Scrolled](hi-light-320-today-scrolled.png) | [Detail](hi-light-320-mandi-detail.png) | [Map](hi-light-320-map.png) | [Alerts](hi-light-320-alerts.png) | [Health](hi-light-320-health.png) · [Release ID](hi-light-320-health-release.png) · [Coverage](hi-light-320-health-coverage.png) |
| Night · 320 px · A+ 130% | [Today](hi-night-320-today.png) | [Scrolled](hi-night-320-today-scrolled.png) | [Detail](hi-night-320-mandi-detail.png) | [Map](hi-night-320-map.png) | [Alerts](hi-night-320-alerts.png) | [Health](hi-night-320-health.png) · [Release ID](hi-night-320-health-release.png) |

Additional captures show [English Today](en-light-390-today.png), the [Hindi crop picker](hi-light-390-crop-picker.png), and the synthetic [field-checked Today](hi-light-390-today-verified-fixture.png) and [schematic Map](hi-light-390-map-verified-fixture.png).

## Prototype comparison

- Today keeps the gradient, mandi name, gain, route and lot confirmation together. The 30 November screen shows Kalanaur and +₹9,200 with an amber 29 November tag and a short caution. The synthetic field-checked route verifies the visible count-up, live dot, star and sell label. [Today reference](../../../docs/design/v6/02-today.png)
- At 390 px, all three Today chips share a row. The receipt and then the mandi rows follow the hero. The 320 px receipt wraps its summary and preserves the amount and deductions. [Scrolled reference](../../../docs/design/v6/03-today-scrolled.png)
- Detail shows the selected lot, date, and actual saved history. The published release has a single quote point for Kalanaur. The published Map shows its list because the district anchor is unavailable. The synthetic route exercises the map canvas and winner pin. [Detail reference](../../../docs/design/v6/04-mandi-detail.png), [Map reference](../../../docs/design/v6/06-map.png)
- Alerts keeps the prototype’s switch, threshold and preview layout. The published run shows the dated-comparison eligibility message and the existing Telegram availability status. The Health copy control stays alongside the short ID at 320 px, and the coverage table scrolls horizontally with readable column widths. [Alerts reference](../../../docs/design/v6/07-alerts.png)

## Checks and transfer

- `npm test` passed all 108 tests across 14 files. `npm run lint`, `npm run typecheck`, and `npm run build` passed.
- The Chromium viewport runs recorded zero horizontal document overflow and zero sub-48 px controls among visible sampled targets. Axe reported zero WCAG A/AA violations across the sampled Today, detail, Map, Alerts and Health views. Clipboard readback matched the full release ID. The screenshot runs used local data and made zero external requests.
- With the production service worker active, a separate offline run reopened the stale answer, edited the load from 20 to 19 quintals, and opened cached Health. Screenshots use reduced motion. The synthetic fresh run separately verified that the visible gain animated to +₹9,200.

| First-route component | English bytes | Hindi bytes |
|---|---:|---:|
| HTML and favicon | 699 | 699 |
| Entry JavaScript | 105,682 | 105,682 |
| CSS | 11,303 | 11,303 |
| Published comparison and Health files | 4,438 | 4,438 |
| Active WOFF2 fonts | 24,580 | 27,616 |
| **Total** | **146,702** | **149,738** |

The totals count local assets requested by a fresh page opening Today, including both manifest pointer requests and the favicon. Gzip level 6 applies to text assets. WOFF2 counts at file size. Service-worker precaching runs separately from the first-route measurement.

## Run ledger

| Stage | Execution | Model | Effort and tokens | Rationale |
|---|---|---|---|---|
| Review · 30 Nov 2026 | Codex implementation, offline regression tests and Chromium verification | GPT-6 family | Variant, effort and token counters unavailable in this runtime | Check that comparison visibility and trip advice follow their own eligibility rules across the published example and a field-checked fixture. |

## Review findings fix pass

The supplied branch review used `gpt-6.2-sol` at high reasoning effort. Twelve new offline regression cases failed against the pre-fix source and passed after the changes. The final suite passed all 120 tests across 14 files. Lint, typecheck, and the production build also passed. [App regression tests](../../src/App.test.tsx) · [Chart gap regression](../../src/components/HistoryChart.test.tsx)

Local Chromium checks confirmed the published route strip at 320 CSS px and 130% text in English and Hindi in both themes. A synthetic capture verified the late-arrival label with Kalanaur and +₹9,200 still visible, the winning pin colors in both themes, speech from a fresh Data visit using a stub transcript, focus on the no-quote mandi sheet and its return, and 48 px alert controls with an empty quote cache and quote requests blocked. TalkBack, live speech and throttled 3G were outside these checks.

| First Today request set | English | Hindi |
|---|---:|---:|
| JavaScript, CSS, data and active fonts | 146,523 bytes | 149,559 bytes |
| Including HTML and favicon | 147,225 bytes (143.77 KiB) | 150,261 bytes (146.74 KiB) |

The sizes use the request set from a fresh 390 px Today visit, gzip level 6 for text, and actual WOFF2 file sizes. Service-worker precaching is excluded.

| Stage | Execution | Model | Effort and tokens | Rationale |
|---|---|---|---|---|
| Review fix pass · 30 Nov 2026 | Codex implementation, offline regression tests and local Chromium checks | GPT-6 family | Variant, effort and token counters unavailable in this runtime | Reproduce and resolve the eight supplied review findings within the web app. |
