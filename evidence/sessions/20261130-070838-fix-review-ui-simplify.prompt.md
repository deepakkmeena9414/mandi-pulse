REVIEW stage, fix pass for branch `feat/ui-simplify` (PR #7), which now also contains the reviewed real-geography pipeline work merged from `feat/real-geography`. Stay inside `web/` (read `pipeline/`, `config/`, `docs/02-plan.md` for the published contract, but do not edit them). Full review: `evidence/sessions/20261130-063623-review-ui-simplify.md` and `evidence/sessions/20261130-063623-review-real-geography.md`.

## Web review findings
1. **[P1] Label illustrative costs on the gain itself.** Whenever the hero gain (and row gains) use example freight or fees, label the gain as an example right beside it (short, e.g. "उदाहरण खर्च से" / "with example costs"), keeping the simplified layout. It disappears only when the farmer has confirmed their own costs.
2. **[P2] Lazy chunk failure must not blank the app.** Add an error boundary around the lazily loaded picker, voice overlay and other lazy sheets with a friendly retry and a way back to the saved comparison. Test with a rejected import.
3. **[P2] Detail sheet shows per-quintal gain and freight** for the selected mandi (signed gain ₹/q and freight ₹/q) in its breakdown. Test with the radish fixture (₹420/q gain, ₹120/q freight for the farther mandi).
4. **[P2] Manual install instructions in Settings** (iOS Safari: Share → Add to Home Screen; others), while keeping the one-time banner.
5. **[P2] Data summary count:** label 609 as the nationwide source count, or show the deduplicated published mandi count for the pilot states, clearly labelled.
6. **[P3] Alerts:** distinguish "no other mandi pays more right now" (computed ₹0 extra) from "inputs missing".

## Integration with the real geography (from the geography review)
7. **First open uses `catalogue.defaults`** (Ujjain · soybean) when nothing is saved; keep saved selections and fall back gracefully for older catalogues without `defaults`. Update onboarding defaults accordingly. Test it.
8. **Show destination precision:** use the published `destinationMethod` per route: an estimate to a mapped market site reads "अनुमानित दूरी"; town-centre or district-centre fallbacks read "अनुमानित · ज़िला केंद्र तक / estimated to district centre" in the comparison, detail and trip editor. **Unknown distances (null)** must never count as 0: show "दूरी डालें / Enter distance" and exclude them from the baseline and freight until entered.
9. **Visible OpenStreetMap attribution** on the map using `catalogue.geographyAttribution` (text and licence link), small and unobtrusive.
10. **Map with real anchors:** with the real bundle, the schematic map should render the farmer's district and the ranked mandis. Check it looks clean with 6–12 mandis.

## Checks
Generate the real bundle locally from the committed snapshot (see `pipeline/README.md`; offline, no network) and serve it to the built app, so screenshots show **real Ujjain soybean data**. Walk the production build in Chromium at 430×932 in both themes and at 320 px with A+ 130%: first open, Today, Today scrolled, detail, map, alerts, data, info sheet. Save to `web/evidence/ui-real-data/`. `npm test`, `npm run lint`, `npm run typecheck`, `npm run build` must pass; first route ≤150 KB gzip. Do not run git commands. Finish with a table: finding | fix | test | status.
