# MP-46 national picker browser evidence

Chromium 159.0.8154.6 served the production national build and local v2 fixtures. The checked-in fixture supplied the comparison and gross rows. A fixture-only overlay supplied all 36 states and UTs, and a second fixture expanded the MP index to 250 crops. Browser checks used 6 December 2026 in IST.

## Screenshots

The 12 PNGs total **1,073,613 bytes**. They cover English and Hindi, light and dark themes, 320 and 1,024 CSS px, a failed download and an offline return to saved gross prices.

| Screenshot | Bytes | View |
| --- | ---: | --- |
| [en-dark-1024-calculation.png](en-dark-1024-calculation.png) | 139,476 | Expanded trip calculation with modal, round-trip freight, fee, origin and estimated net. |
| [en-dark-1024-mandi.png](en-dark-1024-mandi.png) | 91,540 | National mandi detail with minimum, modal and maximum for the selected lot. |
| [en-light-320-comparison.png](en-light-320-comparison.png) | 106,642 | Dated exact-lot comparison with the nearest covered mandi. |
| [en-light-320-gross.png](en-light-320-gross.png) | 72,714 | Online gross prices with wholesale, retail and unverified-market labels. |
| [en-light-320-offline.png](en-light-320-offline.png) | 72,032 | Saved gross prices reopened through the state picker with the network disabled. |
| [hi-dark-320-comparison.png](hi-dark-320-comparison.png) | 122,915 | Hindi comparison with dated coverage and trip assumptions. |
| [hi-dark-320-health.png](hi-dark-320-health.png) | 71,203 | Hindi Data Health with the verified check separate from release coverage. |
| [hi-dark-320-state.png](hi-dark-320-state.png) | 72,044 | Hindi state picker with shaped conjuncts, left-aligned rows and 48 px targets. |
| [hi-light-1024-about.png](hi-light-1024-about.png) | 118,494 | About with v2 quote provenance and release ID. |
| [hi-light-1024-crop.png](hi-light-1024-crop.png) | 78,559 | Hindi crop picker with search, category and local availability. |
| [hi-light-1024-district.png](hi-light-1024-district.png) | 63,514 | Hindi district picker with aligned choices. |
| [hi-light-1024-error.png](hi-light-1024-error.png) | 64,480 | A quote shard returns 503. Retry preserves the chosen area. |

The glyph fix refreshed the English calculation, mandi, comparison, gross and offline screenshots. At 32 px in Chromium, the Latin middle dot advanced 6.266 px after the fix and 0 px before it. The spaces on both sides measured 6.781 px each.

The question-mark fix refreshed the four screenshots where the lot confirmation is visible. At 320 CSS px, Chromium kept “FAQ?” and “FAQ है?” intact when the prompt wrapped.

## Cold first comparison

Each run used 18 foreground requests, including six data requests. Text uses gzip level 6 and fonts use their WOFF2 file size. The 250-crop runs used 400 kbps download, 400 ms RTT and 4× CPU throttling. Service-worker installation traffic was measured separately.

| Fixture and language | Data gzip bytes | Light 320 px | Dark 320 px | Light 430 px | Dark 430 px |
| --- | ---: | ---: | ---: | ---: | ---: |
| Compact, English | 3,469 | 132,662 | 132,662 | 132,662 | 132,662 |
| Compact, Hindi | 3,469 | 141,736 | 141,736 | 141,736 | 141,736 |
| 250 crops, English | 6,471 | 135,664 | 135,664 | 135,664 | 135,664 |
| 250 crops, Hindi | 6,471 | 144,738 | 144,738 | 144,738 | 144,738 |

The largest fixture measured 144,738 bytes, down from 149,552 bytes, with 262 bytes of headroom against the 145,000-byte review target. The throttled journeys showed a useful comparison 814–1,062 ms after crop selection, with maximum CLS 0.016. In the separator glyph verification, the worker precached 55 shell files with 278,434 encoded bytes, plus 5,490 gzip bytes for the worker script. The shell inventory contained only app assets.

The keyboard checks covered heading focus after navigation, entry into the picker tab order and Escape from mandi detail. State, district and crop rows aligned to the start edge. Visible controls checked in the changed screens met the 48 px target. Four Chromium journeys exercised both languages and themes with a synthetic 503 and an installed offline reload. Axe reported zero violations in the scanned states. Physical handset and TalkBack checks remain pending.
