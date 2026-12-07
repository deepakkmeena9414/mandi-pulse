# National shell budget

On the frozen rolling replay, the largest first comparison uses **141,467 bytes in English** and **143,670 bytes in Hindi**. The Hindi journey has 6,330 bytes of headroom against the ADR’s 150,000-byte gate. Both languages meet the 145,000-byte Build target.

## Before and after

Both builds used the same staged replay and fresh Chromium contexts. The original build on this replay measured slightly above the figures in the task brief. The table uses the reproduced baseline for a like-for-like comparison.

| First comparison | Language | Before | After | Saved | Requests before → after |
| --- | --- | ---: | ---: | ---: | ---: |
| Ujjain soybean | English | 143,428 | 139,142 | 4,286 | 18 → 13 |
| Ujjain soybean | Hindi | 152,517 | 141,345 | 11,172 | 18 → 12 |
| Farrukhabad common paddy | English | 145,753 | 141,467 | 4,286 | 18 → 13 |
| Farrukhabad common paddy | Hindi | 154,842 | 143,670 | 11,172 | 18 → 12 |

Every journey requests six data files. The data totals 13,956 bytes for Ujjain and 16,281 bytes for Farrukhabad. The measurement scans the staged district availability and selects the largest comparison by the sum of the six compressed data files.

| Default pilot build | Before | After |
| --- | ---: | ---: |
| Raw distribution bytes | 653,959 | 651,347 |
| Encoded distribution bytes | 290,240 | 288,446 |
| Entry JS, CSS and HTML (encoded) | 112,828 | 111,335 |
| Entry JS, CSS, HTML and Hindi copy (encoded) | 120,633 | 119,187 |

Distribution sizes include all emitted files, including public assets and the service worker. Text uses gzip level 6 and binary assets use their file size. Both production builds use Terser after this change.

## Foreground chunks and assets

Browser response bodies are recompressed at gzip level 6 for text. Fonts count at their encoded WOFF2 size. A zero marks an inactive asset in that language’s journey. Bytes are identical for the two measured journeys within each language.

### After

