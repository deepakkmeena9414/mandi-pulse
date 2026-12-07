# Mandi Pulse · Farmer-centred v10

**Design review · 7 December 2026**

A farmer sets out early with a crop they have worked hard to grow and a family waiting for what it will bring home. Mandi Pulse greets them in their language and puts the mandi, the price date and the amount they could bring home within reach. When another mandi could pay more for the same load, a small moment of warmth acknowledges the harvest and shows exactly what the estimate is compared with.

Open [पहली बार · हिन्दी](prototype.html#screen=welcome&lang=hi&theme=light), [आज · हिन्दी](prototype.html#screen=today&lang=hi&theme=light), [Today · English](prototype.html#screen=today&lang=en&theme=light), or [Today · dark](prototype.html#screen=today&lang=hi&theme=dark). The prototype is a self-contained local HTML file. The greeting follows the current hour in India. Quotes and trip inputs are fictional and the review comparison is dated **7 December 2026 IST**. Opening the voice practice uses a scripted phrase, with the microphone off. Map and alert previews also use the sample data. [V9](../v9/README.md) · [V8](../v8/README.md) · [V7](../v7/README.md)

## What changed from v9

| Surface | V9 | V10 |
| --- | --- | --- |
| First words | A comparison question | A Hindi-first welcome and an inclusive greeting for morning, afternoon, evening or night. The current place and crop are still visible. |
| Signature | Emerald jewel card, gold digits, sheen and pointer tilt | A cream-to-haldi sunrise card in light mode and warm soil tones in dark. The number is present at its final value on first paint. A positive lead over the named nearest mandi gets a short motion on the harvest note. |
| Illustration | Crop glyphs, field trace and status vignettes | A woman farmer drives a loaded tractor-trolley across ploughed fields at dawn. Hands with grain, a mandi yard and seedlings connect the positive, saved and empty states to the same setting. The artwork sits in its own space. |
| Voice | Voice in navigation and immediate sample transcription | **बोलकर पूछें** / **Ask by voice** beside the place and crop. The practice screen has a listening state, Cancel, a sample phrase and confirmation. Choosing a crop by hand stays available. |
| Desktop | Intro beside a sample card. Returning list beside a compact map. | Welcome pairs an editorial heading and dated example with the road scene. Returning Today puts the estimate beside nearby mandis and the road scene. The dedicated map is one labelled action away. The two compositions share a 1,312 px content maximum. |
| Identity | Grainlift, Mandi म and Terrace Rise | Three new marks on sunlit gradient tiles. The prototype uses Grain in Hand. |

The example compares the same yellow soybean and source grade for **20 quintals**. Badnagar Mandi has an estimated **₹91,592 in hand**, **₹2,120 more** than Ujjain Mandi, the nearest covered mandi, at **₹89,472**. The receipt shows round-trip freight, the fee on the sale, the estimated amount per quintal and per load. Distance names Ujjain district centre as the origin. The old and saved views keep **30 November** as the quote date and show the sample capture separately on **1 December, 21:15 IST**. A lone quote, a tie and old or saved prices use a neutral card. Available prices and trip advice depend on exact lot, coverage, reported dates and field checks. [Trip contract](../../02-plan.md#from-a-quote-to-a-comparison) · [Nationwide plan](../../03-nationwide-plan.md)

## Three logo directions

| Direction | Mark and gradient | Minimum mark contrast | Maskable foreground radius tested |
| --- | --- | ---: | ---: |
| [Grain in Hand](logo/options.html#grain-in-hand) | Two cupped hands and a single grain. Peach-orange → haldi → paddy green. | 5.86:1 | 16.19 / 19.20 |
| [First Load](logo/options.html#first-load) | A trolley wheel with three short sunrise rays. Orange → harvest gold → straw. | 6.56:1 | 15.72 / 19.20 |
| [Mandi Seal](logo/options.html#mandi-seal) | A drawn **मं** with a seed at its dot. Tangerine → warm yellow → fresh leaf. | 6.66:1 | 18.18 / 19.20 |

**I recommend Grain in Hand** because the cupped shape and separate seed hold up at 16 px and make the farmer’s crop the focus of the mark. Its warm gradient fits the dawn palette on Today.

The [offline options sheet](logo/options.html) and [SVG sources](logo/) include 16 and 32 px favicons, 192 and 512 px app icons, a full-bleed 512 px maskable source, a flat tile, standalone and mono marks, and Latin and Devanagari lockups. The lockups use the shaped product name outlines from v9 with the new marks. All 30 masters rasterized offline, including the three 16 px favicons. The maskable measurements use solid foreground pixels at 512 px, scaled to the 48-unit artboard.

## Palette and type

| Token | Light | Dark |
| --- | --- | --- |
| Canvas / sky wash / straw wash / furrows | `#FCF8EE` / `#EEF3ED` / `#FAECD4` / `#EEE3D1` | `#211914` / `#282825` / `#30231C` / `#392A21` |
| Paper / soft / neutral card wash | `#FFFCF4` / `#F3EBDC` / `#F5E9D4` | `#2D221C` / `#3A2C24` / `#382B22` |
| Text / secondary | `#36251E` / `#604D40` | `#FFF0DA` / `#DFC9B2` |
| Outline / divider | `#7B6252` / `#E3D6C3` | `#C2A58C` / `#594336` |
| Best label / fill | `#28533A` / `#E7EFDA` | `#C7E4AA` / `#33412C` |
| Old quote label / fill | `#7A461B` / `#FAE8CA` | `#FFD19B` / `#4D3220` |
| Error label / fill | `#8B352B` / `#F8E6DF` | `#FFC0B1` / `#512E28` |
| Primary action / label / focus | `#743B2C` / `#FFFBEF` / `#245A75` | `#FFE3B2` / `#43291F` / `#AADCF5` |
| Voice label / fill / hover | `#713829` / `#FBEBD8` / `#F5DEC6` | `#FFDBC0` / `#533425` / `#603C2B` |
| Signature start / middle / end / date and action band | `#FFF4D7` / `#FFE3A8` / `#F7C779` / `#FFF1D0` | `#573927` / `#4B3024` / `#35241C` / `#4B3024` |
| Signature ink / secondary | `#412A21` / `#604636` | `#FFF1D9` / `#EDCFAA` |
| Signature track / baseline bar | `#F5D7A6` / `#795340` | `#694432` / `#DEC3A3` |
| Frosted header and nav, worst composite | 96% paper over black · `#F5F2EA` | 96% paper over white · `#352B25` |

The Hindi type stack uses the device’s Devanagari fonts with normal tracking and room for matras. The English welcome and greeting use local Georgia with a serif fallback. Body text uses a system stack at 16 px, with tabular lining figures for prices. The main amount scales from 44 to 100 px. Use a 16 px phone gutter, 24 px card radii and 48 px minimum controls with an external 3 px focus ring.

### Measured contrast

Ratios use relative sRGB luminance. Gradient readings use each stop. Glass uses the worst opaque backdrop composite. The scenes carry no text. The dated answer and the words next to the hands sit on the signature gradient, a solid date band or the opaque best fill. Furrows sit behind page-level text and have their own measurement. Clock and trend symbols accompany text labels.

| Pair | Light | Dark |
| --- | ---: | ---: |
| Text on canvas, sky wash, straw wash, furrow and worst glass | 13.75 / 12.97 / 12.51 / 11.49 / 13.03 | 15.43 / 13.18 / 13.54 / 12.26 / 12.29 |
| Secondary on those same surfaces | 7.52 / 7.09 / 6.84 / 6.28 / 7.13 | 10.82 / 9.25 / 9.50 / 8.60 / 8.62 |
| Minimum body / secondary on paper, soft and neutral card wash | 12.14 / 6.64 | 11.96 / 8.39 |
| Signature ink on its three stops and solid band | 12.15 / 10.65 / 8.49 / 11.88 | 9.33 / 10.78 / 13.26 / 10.78 |
| Signature secondary on its three stops and solid band | 7.90 / 6.93 / 5.52 / 7.72 | 6.98 / 8.07 / 9.93 / 8.07 |
| Best label on signature gradient minimum / on best fill | 5.61 / 7.43 | 7.48 / 7.81 |
| Best bar / baseline bar on signature track | 6.34 / 4.85 | 6.11 / 5.03 |
| Old label on furrow / old fill | 6.08 / 6.42 | 9.72 / 8.28 |
| Error label on error fill / paper | 6.58 / 7.75 | 7.58 / 9.89 |
| Primary action label / minimum fill against paper, soft, band and glass | 8.44 / 7.37 | 10.71 / 9.66 |
| Voice label on fill / hover | 7.82 / 7.02 | 8.56 / 7.41 |
| Minimum control outline on interactive surfaces | 4.46 | 4.68 |
| Minimum focus ring on canvases, neutral, status and signature surfaces | 4.80 | 7.06 |

The celebratory note moves 5 px peak-to-peak for 440 ms once on entry. The listening waveform runs three gentle passes in practice. Reduced motion keeps both still and also stops the skeleton shimmer and sheet transition. Solid paper replaces the glass bars when filtering is unavailable.

## Illustrations and timing

Gzip counts use Node zlib at level 6. Each new illustration is a standalone [SVG source](illustrations/). The review file includes the larger SVGs as inert text. They enter the DOM on the second animation frame or later, when their reserved slot comes within 96 px of the viewport. Browsers without an intersection observer mount the current screen’s scenes on that second frame. The date and amount render before either path starts.

| Artwork | Raw bytes | Gzip bytes | When it appears |
| --- | ---: | ---: | --- |
| [Dawn over ploughed fields](illustrations/dawn.svg) | 404 | 275 | Tiny inline SVG on the sample and fresh leading comparison. The inline class variant is 286 B gzip. |
| [Road to the mandi](illustrations/road-to-mandi.svg) | 5,416 | 2,119 | Welcome after the sample paints. Returning desktop after the estimate paints and the slot nears the viewport. |
| [Grain in hands](illustrations/grain-in-hands.svg) | 1,606 | 755 | Near a visible positive gain on the fresh comparison, after the price and gain text paint. |
| [Mandi yard](illustrations/mandi-yard.svg) | 2,085 | 963 | Saved view after the offline status and dated estimate paint. |
| [Crop growing](illustrations/crop-growing.svg) | 1,378 | 722 | Empty view after the explanation and change-crop action paint. |

The six labelled crop-picker drawings from v9 travel with the picker. Independently gzipped as SVG, they measure soybean **282 B**, wheat **282 B**, onion **292 B**, mustard **299 B**, cotton **290 B** and maize **273 B**. The voice waveform is **200 B gzip** and appears only in the voice view. The illustrated map and history chart have their own route or disclosure. Both retain textual equivalents.

### First comparison budget

The complete bilingual review file measures **121,746 B raw** and **35,795 B gzip**, with embedded sample data and no asset requests. This is a design measurement. The production estimate starts from the recorded largest national cold comparison including six data requests, shell, active fonts and favicon. Section sizes below are independently gzipped source slices. Build allowances are net changes against the existing shell. [Recorded national shell bytes](../../../web/evidence/national-shell-budget/README.md) · [150,000 B gate](../../adr/0011-nationwide-registry-and-bundle.md#size-gates-before-publishing)

| Element | V10 measured | Cold Build treatment |
| --- | ---: | --- |
| Furrow wallpaper in shell CSS | 374 B gzip of the mask rule | +380 B allowance. One inline field outline. |
| Header tile and selected favicon | 398 B and 413 B gzip | +325 B net for replacing existing marks. Install icons, alternates and lockups stay outside the comparison path. |
| Palette, signature card, controls and motion | 1,860 B palette and chrome slice including furrows, 912 B signature styles, 433 B motion | +250 B net after replacing current surface and layout rules. Use only the styles needed for the active route. |
| Greeting and voice entry | 762 B gzip for greeting and header renderers | +425 B net after replacing the comparison heading. Reuse navigation and microphone glyphs. Voice practice loads on entry to Voice. |
| Tiny dawn | 286 B gzip inline | +295 B with markup allowance. Reserve the small slot in the rendered card. |
| Retired effects and duplicated chrome | Build allowance to verify | −425 B estimate from removing count-up, redundant ornament and rules that serve them. |
| Wide landing layout | 1,145 B CSS and 1,978 B landing renderer | Reserve up to +1,500 B net desktop. Reuse the first-visit form, the same estimate and nearby list. |
| Large SVGs and scheduler | 505 B gzip scheduler slice. Scene sizes above. | +0 B through useful paint. Defer the relevant versioned asset until after paint and visibility. |
| Data and fonts | Six existing data files and the active script subset | +0 B. Preview uses system fonts. Build retains the recorded font transfer budget. |

| National largest replay | English | Hindi |
| --- | ---: | ---: |
| Recorded cold comparison | 141,467 B | 143,670 B |
| Shared phone allowance | +1,250 B | +1,250 B |
| **Projected phone** | **142,717 B** | **144,920 B** |
| Wide layout allowance | +1,500 B | +1,500 B |
| **Projected desktop** | **144,217 B** | **146,420 B** |
| Desktop headroom before 150,000 B | 5,783 B | 3,580 B |

The phone allowance targets the repository’s **145,000 B** Build target. The desktop returning illustration pair is **2,874 B gzip** before the scheduler and emitted wrappers. Measure the cold-to-answer waterfall and the subsequent deferred requests separately. The Build must fit the ADR’s combined transfer, total request and time gates on actual emitted files and replay data.

## Capture list

| Viewport | Screens | Planned PNGs |
| --- | --- | ---: |
| 390 × 844 | Welcome, Setup, Today, Older Quotes, Ranked Mandis, Detail and History, Trip Editor, Map, Alerts, Data Health, Voice, Voice Listening, Offline, Error, Loading, Empty, Settings, Lone Quote, Calculation, Crop Details | 80 |
| 1280 × 900, 1440 × 900, 1920 × 900 | First-visit Welcome and Returning Today | 24 |

Each row crosses Hindi and English with light and dark. Files follow `<screen>-<lang>-<theme>-<width>.png`, with `voice-listening` for the active practice capture. The capture URL pins the morning greeting and the runner selects reduced motion.

```sh
node docs/design/v10/capture.mjs --check-dom
```

With the locked web dependencies available, the offline check covers all **104 variants**. It checks language and hash navigation, greeting transitions, late SVG mounting and source parity, stale and saved dates, a tied and lone quote, trip maths and focus return, map and history, alerts, voice practice and all 30 logo assets. The v9 compositor guard accepts a single frame and rejects repeated quadrants and strips, including copies with small colour differences.

The maintainer can run `node docs/design/v10/capture.mjs` with `CHROME_PATH` set. It takes one compositor clip per fresh page at DPR 1, checks PNG dimensions and repeated pixels, and writes to `screens/`. It checks 48 px control bounds, horizontal overflow, the dated answer on the first view and visible illustration readiness. Chrome screenshots, browser geometry and handset checks are pending. [Capture runner](capture.mjs)

## Build plan after approval

1. **Identity and shell.** Apply the selected mark, maskable icon and lockups. Replace the palette and card styles in both themes. Preserve explicit language and theme settings. Keep the active-script font request within the recorded bytes and preserve visible text during font loading. Review Hindi copy and line breaks with native speakers before release.
2. **Price and entry.** Wire the welcome and selectors to the real catalogue. Calculate the time greeting in IST independently of the quote date. Reuse validated trip maths, original capture dates, exact lot, distance origin and the named nearest covered mandi. Test mixed dates, missing baseline, unknown fees or routes, gross-only coverage, ties, one quote and failed refresh. Gate the harvest note on a fresh comparable lead and a positive gain versus the baseline. Keep trip prompts behind field verification and current availability.
3. **Art and voice.** Inline the tiny dawn with the card. Split each larger SVG into a versioned optional asset, request it only after the laid-out answer and near the viewport, and insert it inline in the reserved slot. Use the service worker’s versioned cache for successful same-origin art responses. Keep optional art out of install precache and the validated quote cache. Retain compatible hashed art through the shell rollback window. An uncached or failed illustration leaves all text and actions available. Keep the microphone opt-in, support cancel and confirmation, and leave manual selection one tap away. Validate privacy and language support before wiring live recognition.
4. **Release evidence.** Replay the typical, largest and dense national cases in both languages. Inspect emitted bytes, keep all six data requests within budget and verify that art starts after useful paint. Check new, returning and installed-offline paths, both themes, 320 px phones, 200% zoom, 1280/1440/1920 px desktop, reduced motion, keyboard and TalkBack. If the hard cap fails, trim foreground chrome or defer presentation code before promotion. [Nationwide release gates](../../03-nationwide-plan.md)
