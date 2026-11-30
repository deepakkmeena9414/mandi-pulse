The production build now opens Ujjain · Soybean with **Gautampura at ₹7,449/q** and an animated **+₹29,960 per trip** estimate versus Ujjain, labelled “with example costs.” I verified the fix locally against the deployed 29 November release.

| Item | Fix | Test | Status |
|---|---|---|---|
| Example costs | All districts use labelled fallback freight of ₹20/₹28/₹45 per vehicle-km for tractor-trolley, pickup and truck, plus a shared 0% example fee. Farmer entries take precedence over published costs and examples. | Verified cost precedence, all three vehicle rates, and the English and Hindi labels. | Pass |
| First-open comparison | Restored the vivid hero, count-up gain, route strip, lot row, and ranked net prices. Removed the duplicate date pill and the blank space caused by delayed animations. | Replayed the published Ujjain soybean release with empty localStorage in fresh Chromium profiles. | Pass |
| Unknown distance | Dhar’s Kukshi still requires manual distance before the app can show a gain. | Regression test verifies the blank input and the gain after entering a distance. | Pass |
| Screenshots | Captured first open, Today scrolled, and detail at 430 px light and dark and 320 px light. | Nine captures with empty localStorage and system theme. [Screenshot index](~/Desktop/mandi-pulse/web/evidence/first-open/README.md) | Pass |
| Build and size | First route measured **149,761 bytes** against the 150,000-byte budget. | `npm test` passed 152 tests. Lint, typecheck, build, and offline reopen also passed. | Pass |