# UI simplification · 30 November 2026

Chromium 159.0.8154.6 walked the local production build with the saved 29 November release. The browser used touch input, Asia/Kolkata, 1× device scale and reduced motion. The main screenshots use the clock at 00:42 IST on 30 November, so the prices are marked as dated. The fresh Data screenshot uses 21:05 IST on the capture date. External requests were blocked in the fixture walks.

| Viewport | Today | Receipt and list | Mandi detail | Info | Map | Alerts | Data |
|---|---|---|---|---|---|---|---|
| 430 × 932, light | [Today](hi-light-430-today.png) | [Scrolled](hi-light-430-today-scrolled.png) | [Detail](hi-light-430-mandi-detail.png) | [Info](hi-light-430-info.png) | [Fallback](hi-light-430-map.png) | [Alerts](hi-light-430-alerts.png) | [Dated](hi-light-430-data.png) · [Fresh](hi-light-430-data-fresh.png) |
| 430 × 932, night | [Today](hi-night-430-today.png) | [Scrolled](hi-night-430-today-scrolled.png) | [Detail](hi-night-430-mandi-detail.png) · [Actions](hi-night-430-mandi-detail-actions.png) | [Info](hi-night-430-info.png) | [Fallback](hi-night-430-map.png) | [Alerts](hi-night-430-alerts.png) | [Data](hi-night-430-data.png) |
| 320 × 932, light, 130% | [Today](hi-light-320-today.png) | [Receipt](hi-light-320-today-scrolled.png) · [List](hi-light-320-today-list.png) | [Detail](hi-light-320-mandi-detail.png) | [Info](hi-light-320-info.png) | [Fallback](hi-light-320-map.png) | [Alerts](hi-light-320-alerts.png) | [Data](hi-light-320-data.png) |
| 320 × 932, night, 130% | [Today](hi-night-320-today.png) | [Receipt](hi-night-320-today-scrolled.png) · [List](hi-night-320-today-list.png) | [Detail](hi-night-320-mandi-detail.png) | [Info](hi-night-320-info.png) | [Fallback](hi-night-320-map.png) | [Alerts](hi-night-320-alerts.png) | [Data](hi-night-320-data.png) |

[Light splash](hi-light-430-splash.png) · [Night splash](hi-night-430-splash.png) · [English Today](en-night-430-today.png) · [Language sheet](hi-light-430-language.png) · [Expanded Data](hi-light-430-data-technical.png) · [Offline Data](en-night-430-data-offline.png) · [Load error](hi-night-320-error.png)

## Prototype comparison

- The inline launch view uses the v6 arch and pulse mark above the skeleton. Chromium captured the splash while the entry script was held, then replaced it when the app mounted. The comparison carries the prototype’s gradient, large gain, route strip and lot control. The saved capture uses the dated tag. The synthetic field-checked route demonstrates the fresh sell tag and gold rank. [Splash reference](../../../docs/design/v6/01-splash.png) · [Today reference](../../../docs/design/v6/02-today.png) · [Field-checked fixture](hi-light-430-today-verified-fixture.png)
- The receipt still leads with the take-home total and the two trip totals. Below it, tapping a ranked row opens the calculation and the short source line opens assumptions. At 320 px the source and units wrap and the footer stays reachable. [Scrolled reference](../../../docs/design/v6/03-today-scrolled.png)
- The detail sheet keeps the prototype’s range rail and chart card. The saved Kalanaur quote displays one point at ₹1,700 with ₹1,670 and ₹1,730 bounds. Both actions sit below the breakdown in the sheet’s scroll flow. [Detail reference](../../../docs/design/v6/04-mandi-detail.png)
- Map retains the v6 canvas, rings and pin styling with synthetic anchors, and the saved release shows the ranked list. Alerts retains the switch, threshold and message card, with a confirmation action in the unconfirmed state. The shared header opens a compact language sheet with access to Settings. [Map reference](../../../docs/design/v6/06-map.png) · [Anchored fixture](hi-light-430-map-anchors-fixture.png) · [Alerts reference](../../../docs/design/v6/07-alerts.png) · [Language reference](../../../docs/design/v6/08-language.png)

## Verification

- All 130 offline tests passed. Lint, strict typecheck and the production build passed.
- Confirming the lot preserved scrollY at 72 px and focused the status in the hero in every viewport and theme combination. Escape returned focus from the mandi detail to its row. The alert confirmation action focused the hero’s confirm control.
- Chromium checked the market-name search URL for a missing gate and the coordinate URL for a synthetic gate. The navigation destination was verified locally from the rendered link.
- The sampled views had zero horizontal document overflow and no visible sampled buttons, links, selects or summaries below 48 CSS px. Axe found zero WCAG A/AA violations on the sampled views. Android TalkBack was outside the browser run.
- The service worker reopened the cached comparison and Data offline. Editing the saved load from 20 to 19 quintals updated the gain from ₹9,200 to ₹8,700. A separate Hindi run blocked published data, showed the error screen, and recovered when Retry could reach the local data.
- With gzip, 400 kbps downstream, 400 ms latency and 4× CPU throttling, the splash was captured at 1.62 s and the cold answer appeared at 5.42 s. This timing includes downloading the shell on a first visit. [Throttled splash](hi-night-430-splash-3g.png)

## Cold first-route transfer

Requests recorded on a fresh 430 × 932 Today visit. Text uses gzip level 6 and WOFF2 uses the file byte count. These totals exclude background service-worker precaching. The active Anek face is the sole font preload for its language.

| Component | English bytes | Hindi bytes |
|---|---:|---:|
| HTML and favicon | 1,616 | 1,616 |
| Entry JavaScript | 104,982 | 104,982 |
| Stylesheet | 11,211 | 11,211 |
| Published JSON | 4,483 | 4,483 |
| Active fonts | 24,580 | 27,512 |
| **Total** | **146,872** | **149,804** |

The summary’s 609 mandi count is tied to the saved capture digest. The health contract currently exposes per-crop counts that can overlap, so other releases show a total only when a verified total is available.

## Run ledger

| Stage | Execution | Model | Effort and tokens | Rationale |
|---|---|---|---|---|
| Review and Build · 30 November 2026 | Codex implementation, offline regressions and production Chromium walkthrough | GPT-6 family | Variant, effort and token counters unavailable in this runtime | Finish the interrupted v6 changes and verify mobile interaction, dated data and first-route transfer. |
