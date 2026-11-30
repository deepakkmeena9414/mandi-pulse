Finished all 16 v6 UI fixes in `web/`. All 130 tests passed, along with `npm run lint`, `npm run typecheck`, and `npm run build`.

Verified the local production build in Chromium at **430×932 in both themes** and **320×932 at 130% text size in both themes**. Saved 42 screenshots and compared them with the v6 prototype. The first Today route transferred **146.87 KB in English** and **149.80 KB in Hindi**, both under the 150 KB gzip budget. In the throttled cold run, the splash was visible at 1.62 s and the answer appeared at 5.42 s. [Screenshots and verification](~/Desktop/mandi-pulse-worktrees/simplify/web/evidence/ui-simplify/README.md)

| Item | Change | Test | Status |
|---|---|---|---|
| 1. Startup | Inline logo and hero skeleton, with one active font preload | Chromium painted the splash with the entry script held | Pass |
| 2. Lot confirmation | Focus moves to the status inside the hero | `scrollY` stayed at 72 px in all four browser layouts | Pass |
| 3. Headers | One shared app header across all tabs | Header count and screen titles checked on every tab | Pass |
| 4. Single-day chart | One point, a plain-language caption, and rounded bounds | ₹1,700 fixture showed ₹1,670–₹1,730 | Pass |
| 5. Detail actions | Directions and Set alert follow the breakdown | Both actions reached by scrolling the sheet in Chromium | Pass |
| 6. Directions | Missing gates use a labelled market-and-district search | Search and coordinate URLs checked | Pass |
| 7. Hero | Removed the extra estimate line and moved stale advice into the tag description and info sheet | Fresh and stale hero regressions | Pass |
| 8. Duplicate lot card | The hero is the only place to confirm or change the lot | One lot control group asserted | Pass |
| 9. Ranked rows | Compact rows open the detail sheet | Row link, removed accordion, and detail breakdown checked | Pass |
| 10. Source and assumptions | Compact source line opens the info sheet | Capture time, nearest baseline, distance origin, costs and units checked | Pass |
| 11. Receipt | Removed repeated net and gain lines below the calculation | Totals and deductions still match the fixtures | Pass |
| 12. Settings and install | Settings is in the language sheet. Install uses one dismissible banner | Supported prompt and persistent dismissal tested | Pass |
| 13. Data | Freshness, last and next update, and 609 mandis for the saved capture. Technical details start collapsed | Fresh, dated, and offline views checked | Pass |
| 14. Alerts | Plain-language eligibility and a confirm-lot action | Hindi and English copy checked, with focus on the hero confirmation control | Pass |
| 15. Header controls | A+ has an accessible name and pressed state. Language shows `हिं` or `EN` | Keyboard, touch, and axe checks | Pass |
| 16. Map | Short list fallback and schematic map when anchors are available | Saved release and synthetic anchor fixture checked | Pass |