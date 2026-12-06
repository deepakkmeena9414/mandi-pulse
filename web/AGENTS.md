# Web

This directory contains the BUILD track B foundation and track D data, history and offline app. Follow the UX, JSON and accessibility contracts in [the plan](../docs/02-plan.md) and [design system](../docs/design-system.md).

Follow the [browser floor](README.md) when editing frontend code. Keep Vite's explicit build target aligned with it. Vite ships `src/service-worker.js` without transpiling it, so write its syntax and API calls for the floor directly.

From this directory, use Node.js 20.19+ on the 20.x line or 22.12+ and run `npm ci` to install locked dependencies.

| Command | Effect |
|---|---|
| `npm run dev` | Runs Vite at `/mandi-pulse/` |
| `npm test` | Runs the offline Vitest suite |
| `npm run lint` | Checks source with ESLint |
| `npm run typecheck` | Checks strict TypeScript |
| `npm run build` | Type-checks and writes the Pages bundle to `dist/` |
| `npm exec vite preview` | Previews the built PWA locally at `/mandi-pulse/` |

Generate the local v1 bundle from the repo root. This uses the recorded snapshot clock and requires no API key.

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m pipeline run --date 2026-11-29 \
  --offline data/snapshots/2026-11-29.json \
  --archive-dir /tmp/mandi-pulse-track-d-archive --output-dir web/public
```

The publisher writes `web/public/data/v1/`. Keep the archive outside the public tree. The dev copy is ignored and the typed fixture is used only in tests. Serve the production publisher output at `data/v1/` under the app base. If regenerating the local example after a newer local capture, use a fresh archive and clear the generated public copy to avoid retaining the newer pointer.

The first visit uses the catalogue’s enabled default district and crop. The 29 November geography bundle opens Ujjain soybean. All districts use visibly labelled example trip costs when published or farmer-entered costs are missing. Older catalogues can still open the Hoshiarpur radish comparison. A dated comparison can be reopened offline with editable costs after the production shell and selected release finish downloading. Warm a mandi history page online before reopening that history offline. The service worker is registered only in production builds. Public health is available at `#/health` before onboarding. Keep GPS on-device, label each distance origin and recompute freshness against IST on resume.

Anek Devanagari and the Noto Sans Devanagari fallback are self-hosted from pinned Fontsource packages. Hindi uses compact Anek headings and tabular numerals with native Devanagari for body copy. Regenerate the subsets after updating a Hindi heading with `python3 scripts/subset-fonts.py` in an environment with FontTools, Brotli and HarfBuzz's `hb-shape`. The original licences ship with the build. Run `python3 scripts/test_subset_fonts.py` with the same tools to check the shipped Latin middle dot’s shaped advance.

The pilot still uses the v1 reader. MP-46 can opt into the lazy v2 reader with `await publishedReader('v2')` from `src/lib/published.ts`. Start manual selection with `openPicker()`, or reopen explicit state, district and crop IDs with `loadSelection()`. The shared JSON fixtures, sizes and field definitions live in [the wire contract](../data/fixtures/v2/README.md). A saved v2 comparison opens from an atomically replaced snapshot in its own validated cache. History, gross prices, geography and detailed health have separate on-demand methods. Use `loadSavedGross()` to reopen a validated gross-only crop offline with its original release and dates.

The first installed worker takes control of the open app so lazy screens work offline without a reload. Install revalidates every shell response and checks its SHA-256 against the build, including the final CSP-protected HTML. A failed check discards the candidate cache.

The update banner uses the current app controls and locale. A waiting worker asks open app tabs whether their trip editors are closed before applying an accepted update. The accepting tab reloads once after control changes. Activation keeps the current shell cache and its immediately preceding active generation. Missing older chunks fall through to the network and can open the lazy screen’s reload action.