| Foreground asset | English bytes | Hindi bytes |
| --- | --- | --- |
| assets/anek-hindi-C8MzQ77m.woff2 | 0 | 8716 |
| assets/anek-latin-DvzlsWMN.woff2 | 6328 | 0 |
| assets/anek-rupee-B68yFNaM.woff2 | 1104 | 0 |
| assets/en-comparison-CFzrm3LO.js | 2788 | 0 |
| assets/hi-comparison-DCW38p3R.js | 0 | 3707 |
| assets/index-Ca0BsqEC.js | 104887 | 104887 |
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
| assets/en-comparison-CFzrm3LO.js | src/i18n/en-comparison.ts | 6929 | 2771.6 | 0.0 |
| assets/en-comparison-CFzrm3LO.js | (unmapped) | 41 | 16.4 | 0.0 |
| assets/hi-comparison-DCW38p3R.js | src/i18n/hi-comparison.ts | 13579 | 0.0 | 3695.8 |
| assets/hi-comparison-DCW38p3R.js | (unmapped) | 41 | 0.0 | 11.2 |
| assets/index-Ca0BsqEC.js | node_modules/react-dom/cjs/react-dom-client.production.js | 203360 | 65161.9 | 65161.9 |
| assets/index-Ca0BsqEC.js | src/components/Today.tsx | 22210 | 7116.7 | 7116.7 |
| assets/index-Ca0BsqEC.js | src/components/NationalFlow.tsx | 10958 | 3511.2 | 3511.2 |
| assets/index-Ca0BsqEC.js | src/App.tsx | 9717 | 3113.6 | 3113.6 |
| assets/index-Ca0BsqEC.js | src/lib/validate-v2.ts | 8611 | 2759.2 | 2759.2 |
| assets/index-Ca0BsqEC.js | src/lib/v2-comparison.ts | 7971 | 2554.1 | 2554.1 |
| assets/index-Ca0BsqEC.js | node_modules/react/cjs/react.production.js | 7753 | 2484.3 | 2484.3 |
| assets/index-Ca0BsqEC.js | node_modules/big.js/big.mjs | 6914 | 2215.4 | 2215.4 |
| assets/index-Ca0BsqEC.js | node_modules/react-dom/cjs/react-dom.production.js | 3561 | 1141.0 | 1141.0 |
| assets/index-Ca0BsqEC.js | node_modules/scheduler/cjs/scheduler.production.js | 3478 | 1114.4 | 1114.4 |
| assets/index-Ca0BsqEC.js | src/components/NationalToday.tsx | 3416 | 1094.6 | 1094.6 |
| assets/index-Ca0BsqEC.js | src/i18n/hi-welcome.ts | 2374 | 760.7 | 760.7 |
| assets/index-Ca0BsqEC.js | src/components/NationalChoices.tsx | 2240 | 717.8 | 717.8 |
| assets/index-Ca0BsqEC.js | src/lib/settings.ts | 1943 | 622.6 | 622.6 |
| assets/index-Ca0BsqEC.js | src/lib/trip.ts | 1890 | 605.6 | 605.6 |
| assets/index-Ca0BsqEC.js | (unmapped) | 1795 | 575.2 | 575.2 |
| assets/index-Ca0BsqEC.js | src/lib/published-checks.ts | 1737 | 556.6 | 556.6 |
| assets/index-Ca0BsqEC.js | src/main.tsx | 1458 | 467.2 | 467.2 |
| assets/index-Ca0BsqEC.js | src/lib/shell-update.ts | 1452 | 465.3 | 465.3 |
| assets/index-Ca0BsqEC.js | src/components/NationalDated.tsx | 1361 | 436.1 | 436.1 |
| assets/index-Ca0BsqEC.js | node_modules/react-dom/client.js | 1359 | 435.5 | 435.5 |
| assets/index-Ca0BsqEC.js | src/lib/local-data.ts | 1290 | 413.3 | 413.3 |
| assets/index-Ca0BsqEC.js | src/i18n/welcome.ts | 1191 | 381.6 | 381.6 |
| assets/index-Ca0BsqEC.js | src/components/DetailSheet.tsx | 1187 | 380.3 | 380.3 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/shared/src/build/buildLucideIconNode.mjs | 1140 | 365.3 | 365.3 |
| assets/index-Ca0BsqEC.js | src/lib/market-data.ts | 1061 | 340.0 | 340.0 |
| assets/index-Ca0BsqEC.js | src/components/LazyPanel.tsx | 995 | 318.8 | 318.8 |
| assets/index-Ca0BsqEC.js | src/lib/format.ts | 932 | 298.6 | 298.6 |
| assets/index-Ca0BsqEC.js | src/components/BottomNav.tsx | 873 | 279.7 | 279.7 |
| assets/index-Ca0BsqEC.js | src/components/Logo.tsx | 716 | 229.4 | 229.4 |
| assets/index-Ca0BsqEC.js | src/components/CountUp.tsx | 652 | 208.9 | 208.9 |
| assets/index-Ca0BsqEC.js | src/components/LanguageGrid.tsx | 632 | 202.5 | 202.5 |
| assets/index-Ca0BsqEC.js | src/components/Sep.tsx | 601 | 192.6 | 192.6 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/Icon.mjs | 591 | 189.4 | 189.4 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/icons/store.mjs | 453 | 145.2 | 145.2 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/icons/sun.mjs | 427 | 136.8 | 136.8 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/icons/wifi-off.mjs | 415 | 133.0 | 133.0 |
| assets/index-Ca0BsqEC.js | src/lib/display-labels.ts | 392 | 125.6 | 125.6 |
| assets/index-Ca0BsqEC.js | src/i18n/ScreenCopy.tsx | 391 | 125.3 | 125.3 |
| assets/index-Ca0BsqEC.js | src/components/UpdateNotice.tsx | 391 | 125.3 | 125.3 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/icons/map.mjs | 380 | 121.8 | 121.8 |
| assets/index-Ca0BsqEC.js | src/i18n/languages.ts | 369 | 118.2 | 118.2 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/icons/truck.mjs | 361 | 115.7 | 115.7 |
| assets/index-Ca0BsqEC.js | node_modules/react/cjs/react-jsx-runtime.production.js | 332 | 106.4 | 106.4 |
| assets/index-Ca0BsqEC.js | src/lib/distance-label.ts | 306 | 98.1 | 98.1 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/icons/scale.mjs | 287 | 92.0 | 92.0 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/icons/leaf.mjs | 264 | 84.6 | 84.6 |
| assets/index-Ca0BsqEC.js | node_modules/react-dom/index.js | 258 | 82.7 | 82.7 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/icons/circle-exclamation-point.mjs | 257 | 82.3 | 82.3 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/icons/house.mjs | 253 | 81.1 | 81.1 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/icons/bell.mjs | 245 | 78.5 | 78.5 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/shared/src/build/buildLucideIconForReact.mjs | 218 | 69.9 | 69.9 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/icons/map-pin.mjs | 214 | 68.6 | 68.6 |
| assets/index-Ca0BsqEC.js | src/lib/motion.ts | 214 | 68.6 | 68.6 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/icons/activity.mjs | 195 | 62.5 | 62.5 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/shared/src/utils/hasA11yProp.mjs | 194 | 62.2 | 62.2 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/createLucideIcon.mjs | 194 | 62.2 | 62.2 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/icons/mic.mjs | 190 | 60.9 | 60.9 |
| assets/index-Ca0BsqEC.js | src/lib/example-costs.ts | 185 | 59.3 | 59.3 |
| assets/index-Ca0BsqEC.js | src/lib/json-response.ts | 184 | 59.0 | 59.0 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/shared/src/build/defaultAttributes.mjs | 180 | 57.7 | 57.7 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/icons/moon.mjs | 172 | 55.1 | 55.1 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/shared/src/utils/toLucideIconData.mjs | 165 | 52.9 | 52.9 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/icons/info.mjs | 159 | 50.9 | 50.9 |
| assets/index-Ca0BsqEC.js | src/lib/national-manifest.ts | 159 | 50.9 | 50.9 |
| assets/index-Ca0BsqEC.js | src/lib/calendar.ts | 151 | 48.4 | 48.4 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/shared/src/utils/toCamelCase.mjs | 146 | 46.8 | 46.8 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/shared/src/utils/mergeClasses.mjs | 132 | 42.3 | 42.3 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/icons/search.mjs | 129 | 41.3 | 41.3 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/icons/clock-3.mjs | 124 | 39.7 | 39.7 |
| assets/index-Ca0BsqEC.js | node_modules/react/index.js | 118 | 37.8 | 37.8 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/icons/x.mjs | 109 | 34.9 | 34.9 |
| assets/index-Ca0BsqEC.js | node_modules/react/jsx-runtime.js | 105 | 33.6 | 33.6 |
| assets/index-Ca0BsqEC.js | src/lib/v2-reader.ts | 102 | 32.7 | 32.7 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/shared/src/utils/toKebabCase.mjs | 83 | 26.6 | 26.6 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/icons/check.mjs | 79 | 25.3 | 25.3 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/shared/src/utils/toPascalCase.mjs | 62 | 19.9 | 19.9 |
| assets/index-Ca0BsqEC.js | src/i18n/fill.ts | 62 | 19.9 | 19.9 |
| assets/index-Ca0BsqEC.js | src/lib/comparison-startup-national.ts | 41 | 13.1 | 13.1 |
| assets/index-Ca0BsqEC.js | node_modules/lucide-react/dist/esm/context.mjs | 39 | 12.5 | 12.5 |
| assets/index-Ca0BsqEC.js | node_modules/scheduler/index.js | 31 | 9.9 | 9.9 |

