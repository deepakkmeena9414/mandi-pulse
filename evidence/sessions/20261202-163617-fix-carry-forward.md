**Ujjain soybean went from 0 to 14 rankable mandis** in the rebuilt 2 Dec release. Twelve quotes are dated 30 Nov and two are dated 29 Nov. The fix is verified locally on `fix/carry-forward-quotes` and awaits production deployment. [Public release pointer](https://deepakkmeena9414.github.io/mandi-pulse/data/v1/latest.json) · [Verification and screenshots](~/Desktop/mandi-pulse/web/evidence/carry-forward/README.md)

| Item | Fix | Test | Status |
|---|---|---|---|
| Carry-forward | Uses the newest screened quote within seven days for each exact market and lot. Fresh quotes win, and restored bundles retain quote history. | Expiry, fresh precedence, exact-lot isolation, and bundle restoration | Passed |
| Quote freshness | Dates carried prices in the hero, rows, and detail. Today’s wording requires a current quote for the selected lot. | English and Hindi rendering, mixed-date ranking, and alert eligibility | Passed |
| First open | Publishes a default with rankable quotes when available. Empty selections show the last known quote date and one-tap nearby crops. | Default selection and crop switching | Passed |
| Morning captures | Retains the fuller same-day capture when a later attempt has fewer raw rows and fewer screened pilot quotes. Data health records the attempt separately. | Thin capture, recovery, and health wording | Passed |
| Mobile evidence | Captured Today, Today scrolled, and detail at 430 px light and dark and 320 px light. | Nine fresh-profile screenshots and an offline Hindi reopen | Passed |
| First-route size | **134,854 bytes English**, **143,960 bytes Hindi**. | Both under 150 KB. Cold slow-3G navigation reached the hero in 5.34 s and 5.91 s, respectively. | Size passed |
| Build checks | Verified the pipeline, release tooling, and production app. | 67 pipeline, 26 release and operations, and 184 web tests. Lint, typecheck, and build passed. | Passed |