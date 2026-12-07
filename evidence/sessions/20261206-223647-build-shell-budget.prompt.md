BUILD stage · **National shell budget** (branch `perf/national-shell-budget`, cut from `main`, which now holds MP-42's v2 publisher and MP-46's national picker).

Read first: root `AGENTS.md`, `web/AGENTS.md`, `docs/adr/0011-nationwide-registry-and-bundle.md` ("Size gates before publishing"), `docs/design-system.md`, `web/evidence/national-picker/README.md` (how MP-46 measured), `pipeline/tests/test_v2_comparison.py::test_real_rolling_comparisons_fit_hindi_cold_gate` (skips unless `V2_HINDI_COLD_SHELL_BYTES` is set), then `web/vite.config.ts`, `web/src/App.tsx`, `web/src/components/` and `web/scripts/`.

## Problem

On real data (MP-42's rolling replay of the local audit days) the cold first comparison, measured as MP-46 does (gzip level 6 for text, encoded size for fonts, 18 foreground requests), is:

| | English | Hindi |
|---|---:|---:|
| Ujjain soybean | 143,245 | 152,319 |
| Farrukhabad common paddy (largest) | 145,607 | **154,681** |

The budget is 150,000 bytes. Shell and other assets are 121,992 bytes (English) and 129,782 (Hindi), fonts 7,432 and 8,716, and the six data files about 16 KB. The shell is the cost.

## Deliver

1. Measure the national build's foreground bytes per chunk and per module (both languages) and write the table into your report.
2. Bring the largest first comparison in both languages to **at most 145,000 bytes** on the real-data replay (5 KB headroom), without removing any content, behaviour or language from the app: for example load the language that is not in use only when the farmer switches, split code that the first comparison does not render (Data Health, About, map, voice, alerts, gross prices, trip editor, mandi detail) into on-demand chunks with prefetch after first paint, and drop unused code or CSS. The pilot (default) build must not get larger.
3. Make the measurement repeatable: a script under `web/scripts/` that builds the national mode, sums the cold first-comparison foreground bytes for a given data directory, and prints the table; run it against the staged output of `python3 -m pipeline` v2 replay from the local audit files (skip cleanly when they are absent). Use it to set `V2_HINDI_COLD_SHELL_BYTES` and show `test_real_rolling_comparisons_fit_hindi_cold_gate` passing.
4. Keep offline use working: everything the installed app needs offline is still precached after first load. Cover both themes, Hindi and English, offline and error states, focus order and 48 px targets.

## Constraints

Change only `web/` (and the one test's documentation line if needed). Do not change the service worker's update and recovery rules, `published.ts` release recovery, the pipeline or workflows. No secret or absolute local path. No git. `npm run lint`, `npm run typecheck`, `npm test`, `npm run build` and `npm run build -- --mode national` must pass, as must the Python suites. **Do not stop before every item is built and every check has run.**

## Evidence row

This run is `gpt-6.2-sol` at `medium` effort, recorded by the session logger as stage `build-shell-budget`. Add one `EVIDENCE.md` Build row with exactly that model and effort, link this session's summary (`evidence/sessions/<timestamp>-build-shell-budget.md`), write `see ledger` in the token column. Do not write a separate summary file.

Finish with: the before and after byte table for both journeys in both languages, the chunk table, the pilot build's size before and after, and the check results.
