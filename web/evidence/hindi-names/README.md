# BUILD evidence · Hindi place names

The registry contains 639 names across Madhya Pradesh, Punjab and Uttar Pradesh. The 125 districts use 79 accepted OSM names and 46 transliterations. The 514 markets use 60 accepted OSM names and 454 transliterations. Transliteration entries remain marked for local spelling review. Four accepted OSM spellings have explicit display overrides.

Run `python3 scripts/geo/build_names.py` from the repository root to regenerate the registry. The script uses the saved OSM response only when its query, feature, matched label and fetch date agree with the accepted geography. It reads fallback spellings from `config/geo/name-transliterations.tsv`. It also includes markets from both dated captures that publish prices without reviewed routing. When a later feed introduces a market outside the registry, the publisher retains its source label. Add a reviewed transliteration and regenerate the registry once its dated capture is available locally.

## Screenshots

The 430 × 932 Chromium 159.0.8154.6 captures use fresh mobile browser contexts with the production build and published Ujjain soybean data from 29 November 2026. The release ID is `9968e041935de4af6c42bea51b74dc914787837f2ecb2e8e2d6a572ab8473bc6`. The walkthrough selects Hindi and confirms the default lot. Today, List, Detail and Map use 00:42 IST on 30 November to exercise the saved-quote view. Alerts uses 21:30 IST on 29 November so the local preview has an eligible quote date.

| Theme | Today | List | Detail | Map | Alerts |
|---|---|---|---|---|---|
| Light | [Today](hi-light-430-today.png) | [List](hi-light-430-list.png) | [Detail](hi-light-430-detail.png) | [Map](hi-light-430-map.png) | [Alerts](hi-light-430-alerts.png) |
| Dark | [Today](hi-dark-430-today.png) | [List](hi-dark-430-list.png) | [Detail](hi-dark-430-detail.png) | [Map](hi-dark-430-map.png) | [Alerts](hi-dark-430-alerts.png) |

## Verification

- The 56 offline pipeline tests cover both saved dates, complete Hindi coverage, exact English labels, reproducible generation, and rejection of Hindi text from an unaccepted result.
- The 166 offline web tests cover both scripts in the picker, localized detail and data views, local alert preferences and preview, and lot label separators. ESLint, TypeScript and the production build passed.
- The browser walk checked Hindi locations in the hero, route strip, list, detail header, map legend, Alerts and Data. Both themes reopened Today offline after the production app cached the comparison.
- The cold first route with the 29 November bundle transferred 139,297 bytes in English and 148,246 bytes in Hindi. The measurement uses gzip level 6 for text, file size for fonts, and includes all foreground data and assets. Background service-worker precaching is excluded.
- The 30 November bundle has larger state market and quote shards. Applying the same compression to those inputs adds roughly 11 KB to the measured route, so the Hindi route would exceed 150 KB with that bundle.

| Stage | Work | Model | Effort and tokens | Rationale |
|---|---|---|---|---|
| Build | Registry, publisher integration, PWA updates and verification | Codex, GPT-6 | Exact model variant, reasoning effort and token usage unavailable | Verify cache provenance and both saved releases, then exercise the mobile comparison and alert flows in both themes. |

## Review fix verification · 2 December 2026

The publisher now writes optional v1 district comparison shards under `comparison/{districtId}/`. Each shard carries market data for the selected district and its reviewed neighbours, or the exact quotes for one crop in that area. The catalogue advertises the shards with `districtComparisons`. The app can still open earlier v1 bundles and Data can still load state coverage. Hindi search aliases come from `config/geo/name-aliases.json` and are rebuilt into the name registry.

Cold first-route measurements used Chromium 159.0.8154.6 at 430 × 932 with a new mobile profile for each language and HTTP cache disabled. The local server paired the production build with byte-for-byte copies of the live data responses, then repeated the test with a clean 29–30 November offline publisher replay. These totals sum foreground response bodies through network idle and font readiness. Text was served with gzip level 6 and WOFF2 used its encoded file size. Service-worker precaching was disabled for these runs.

| Default Ujjain soybean route | Release ID | English bytes | Hindi bytes |
|---|---|---:|---:|
| Live 2 December, no matching quotes | `441d529e87bc98acb67161b8c9ecf271887a2f9d3fd52ed38146f3b7e82ea18b` | 140,796 | 149,803 |
| Rebuilt 30 November, quotes and receipt rendered | `1e7c4483883b5264d52ecf23fd5add8ba527c399ad1f8123bbe9753a6471fb9f` | 134,220 | 143,227 |

The rebuilt route downloaded 1,431 bytes of local market data and 739 bytes of local quotes. [Live release pointer](https://deepakkmeena9414.github.io/mandi-pulse/data/v1/latest.json)

All 172 web tests, ESLint, TypeScript, the production build, 57 pipeline tests and seven CI tests passed. At 320 px, browser checks in both themes and languages exercised the switch description, keyboard toggle, 48 px target and offline reload of Today, its receipt and Alerts.

| Stage | Work | Model | Effort and tokens | Rationale |
|---|---|---|---|---|
| Review | Five findings for PR #14 | gpt-6.2-sol | High. Token usage unavailable. | Review farmer-facing alerts, name compatibility and exact lot labels. |
| Review fix | Regression fixes, district comparison shards and cold-route measurements | Codex, GPT-6 | Exact model variant, reasoning effort and token usage unavailable. | Verify old and new release formats, local and offline comparison behaviour, and the live transfer budget. |
