# National shell budget

On the frozen rolling replay, the largest first comparison uses **141,165 bytes in English** and **143,367 bytes in Hindi**. The Hindi journey has 6,633 bytes of headroom against the ADR’s 150,000-byte gate. Both languages meet the 145,000-byte Build target.

## Before and after

Both builds used the same staged replay and fresh Chromium contexts. The original build on this replay measured slightly above the figures in the task brief. The table uses the reproduced baseline for a like-for-like comparison.

| First comparison | Language | Before | After | Saved | Requests before → after |
| --- | --- | ---: | ---: | ---: | ---: |
| Ujjain soybean | English | 143,428 | 138,840 | 4,588 | 18 → 13 |
| Ujjain soybean | Hindi | 152,517 | 141,042 | 11,475 | 18 → 12 |
| Farrukhabad common paddy | English | 145,753 | 141,165 | 4,588 | 18 → 13 |
| Farrukhabad common paddy | Hindi | 154,842 | 143,367 | 11,475 | 18 → 12 |

Every journey requests six data files. The data totals 13,956 bytes for Ujjain and 16,281 bytes for Farrukhabad. The measurement scans the staged district availability and selects the largest comparison by the sum of the six compressed data files.

| Default pilot build | Before | After |
| --- | ---: | ---: |
| Raw distribution bytes | 653,959 | 650,832 |
| Encoded distribution bytes | 290,240 | 288,268 |
| Entry JS, CSS and HTML (encoded) | 112,828 | 111,301 |
| Entry JS, CSS, HTML and Hindi copy (encoded) | 120,633 | 119,153 |

Distribution sizes include all emitted files, including public assets and the service worker. Text uses gzip level 6 and binary assets use their file size. Both production builds use Terser after this change.

## Foreground chunks and assets

Browser response bodies are recompressed at gzip level 6 for text. Fonts count at their encoded WOFF2 size. A zero marks an inactive asset in that language’s journey. Bytes are identical for the two measured journeys within each language.

### After

| Foreground asset | English bytes | Hindi bytes |
| --- | --- | --- |
| assets/anek-hindi-C8MzQ77m.woff2 | 0 | 8716 |
| assets/anek-latin-DvzlsWMN.woff2 | 6328 | 0 |
| assets/anek-rupee-B68yFNaM.woff2 | 1104 | 0 |
| assets/en-comparison-C4GEsB0b.js | 2790 | 0 |
| assets/hi-comparison-DFZ80jc0.js | 0 | 3708 |
| assets/index-CKxKpcPE.js | 104583 | 104583 |
| assets/index-gtN_vzyv.css | 8050 | 8050 |
| favicon.svg | 283 | 283 |
| index.html | 1746 | 1746 |

<details>
<summary>Before</summary>

| Foreground asset | English bytes | Hindi bytes |
| --- | --- | --- |
| assets/anek-hindi-C8MzQ77m.woff2 | 0 | 8716 |
| assets/anek-latin-DvzlsWMN.woff2 | 6328 | 0 |
| assets/anek-rupee-B68yFNaM.woff2 | 1104 | 0 |
| assets/hi-Dj3UwESb.js | 0 | 7805 |
| assets/index-CRQQP5Gu.js | 98464 | 98464 |
| assets/index-DLpqRLeG.css | 7503 | 7503 |
| assets/json-response-yflRzH_f.js | 185 | 185 |
| assets/NationalFlow-CYAp48HE.js | 5946 | 5946 |
| assets/NationalFlow-LDVxeOcq.css | 951 | 951 |
| assets/search-BbLFiM8m.js | 179 | 179 |
| assets/v2-comparison-BsG4MbkY.js | 6471 | 6471 |
| assets/v2-reader-DrIM20JL.js | 311 | 311 |
| favicon.svg | 283 | 283 |
| index.html | 1747 | 1747 |

</details>

## Foreground JavaScript by module

Minified UTF-8 byte counts attribute each source-map span to its source file. The estimated per-language gzip shares allocate each emitted chunk’s measured gzip bytes in proportion to those spans. Whole chunks are the unit of compression, so their totals are exact. CSS is measured at the emitted stylesheet level.

<details>
<summary>Full module table</summary>

