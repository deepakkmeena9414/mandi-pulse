Fixed all ten web findings for PR #7. The production build uses the offline 29 November release and opens to Ujjain soybean when there’s no saved selection. Changes are confined to `web/`.

All 144 tests, lint, typecheck and build passed. Cold first-route transfer was **149.0 KB in English** and **146.8 KB in Hindi**, including published data and excluding background service-worker precaching. Hindi uses compact Anek headings and native Devanagari body text to stay within budget.

Saved 43 Chromium screenshots covering both themes at 430×932 and at 320×932 with A+ at 130%. Native iOS Safari and TalkBack remain unverified. [Screenshots and verification notes](~/Desktop/mandi-pulse-worktrees/simplify/web/evidence/ui-real-data/README.md)

| Finding | Fix | Test | Status |
|---|---|---|---|
| 1. Illustrative costs | Added a label beside hero and row gains that use preset costs. | Confirming the rate and both contributing fees clears the label. | Pass |
| 2. Lazy chunk failure | Added recovery panels with retry and a return to the comparison. | Rejected picker, voice and detail imports in Chromium. | Pass |
| 3. Per-quintal breakdown | Added signed gain and freight per quintal to mandi detail. | Kalanaur radish fixture shows **+₹420/q** gain and **₹120/q** freight. | Pass |
| 4. Manual install | Added Safari and other-browser instructions to Settings and kept the one-time banner. | Bilingual Settings and banner-dismissal tests. | Pass |
| 5. Data summary | Labelled 609 as the nationwide source count. | Unit test and production Data screen. | Pass |
| 6. Alerts | Gave a computed ₹0 gain its own message. | Fresh radish fixture distinguishes ₹0 extra from missing costs. | Pass |
| 7. First-open selection | Applied validated catalogue defaults to first open and onboarding, with saved selections and legacy fallback preserved. | Default, saved, legacy and offline tests. | Pass |
| 8. Distance precision | Labelled mapped sites, town centres and district centres by their actual endpoint. Null distances stay out of freight and withhold the baseline. | Real Kukshi route required a manual distance before calculating freight and gains. | Pass |
| 9. Map attribution | Displayed the published OpenStreetMap credit and licence link. | Checked the visible credit and link in Chromium. | Pass |
| 10. Real map anchors | Plotted the origin and used numbered markers for dense maps. | Six Ujjain and twelve Gonda markers had no overlapping touch targets. | Pass |