BUILD stage · branch `feat/regional-depth` (cut from `main` at 69fcfb0, which holds the v10 UI and regional imagery from PR #48). Read root `AGENTS.md`, `web/AGENTS.md`, `docs/design-system.md`, `docs/regional-imagery.md`, then `web/src/components/RegionArt.tsx`, `AfterPaint.tsx`, `Today.tsx`, `Welcome.tsx`, `lib/region-manifest.ts`, `lib/after-paint.ts`, `web/public/regions/manifest.json`, `scripts/regions/`, `scripts/ci/releases.py` and `web/scripts/measure-national-shell.mjs`.

## What the owner asked for

"Updated UI with a 3D-type background, and local images of each region: Ujjain photos for Ujjain, and the same everywhere." Today the 36 regional photos (for example `mp` = Vedh Shala, Ujjain) appear only on the desktop Welcome at 1024 px or wider. A farmer on a phone never sees them. Make the farmer's own place visible on the main screens, with a calm sense of depth that feels premium.

## Design: "place backdrop with depth"

1. **Where it appears.**
   - **Today** (comparison screen, every width): a backdrop band behind the greeting and title, above the price card.
   - **Welcome** (every width).
   - **Onboarding** (state selection): only if it is cheap.
   - Use the selected district's state asset. Before a selection exists, use the saved or default state.
2. **Layers (back to front).**
   - The regional photo, slightly scaled, with a soft gradient into the page background: cream in light theme, dimmed and desaturated in dark theme.
   - The state's line art as a mid layer.
   - The existing content in front. The price card keeps its elevation and appears to float over the band.
   - Text must never sit on the raw photo. Keep greeting and title on a scrim or below the fade so contrast meets WCAG AA in both themes.
3. **Depth and motion.**
   - Use CSS `perspective` / `translateZ` layers.
   - **Scroll:** gentle parallax. Prefer CSS scroll-driven animations where supported; otherwise use one passive, rAF-throttled listener.
   - **Pointer:** a tilt on fine pointers only, at most about 3°, that eases back.
   - **No device-orientation APIs**, so there is never a permission prompt.
   - `prefers-reduced-motion`: completely static.
   - No animation loop when idle.
4. **Phones and data cost.**
   - Generate a 640 px wide variant of every photo, about 40 KB or less, with the same content-hashed naming scheme and recorded in the manifest (for example `photoSmall` with its width and height). Serve via `srcset`/`sizes` so phones fetch only the small one.
   - Skip the photo and keep only the line art when `navigator.connection.saveData` is true or `effectiveType` is `slow-2g`/`2g`.
   - Photos stay optional assets: shipped and inventoried, never precached.
   - Update `scripts/regions` (generation, withdrawals by hash, tests) and `releases.py` inventory checks so the new variants are covered.
5. **Credit.**
   - Show a small, legible credit on the band, linking to source and licence: place name, "Photo: <credit> · <licence> · resized". Hindi when the language is Hindi.
   - Keep `ImageCredits` on About complete for both sizes.
6. **Loading.**
   - Everything in the backdrop mounts through `AfterPaint` after the comparison has painted, in its own lazy chunk.
   - Reserve the band's height up front so nothing shifts (CLS stays at 0 for this change).
   - The band shows a calm gradient placeholder until the image decodes, then fades in, unless reduced motion is set.

## Hard limits (unchanged gates)

- **Cold first comparison:** at most 145,000 B, exactly 6 foreground data requests, at most 20 requests. Optional regional requests must start only after the comparison paints, as the existing measurement script enforces.
- **Pilot and national entry JS:** at most +600 B gzip each over `main`. CSS: at most +1,200 B gzip. Put the effect in a lazy chunk. Report all four numbers.
- 48 px targets.
- Both languages and both themes, at 320 px, 430 px and 1440 px, with no clipping or overflow.
- No new runtime dependency, no WebGL, no external requests, no fonts.

## Tests and gates

- Unit tests for:
  - asset selection (small vs large, save-data, missing photo falls back to line art, failed load);
  - the reduced-motion static path;
  - credit text in both languages;
  - manifest validation of the new fields.
- Python tests for the variant generation and withdrawal handling.
- Gates:
  - lint, typecheck, all web tests, both production builds;
  - `python3 -m unittest discover -s pipeline/tests`, `-s scripts/ci`, `-s scripts/geo/tests`;
  - `python3 -m unittest scripts.regions.test_regions`;
  - `ruby scripts/ci/check_capture_workflow.rb`;
  - `node --test docs/design/prototype-security.test.mjs`.
- No network (the photos are already in the repository; derive the small variants from them locally with `sips` or Python, recording the tool), no git, no ledger writes, no absolute paths.
- Chrome cannot start in your sandbox. The maintainer will run the real Chrome budget gate and take screenshots.

## Evidence

This run is `gpt-6.2-sol` at `high` effort, stage `build-regional-depth`. Take the session timestamp from the logger's `.prompt.md` filename, not the clock. Add one `EVIDENCE.md` Build row keyed `Build · 8 Dec 2026 · regional depth backdrop` linking `evidence/sessions/<that timestamp>-build-regional-depth.md` with `see ledger`. Update `docs/regional-imagery.md` for the variants and where photos appear. Write no other summary file.

Finish with:
- the layer structure;
- where the backdrop appears;
- the bytes per photo variant (min, median, max);
- the entry sizes;
- the motion and reduced-motion behaviour;
- anything the maintainer should look at in screenshots.
