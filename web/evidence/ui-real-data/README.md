# PR #7 web review fix evidence

Chromium 159.0.8154.6 served the production build with the real geography release generated offline from the committed 29 November 2026 snapshot. The release ID is `594130c0ca38077975d46440cb0df185a49c0ed29d9a4966f09cac85cd00a8e1`. The walks use 00:42 IST on 30 November so that the 29 November quotes appear as dated.

First open uses the published Ujjain district and the Soyabeen / FAQ lot, with six reported mandis and no saved trip costs. For the subsequent comparison captures, the browser entered a 10 q load, ₹20 per vehicle-km and zero fees as test inputs, then confirmed the lot. Those inputs show an estimated ₹13,720 extra per trip at Gautampura against Ujjain. Quote prices, routes and geographic anchors come from the publisher.

| Viewport and theme | First open | Today | Detail | Map | Alerts | Data | Info |
|---|---|---|---|---|---|---|---|
| 430 × 932 light | [First open](hi-light-430-first-open.png) | [Top](hi-light-430-today.png) · [Scrolled](hi-light-430-today-scrolled.png) | [Sheet](hi-light-430-detail.png) · [Breakdown](hi-light-430-detail-breakdown.png) | [Map](hi-light-430-map.png) | [Alerts](hi-light-430-alerts.png) | [Data](hi-light-430-data.png) | [Info](hi-light-430-info.png) |
| 430 × 932 dark | [First open](hi-dark-430-first-open.png) | [Top](hi-dark-430-today.png) · [Scrolled](hi-dark-430-today-scrolled.png) | [Sheet](hi-dark-430-detail.png) · [Breakdown](hi-dark-430-detail-breakdown.png) | [Map](hi-dark-430-map.png) | [Alerts](hi-dark-430-alerts.png) | [Data](hi-dark-430-data.png) | [Info](hi-dark-430-info.png) |
| 320 × 932 light, A+ 130% | [First open](hi-light-320-first-open.png) | [Top](hi-light-320-today.png) · [Scrolled](hi-light-320-today-scrolled.png) | [Sheet](hi-light-320-detail.png) · [Breakdown](hi-light-320-detail-breakdown.png) | [Map](hi-light-320-map.png) | [Alerts](hi-light-320-alerts.png) | [Data](hi-light-320-data.png) | [Info](hi-light-320-info.png) |
| 320 × 932 dark, A+ 130% | [First open](hi-dark-320-first-open.png) | [Top](hi-dark-320-today.png) · [Scrolled](hi-dark-320-today-scrolled.png) | [Sheet](hi-dark-320-detail.png) · [Breakdown](hi-dark-320-detail-breakdown.png) | [Map](hi-dark-320-map.png) | [Alerts](hi-dark-320-alerts.png) | [Data](hi-dark-320-data.png) | [Info](hi-dark-320-info.png) |

[English first open](en-light-430-first-open.png) · [Offline reopen](en-dark-430-offline.png) · [12-mandi Gonda map](hi-dark-320-map-gonda-12.png) · [Unknown Kukshi distance from Dhar](en-light-430-dhar-unknown-distance.png)

## Verification

- All 144 offline tests, ESLint, TypeScript and the Vite production build passed. The radish fixture verifies Kalanaur’s +₹420/q gain and ₹120/q freight. Confirming the rate and both contributing fees removes the example-cost label from that gain. A separate fixture distinguishes ₹0 extra from missing inputs in Alerts.
- Chromium checked the six Ujjain map markers and twelve Gonda markers for overlap and 48 px touch targets. The origin and OpenStreetMap licence link were present in both maps. The publisher supplies district anchors and market-site coordinates. For markets without a published gate point, the schematic places the marker by the district anchor.
- The Dhar walk checked that Kukshi’s null distance leaves its field empty, keeps freight off its quote and withholds the baseline. After a manual 12 km entry, the route uses that value and Dhar becomes the nearest covered mandi.
- Blocking each production chunk separately caused a visible recovery state. The district picker reopened on retry, the voice boundary stopped recognition and returned to the comparison, and reloading the detail route reopened the sheet. [Picker](en-light-430-rejected-onboarding.png) · [Voice](en-light-430-rejected-voiceoverlay.png) · [Detail](en-light-430-rejected-mandidetail.png)
- The mobile walks checked horizontal overflow, focus restoration from the detail sheet, visible touch targets and sampled axe WCAG A/AA rules. Android TalkBack and iOS Safari were outside the Chromium run. Safari instructions were checked in both languages by the Settings tests.

## Cold first-route transfer

Cold Chromium visits with gzip level 6 for text and file size for WOFF2. The measurement includes the release data, HTML and favicon and excludes background service-worker precaching. A separate service-worker run successfully reopened the default comparison offline.

| Resource | English bytes | Hindi bytes |
|---|---:|---:|
| HTML and favicon | 1,617 | 1,617 |
| Entry JS | 106,811 | 106,811 |
| CSS | 11,329 | 11,329 |
| Published data | 17,631 | 17,631 |
| Fonts | 11,584 | 9,432 |
| **Total** | **148,972** | **146,820** |

## Review ledger

| Stage | Execution | Model | Effort and tokens | Rationale |
|---|---|---|---|---|
| Review fix · 30 November 2026 | Codex implementation, offline test suite and production Chromium walks | GPT-6 family | Exact variant, effort and token counters unavailable in this session | Resolve ten findings in the web consumer and verify release compatibility, failure recovery and mobile transfer. |

## Build polish · 30 November 2026

The Today, Today scrolled and Map captures were refreshed for 430 light, 430 dark and 320 light at 130% text size. They use the same published release, clock and test costs described above. The six matching soybean quotes include one 175 km trip, so the map uses 100 and 200 km rings. Marker positions use straight-line distances from the district centre.

- All 149 offline tests, ESLint, TypeScript and the production build passed. Chromium checked the refreshed screens, the six numbered legend links, detail navigation and focus restoration, and offline reopening of Today and Map.
- Cold first-route transfer was 149,279 bytes in English and 147,127 bytes in Hindi, measured with gzip level 6 for text and file size for WOFF2. At 400 kbps, 400 ms latency and 4× CPU throttling, the Hindi lot row appeared in 5.46 seconds in one Chromium run.

| Stage | Execution | Model | Effort and tokens | Rationale |
|---|---|---|---|---|
| Build polish | Codex implementation, offline regressions and production Chromium walks | Exact model variant unavailable in this session | Effort and token counters unavailable in this session | Verify localized lot and district labels, distance-driven map scale, legend navigation and first-route transfer against the published Ujjain release. |