</details>

## Throttled Chromium matrix

All 48 cold cases passed at 400 kbps, 400 ms RTT and 4× CPU throttling in Chrome for Testing 159.0.8154.6. Each case used a fresh context. Byte and request counts were identical across both worker modes, both themes and both viewport widths for each journey, entry and language.

Manual timing starts at the crop click and ends after the browser has had a frame to paint the visible comparison. Each range covers light and dark themes at 320 and 430 CSS px.

| Manual selection | Language | Worker off | Worker on |
| --- | --- | ---: | ---: |
| Ujjain soybean | English | 512–687 ms | 505–533 ms |
| Ujjain soybean | Hindi | 731–782 ms | 744–811 ms |
| Farrukhabad common paddy | English | 579–613 ms | 592–619 ms |
| Farrukhabad common paddy | Hindi | 840–934 ms | 857–952 ms |

The restored Ujjain soybean cases seeded the app’s saved language, completed welcome flag and state, district and crop IDs into local storage before loading the shell. Each started with an empty release cache. The clock starts at navigation. The loading message now uses the startup language, so the English restore avoids downloading the Hindi font.

| Saved selection | Foreground bytes | Requests | Worker off | Worker on |
| --- | ---: | ---: | ---: | ---: |
| English | 139,142 | 13 | 6,281–6,285 ms | 6,276–6,318 ms |
| Hindi | 141,345 | 12 | 6,647–6,714 ms | 6,628–6,697 ms |

