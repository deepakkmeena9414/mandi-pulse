FIX stage · continue on `feat/regional-depth` (your previous work is committed as b420aad). The maintainer took real Chrome screenshots at 390 px (Hindi, light and dark) and 1440 px. Desktop looks right. On phones the photo is mostly hidden:
- The greeting card covers the top third of the band.
- The credit card (place name, then "फ़ोटो: Bernard Gagnon · CC BY-SA 3.0 · आकार बदला गया", which wraps to three lines) covers the bottom third.
- Only a thin strip of Vedh Shala is visible.
- The band plus chips also push the price card down to about 790 px of an 844 px screen.

## Phone polish (below 768 px; desktop unchanged)

1. **Show the photo.**
   - The photo band is a clear, mostly unobstructed image, about 168–200 px tall, with rounded corners and the same depth layers.
   - Move the greeting and title out of the photo, onto the page directly above or below the band, with no card. Or keep them on a very light bottom gradient scrim no taller than about 40 % of the band.
   - Contrast must still meet WCAG AA in both themes.
2. **Compact credit.**
   - Put a single-line chip in a band corner: place name plus a small "i" or "©" button. Tapping it opens the full credit (author link, licence link, "resized") in a small popover or disclosure, with a 48 px target.
   - The full credit must remain reachable by keyboard and screen reader on the screen itself. About keeps the complete list.
   - Hindi must fit at 320 px without clipping.
3. **Price above the fold.**
   - At 390×844 the big in-hand price and its mandi name must be fully visible without scrolling, and the chips row stays.
   - At 320×700 the price heading must start above the fold.
   - Tighten the band height, spacing or chip row as needed.
4. **Dark theme.** Keep the photo dimmed but recognisable. No muddy grey wash.

Keep everything else from the build:
- after-paint loading and the reserved height (no layout shift);
- small and large variants;
- Save-Data/2G line-art fallback;
- reduced-motion static;
- tilt on fine pointers only.

Same hard limits:
- cold first comparison at most 145,000 B, exactly 6 data requests, at most 20 requests;
- pilot and national entry JS at most +600 B gzip over `main` 69fcfb0 in total;
- CSS at most +1,200 B.

Add or adjust tests for the compact credit (both languages, keyboard reachable) and the phone layout classes.

## Gates

- lint, typecheck, all web tests, both production builds;
- `python3 -m unittest discover -s pipeline/tests`, `-s scripts/ci`, `-s scripts/geo/tests`;
- `python3 -m unittest scripts.regions.test_regions`;
- `ruby scripts/ci/check_capture_workflow.rb`;
- `node --test docs/design/prototype-security.test.mjs`.

No network, no git, no ledger writes, no absolute paths. The maintainer reruns Chrome and screenshots.

## Evidence

This run is `gpt-6.2-sol` at `high` effort, stage `fix-regional-depth-phone`. Take the session timestamp from the logger's `.prompt.md` filename. Add one Fix row keyed `Fix · 12 Dec 2026 · regional depth phone layout` linking `evidence/sessions/<that timestamp>-fix-regional-depth-phone.md` with `see ledger`. Write no other summary file.

Finish with: the phone layout, the credit interaction, the measured price position you expect at 390×844 and 320×700, and the entry sizes.
