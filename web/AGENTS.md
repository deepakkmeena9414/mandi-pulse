# Web

This directory contains the BUILD track B foundation. Follow the UX, JSON and accessibility contracts in [the plan](../docs/02-plan.md) and [design system](../docs/design-system.md).

From this directory, use Node.js 20.19+ on the 20.x line or 22.12+ and run `npm ci` to install locked dependencies.

| Command | Effect |
|---|---|
| `npm run dev` | Runs Vite at `/mandi-pulse/` |
| `npm test` | Runs the offline Vitest suite |
| `npm run lint` | Checks source with ESLint |
| `npm run typecheck` | Checks strict TypeScript |
| `npm run build` | Type-checks and writes the Pages bundle to `dist/` |

The UI uses `fixtures/nov-29.ts`, a dated v1 sample with explicitly illustrative routes, costs, GPS boundaries and additional quotes. Live publisher integration, install and offline reload are later slices. Cache a complete bundle for the selected district and crop when adding the service worker. Recompute quote freshness against IST on resume. Keep GPS on-device and label every distance origin. Test degraded states with offline fixtures.

The bundled Inter and Noto Sans Devanagari WOFF2 subsets are derived from the pinned Fontsource packages. To regenerate them after a font update, run `python3 scripts/subset-fonts.py` with FontTools and Brotli in a Python environment. The original licenses ship with the build.
