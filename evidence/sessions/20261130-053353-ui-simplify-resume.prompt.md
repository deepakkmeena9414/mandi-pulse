> **Resume note:** a previous run of this exact task was interrupted after ~1 hour because the machine went to sleep (network dropped). Its partial work is already in this worktree. Start by inspecting `git status` and `git diff` (and `data/geo/cache/` if present), keep what is correct, finish everything that is missing, and verify it all. Do not repeat cached geocoding requests.

REVIEW + BUILD stage: **simplify and fix the live v6 UI**. You are on branch `feat/ui-simplify` in a git worktree. A parallel track is adding real geography in `pipeline/` and `config/`, so stay inside `web/`.

The owner and Claude walked the **live site in real Chrome at 430 px** (night theme, because the OS is in dark mode) and found it complicated and partly broken. Keep the approved v6 look (`docs/design/v6/prototype.html` and screenshots), but make it **simple, calm and obvious**, like the prototype: one answer, one calculation, one list. Fix every item:

## Broken
1. **Blank screen for 4–5 s on first load.** Put an inline splash/skeleton in `index.html` (logo plus a soft skeleton of the hero, styled with inline CSS) that paints immediately before JS loads, then hands over without a flash. Check that fonts don't block rendering (`font-display: swap`, preload only the active weight).
2. **Tapping "Yes, correct" scrolls the page to the bottom.** Keep the viewport where it is; move focus to the confirmation status inside the hero without scrolling (use `preventScroll`).
3. **Inconsistent headers.** Use one app header on every tab (logo + wordmark, A+, theme toggle, language), with the screen title below it. Map and Alerts currently have no header; Data has a different one.
4. **Chart with a single day** shows an axis of ₹1,701/₹1,699. With fewer than 2 distinct days, show a clean single-point state ("1 दिन का भाव · और दिन आने पर ग्राफ़ दिखेगा") with sensible rounded axis bounds, never ±1 rupee.
5. **Sticky Directions / Set alert buttons cover the chart** in the detail sheet. Place them at the end of the sheet content (or give the content enough bottom padding).
6. **Directions disabled** when the gate is missing: fall back to the district/market name search URL (`https://www.google.com/maps/search/?api=1&query=<market>+mandi+<district>`) so the button always works, labelled honestly.

## Too complicated (simplify)
7. **Hero:** at most one helper line. Keep: tag, mandi name, district, gain plus "इस फेरे में ज़्यादा", route strip, lot row, one source line. Move "Check new prices before deciding" into the stale tag's accessible description and the info sheet; drop the separate "Estimated gain using example costs" line (the tag already says estimate).
8. **Duplicate "Your lot" card** below the list: remove it (the lot row lives in the hero; "Change" is there).
9. **Per-row "Price and cost breakdown" accordions:** remove them from the list rows. Rows show rank coin, name, km, net ₹/q, gain ₹/trip (plus a sparkline when history exists). Tapping a row opens the detail sheet, which already has the breakdown.
10. **Footnote paragraph under the list** (capture time, nearest, example distance, assumptions, unit): replace it with one small line "सरकारी भाव · 29 नवं, रात 9:00 · ⓘ यह कैसे निकाला" that opens an **info sheet** containing all those details.
11. **Under the receipt**, remove the extra "Estimated net · Gain per quintal" lines (the receipt already shows them).
12. **Settings / Install app buttons** at the bottom of every page: move Settings into the header menu (or the language button sheet) and show Install only once as a dismissible banner when the browser supports it.
13. **Data page:** lead with a simple farmer-facing summary card ("भाव ताज़ा हैं ✓ · आख़िरी: 29 नवं, रात 9:00 · अगला: 30 नवं, सुबह 7:15 · 609 मंडियाँ"). Put the release ID, source update, rows and all technical fields inside a collapsed "तकनीकी जानकारी / Technical details" section.
14. **Alerts copy:** replace "A positive trip gain is unavailable for these quotes and costs" with a plain explanation, e.g. "अलर्ट तभी आएगा जब आप अपना माल पक्का करेंगे और फ़ायदा ₹1,000 से ज़्यादा होगा", with a button to confirm the lot.
15. **Header buttons "A+" / "A":** make their meaning obvious (A+ = text size with an accessible label and a pressed state; the language button shows "हिं" or "EN").
16. **Map without anchors:** keep the list fallback but make the notice friendly and short. When anchors exist, show the schematic map. (Real anchors arrive from the parallel track; test with fixtures.)

## Tests and checks
Update and add tests for each item (no-scroll confirm, single header on all tabs, single-day chart state, Directions fallback URL, info sheet contents, removed duplicates, Data summary plus collapsed technical section, alerts copy). Then build and **walk the production build in Chromium at 430×932 in both themes and at 320 px with A+ 130%**, saving screenshots to `web/evidence/ui-simplify/` and comparing against the prototype screenshots. All of `npm test`, `npm run lint`, `npm run typecheck` and `npm run build` must pass; report first-route sizes (≤ 150 KB gzip).

## Rules
Stay inside `web/`. No new runtime dependencies. Do not run git commands (repo metadata is read-only in this sandbox). Finish with a table: item | change | test | status.
