REVIEW stage, small fix · **MP-46 separator glyph** (branch `feat/mp46-national-picker`). The previous run `fix-separator-mp46` changed the CSS, but the screenshots still show "·6 Dec".

Maintainer measurement (Chromium, 32 px, `web/src/fonts/anek-latin.woff2` loaded alone): in "far · 6 Dec" the space is 6.8 px wide, **the U+00B7 middle dot has a 0 px advance**, and the following space starts at the same x as the dot. So the dot draws on top of the next space whatever the CSS does. The Hindi font is not affected.

Fix the cause: make `anek-latin.woff2` carry U+00B7 with its real advance width from the source font (check how `web/scripts/subset-fonts.py` subsets it: a feature, a mark class or an option may be zeroing it), regenerate it, and verify with a measurement. If the source font itself has a zero-width U+00B7, render the separator from a glyph with a real advance instead and say which. Add a test that fails while the subset's U+00B7 advance is 0 (for example by reading the advance width from the woff2's `hmtx` through FontTools in the subset script's test, or by an equivalent check), then passes. Install FontTools into a temporary directory outside the repository if needed (never commit it).

Then regenerate only the English screenshots that show separators, and look at them yourself to confirm the gap after the dot equals the gap before it.

Constraints: change only `web/`. No secret or absolute local path. Do not run git. Do not write a separate summary file in `evidence/sessions/`: the logger writes it. `npm run lint`, `npm run typecheck`, `npm test`, `npm run build` and `npm run build -- --mode national` must pass, and the largest first comparison must stay at or under 145,000 bytes (report it and the font sizes).

Evidence: this run is `gpt-6.2-sol` at `low` effort, stage `fix-separator-glyph-mp46`. Add one sentence with a link to `evidence/sessions/<timestamp>-fix-separator-glyph-mp46.md` (the logger has already written `<timestamp>-fix-separator-glyph-mp46.prompt.md`) to the existing MP-46 Review row in `EVIDENCE.md`; no new row.

Finish with the cause you found, the measured advance before and after, the test name, and the check results.