Cold national registration starts when the first comparison has painted and its fonts have settled, or at the first idle callback scheduled 12 seconds after page load, whichever happens first. The idle callback has a one-second timeout. Browsers without the idle API register when the 12-second timer fires. In all 24 worker-enabled cases, the local server received the worker script after the comparison paint marker (3.3–465.2 ms later). The script must arrive before any install fetch can begin. The audit then waited for the worker to take control and verified every precache response separately from the foreground totals.

## Installed and offline

The service-worker installer fetched 52 assets. Under the ADR’s byte accounting, the assets total 278,244 bytes and the worker script adds 5,342 bytes. Each installed cache contained those 52 assets and the worker’s install marker. The cache included both languages and the lazy Health, About, map, alerts, gross-price, trip editor and mandi detail chunks. The app shell uses a small bilingual welcome, then loads only the selected language’s comparison copy and defers secondary-screen copy until navigation.

| Language | Theme | Installed/offline, retry, focus, targets | Cache entries |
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

The script reports the maximum observed Hindi shell plus active-font bytes for the publisher test. The recorded value was **127,389**.

```sh
V2_HINDI_COLD_SHELL_BYTES="$(awk -F= '/^V2_HINDI_COLD_SHELL_BYTES=/{print $2}' national-shell.txt)" \
  python3 -m unittest -v \
  pipeline.tests.test_v2_comparison.RealReplayTests.test_real_rolling_comparisons_fit_hindi_cold_gate
```

## Checks

| Check | Result |
| --- | --- |
| Web lint, strict TypeScript and Vitest | Passed. Vitest ran 344 tests. |
| Cold national worker fallback | In Chrome, a cold Welcome visit installed once and reopened offline without painting a comparison. Vitest covers idle and timer fallbacks, early registration on comparison paint, and the pilot load path. |
| First-entry Settings | `continues from first-entry Settings straight to the Hindi state picker` reproduced the extra welcome screen before the fix and passed after it. `previews Hindi on the welcome screen until Continue` passed. |
| Default and national production builds | Passed. |
| Full pipeline suite | 313 passed, one optional test skipped for the missing 29 November daily receipt. |
| Real rolling Hindi cold gate | Passed separately with 127,389 bytes for the shell and active font. |
| CI and operations, including CloudFormation lint · Build run | 47 passed. |
| Geography and font Python suites · Build run | 47 geography tests and one font test passed. |
| Ruby capture workflow check and both offline template renders · Build run | Passed. |
| Missing audit inputs · Build run | Clean skip before browser launch. |