| Chunk | Module | Minified raw bytes | English gzip share (est.) | Hindi gzip share (est.) |
| --- | --- | --- | --- | --- |
| assets/en-comparison-C4GEsB0b.js | src/i18n/en-comparison.ts | 6929 | 2773.6 | 0.0 |
| assets/en-comparison-C4GEsB0b.js | (unmapped) | 41 | 16.4 | 0.0 |
| assets/hi-comparison-DFZ80jc0.js | src/i18n/hi-comparison.ts | 13579 | 0.0 | 3696.8 |
| assets/hi-comparison-DFZ80jc0.js | (unmapped) | 41 | 0.0 | 11.2 |
| assets/index-CKxKpcPE.js | node_modules/react-dom/cjs/react-dom-client.production.js | 203360 | 65177.3 | 65177.3 |
| assets/index-CKxKpcPE.js | src/components/Today.tsx | 22210 | 7118.3 | 7118.3 |
| assets/index-CKxKpcPE.js | src/components/NationalFlow.tsx | 10958 | 3512.1 | 3512.1 |
| assets/index-CKxKpcPE.js | src/App.tsx | 9615 | 3081.6 | 3081.6 |
| assets/index-CKxKpcPE.js | src/lib/validate-v2.ts | 8611 | 2759.8 | 2759.8 |
| assets/index-CKxKpcPE.js | src/lib/v2-comparison.ts | 7971 | 2554.7 | 2554.7 |
| assets/index-CKxKpcPE.js | node_modules/react/cjs/react.production.js | 7753 | 2484.9 | 2484.9 |
| assets/index-CKxKpcPE.js | node_modules/big.js/big.mjs | 6914 | 2216.0 | 2216.0 |
| assets/index-CKxKpcPE.js | node_modules/react-dom/cjs/react-dom.production.js | 3561 | 1141.3 | 1141.3 |
| assets/index-CKxKpcPE.js | node_modules/scheduler/cjs/scheduler.production.js | 3478 | 1114.7 | 1114.7 |
| assets/index-CKxKpcPE.js | src/components/NationalToday.tsx | 2995 | 959.9 | 959.9 |
| assets/index-CKxKpcPE.js | src/i18n/hi-welcome.ts | 2374 | 760.9 | 760.9 |
| assets/index-CKxKpcPE.js | src/components/NationalChoices.tsx | 2240 | 717.9 | 717.9 |
| assets/index-CKxKpcPE.js | src/lib/settings.ts | 1943 | 622.7 | 622.7 |
| assets/index-CKxKpcPE.js | src/lib/trip.ts | 1890 | 605.7 | 605.7 |
| assets/index-CKxKpcPE.js | (unmapped) | 1795 | 575.3 | 575.3 |
| assets/index-CKxKpcPE.js | src/lib/published-checks.ts | 1737 | 556.7 | 556.7 |
| assets/index-CKxKpcPE.js | src/lib/shell-update.ts | 1452 | 465.4 | 465.4 |
| assets/index-CKxKpcPE.js | src/components/NationalDated.tsx | 1361 | 436.2 | 436.2 |
| assets/index-CKxKpcPE.js | node_modules/react-dom/client.js | 1359 | 435.6 | 435.6 |
| assets/index-CKxKpcPE.js | src/lib/local-data.ts | 1290 | 413.4 | 413.4 |
| assets/index-CKxKpcPE.js | src/i18n/welcome.ts | 1191 | 381.7 | 381.7 |
| assets/index-CKxKpcPE.js | src/components/DetailSheet.tsx | 1187 | 380.4 | 380.4 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/shared/src/build/buildLucideIconNode.mjs | 1140 | 365.4 | 365.4 |
| assets/index-CKxKpcPE.js | src/lib/market-data.ts | 1061 | 340.1 | 340.1 |
| assets/index-CKxKpcPE.js | src/components/LazyPanel.tsx | 995 | 318.9 | 318.9 |
| assets/index-CKxKpcPE.js | src/main.tsx | 955 | 306.1 | 306.1 |
| assets/index-CKxKpcPE.js | src/lib/format.ts | 932 | 298.7 | 298.7 |
| assets/index-CKxKpcPE.js | src/components/BottomNav.tsx | 873 | 279.8 | 279.8 |
| assets/index-CKxKpcPE.js | src/components/Logo.tsx | 716 | 229.5 | 229.5 |
| assets/index-CKxKpcPE.js | src/components/CountUp.tsx | 652 | 209.0 | 209.0 |
| assets/index-CKxKpcPE.js | src/components/LanguageGrid.tsx | 632 | 202.6 | 202.6 |
| assets/index-CKxKpcPE.js | src/components/Sep.tsx | 601 | 192.6 | 192.6 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/Icon.mjs | 591 | 189.4 | 189.4 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/icons/store.mjs | 453 | 145.2 | 145.2 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/icons/sun.mjs | 427 | 136.9 | 136.9 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/icons/wifi-off.mjs | 415 | 133.0 | 133.0 |
| assets/index-CKxKpcPE.js | src/lib/display-labels.ts | 392 | 125.6 | 125.6 |
| assets/index-CKxKpcPE.js | src/i18n/ScreenCopy.tsx | 391 | 125.3 | 125.3 |
| assets/index-CKxKpcPE.js | src/components/UpdateNotice.tsx | 391 | 125.3 | 125.3 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/icons/map.mjs | 380 | 121.8 | 121.8 |
| assets/index-CKxKpcPE.js | src/i18n/languages.ts | 369 | 118.3 | 118.3 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/icons/truck.mjs | 361 | 115.7 | 115.7 |
| assets/index-CKxKpcPE.js | node_modules/react/cjs/react-jsx-runtime.production.js | 332 | 106.4 | 106.4 |
| assets/index-CKxKpcPE.js | src/lib/distance-label.ts | 306 | 98.1 | 98.1 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/icons/scale.mjs | 287 | 92.0 | 92.0 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/icons/leaf.mjs | 264 | 84.6 | 84.6 |
| assets/index-CKxKpcPE.js | node_modules/react-dom/index.js | 258 | 82.7 | 82.7 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/icons/circle-exclamation-point.mjs | 257 | 82.4 | 82.4 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/icons/house.mjs | 253 | 81.1 | 81.1 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/icons/bell.mjs | 245 | 78.5 | 78.5 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/shared/src/build/buildLucideIconForReact.mjs | 218 | 69.9 | 69.9 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/icons/map-pin.mjs | 214 | 68.6 | 68.6 |
| assets/index-CKxKpcPE.js | src/lib/motion.ts | 214 | 68.6 | 68.6 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/icons/activity.mjs | 195 | 62.5 | 62.5 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/shared/src/utils/hasA11yProp.mjs | 194 | 62.2 | 62.2 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/createLucideIcon.mjs | 194 | 62.2 | 62.2 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/icons/mic.mjs | 190 | 60.9 | 60.9 |
| assets/index-CKxKpcPE.js | src/lib/example-costs.ts | 185 | 59.3 | 59.3 |
| assets/index-CKxKpcPE.js | src/lib/json-response.ts | 184 | 59.0 | 59.0 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/shared/src/build/defaultAttributes.mjs | 180 | 57.7 | 57.7 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/icons/moon.mjs | 172 | 55.1 | 55.1 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/shared/src/utils/toLucideIconData.mjs | 165 | 52.9 | 52.9 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/icons/info.mjs | 159 | 51.0 | 51.0 |
| assets/index-CKxKpcPE.js | src/lib/national-manifest.ts | 159 | 51.0 | 51.0 |
| assets/index-CKxKpcPE.js | src/lib/calendar.ts | 151 | 48.4 | 48.4 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/shared/src/utils/toCamelCase.mjs | 146 | 46.8 | 46.8 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/shared/src/utils/mergeClasses.mjs | 132 | 42.3 | 42.3 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/icons/search.mjs | 129 | 41.3 | 41.3 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/icons/clock-3.mjs | 124 | 39.7 | 39.7 |
| assets/index-CKxKpcPE.js | node_modules/react/index.js | 118 | 37.8 | 37.8 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/icons/x.mjs | 109 | 34.9 | 34.9 |
| assets/index-CKxKpcPE.js | node_modules/react/jsx-runtime.js | 105 | 33.7 | 33.7 |
| assets/index-CKxKpcPE.js | src/lib/v2-reader.ts | 102 | 32.7 | 32.7 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/shared/src/utils/toKebabCase.mjs | 83 | 26.6 | 26.6 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/icons/check.mjs | 79 | 25.3 | 25.3 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/shared/src/utils/toPascalCase.mjs | 62 | 19.9 | 19.9 |
| assets/index-CKxKpcPE.js | src/i18n/fill.ts | 62 | 19.9 | 19.9 |
| assets/index-CKxKpcPE.js | src/lib/comparison-startup-national.ts | 41 | 13.1 | 13.1 |
| assets/index-CKxKpcPE.js | node_modules/lucide-react/dist/esm/context.mjs | 39 | 12.5 | 12.5 |
| assets/index-CKxKpcPE.js | node_modules/scheduler/index.js | 31 | 9.9 | 9.9 |

