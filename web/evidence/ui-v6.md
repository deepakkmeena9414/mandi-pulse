# Vivid Bharat · Build evidence

The v6 pass applied the approved prototype to the published v1 web app. The comparison still uses exact-lot matching, the nearest covered mandi, and the decimal trip engine. The new interface keeps unconfirmed lots and example costs visible and keeps the saved release dated.

## Verification

- Vitest passed 98 tests in 13 files. The added cases covered the bilingual greeting, receipt math, sparkline visibility, map projection, speech matching and fallback, language availability, and reduced motion. The lot gate and existing offline regressions also passed.
- ESLint, strict TypeScript and the production build passed.
- Headless Chromium 159 checked Hindi and English in light and dark, at 390 px and at 320 px with 130% text. The reference-data runs covered Today, detail, map, voice, alerts, and language. The checks recorded no axe WCAG A/AA violations, visible tap targets below 48 px, horizontal document overflow, page errors, or external requests.
- The actual 29 November publisher files ran in the production app. After warming the service worker and history, Chromium reopened the saved comparison offline and allowed changing the load and reopening the history. This passed in English light and Hindi dark using the 29 November IST test clock.
- A separate run delayed the published pointer to check the cold-start animation cap, the warm-cache skip, and the reduced-motion splash and gain paths.

## Transfer

Counts use the production Today asset requests and the 29 November v1 Hoshiarpur release. Text uses gzip level 6 and WOFF2 uses file size. The second pointer request for Data Health is counted.

| Component | Bytes |
|---|---:|
| HTML and favicon | 696 |
| Entry JavaScript | 105,224 |
| CSS | 11,122 |
| Published v1 files and health | 4,431 |
| Active English fonts | 24,580 |
| Active Hindi fonts | 27,516 |
| **English first route** | **146,053** |
| **Hindi first route** | **148,989** |

The complete service-worker precache set and worker total 261,990 bytes. That set includes the initial shell, both font sets, the Noto fallback, lazy routes and install icons.

## Prototype decisions

The green hero and gold rank require a confirmed comparable lot. The same published example may show an estimate with labelled example costs. The map uses published coordinates and shows the ranking list when its district anchor is missing. The history schema supplies missing quotes without a holiday reason, so the chart labels an isolated break as “No quote.” Telegram delivery is shown as coming soon while preferences and preview stay on-device. The Hindi Anek face uses a compact weight with synthesized bold so the active fonts fit the route budget.

## Run ledger

| Stage | Role | Model | Effort | Evidence |
|---|---|---|---|---|
| Build | Implementation | Codex, GPT-6 family | Undisclosed by runtime | Screen implementation, production build and verification above |
| Review | Executed ux-polish | gpt-6.1-terra | low | Source review, then Hindi light captures at 390 px and 320 px with 130% text |

The implementation run's model variant, reasoning setting and per-run token counts were unavailable. The review findings corrected the map freshness label, the alert thumb's relationship to the saved threshold, and Hindi distance wording. Live microphone capture, Android TalkBack and mobile Lighthouse remain unmeasured.