</details>

## Throttled Chromium matrix

All 16 cold cases passed at 400 kbps, 400 ms RTT and 4× CPU throttling. Bytes were identical across light and dark themes and 320 and 430 CSS px within each journey and language. Time is measured from crop selection to the first useful comparison.

| Journey | Language | Fastest | Slowest |
| --- | --- | ---: | ---: |
| Ujjain soybean | English | 870 ms | 920 ms |
| Ujjain soybean | Hindi | 882 ms | 1,550 ms |
| Farrukhabad common paddy | English | 844 ms | 868 ms |
| Farrukhabad common paddy | Hindi | 1,008 ms | 1,801 ms |

## Installed and offline

The existing service-worker installer fetched 52 assets totaling 277,936 encoded bytes plus the 5,325-byte worker script. Each installed cache contained those 52 assets and the worker’s install marker. The cache included both languages and the lazy Health, About, map, alerts, gross-price, trip editor and mandi detail chunks. The app shell uses a small bilingual welcome, then loads only the selected language’s comparison copy and defers secondary-screen copy until navigation.

| Language | Theme | Installed/offline, retry, focus, targets | Precached assets |
| --- | --- | --- | --- |
| en | light | pass | 53 |
| en | dark | pass | 53 |
| hi | light | pass | 53 |
| hi | dark | pass | 53 |

At 320 CSS px the Chromium checks covered a state-heading focus handoff, keyboard entry into the picker, a quote-shard 503 and Retry, an installed offline reload, trip-editor focus and Escape restoration, an offline language switch, and offline Health and About navigation. The checked language control, comparison chip, navigation link and mandi row met 48 × 48 CSS px. Physical handset and TalkBack checks remain pending.

## Reproduce

From the repo root with the locked web dependencies installed and Chromium available:

```sh
npm --prefix web ci
npm --prefix web exec -- playwright-core install chromium
node web/scripts/measure-national-shell.mjs --matrix --throttle --verify > national-shell.txt
```

Use `CHROME_PATH` for an existing Chromium executable. The optional `--single-process` flag supports the restricted macOS headless shell. With no data directory, the script checksum-verifies the three optional audit captures, replays the national window and stages it through the pipeline’s v2 publisher API. Missing audit inputs produce a clean skip. The first positional argument can be a separately staged site or its `data/v2` directory. `--build-dir` uses a prebuilt production shell, and `--record` supports measuring a pre-change baseline. Hidden source maps are generated in the script’s temporary build for module attribution.

The script reports the maximum observed Hindi shell plus active-font bytes for the publisher test. The recorded value was **127,086**.

```sh
V2_HINDI_COLD_SHELL_BYTES="$(awk -F= '/^V2_HINDI_COLD_SHELL_BYTES=/{print $2}' national-shell.txt)" \
  python3 -m unittest -v \
  pipeline.tests.test_v2_comparison.RealReplayTests.test_real_rolling_comparisons_fit_hindi_cold_gate
```

## Checks

| Check | Result |
| --- | --- |
| Web lint, strict TypeScript and Vitest | Passed. Vitest ran 338 tests. |
| Default and national production builds | Passed. |
| Full pipeline suite with the measured Hindi shell | 313 passed, one optional test skipped for the missing 29 November daily receipt. |
| Real rolling Hindi cold gate | Passed separately with 127,086 bytes for the shell and active font. |
| CI and operations, including CloudFormation lint | 47 passed. |
| Geography and font Python suites | 47 geography tests and one font test passed. |
| Ruby capture workflow check and both offline template renders | Passed. |
| Missing audit inputs | Clean skip before browser launch. |
