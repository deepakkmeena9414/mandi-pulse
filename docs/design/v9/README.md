# Mandi Pulse · Premium v9

**Design review · 7 December 2026**

Open [first visit](prototype.html#screen=welcome&lang=hi&theme=light), [Today in Hindi](prototype.html#screen=today&lang=hi&theme=light), [Today in English](prototype.html#screen=today&lang=en&theme=light) or [dark Today](prototype.html#screen=today&lang=hi&theme=dark). The prototype is a local, self-contained file. Its fixed review date is 7 December 2026 IST. The prices, distances, quotes and capture times are illustrative, and the voice and alert controls demonstrate their flows. [V8 comparison](../v8/prototype.html) · [V7 comparison](../v7/prototype.html)

## Three gradient identities

| Direction | Design | Tile |
| --- | --- | --- |
| Grainlift | A rising stem joins three separated kernels. | Emerald and teal with a fine gold edge. |
| Mandi म | A drawn Devanagari म carries the rise into its headline. | Plum, berry and copper with sunrise-gold light. |
| Terrace Rise | A low sun arc fits into stepped field terraces. | Sapphire and violet with a mint edge. |

**Recommend Grainlift.** Its rising stem and separated kernels stay legible at 16 px. The emerald and teal tile with a warm gold edge connects the icon to the comparison card.

The [offline options sheet](logo/options.html) shows each colour treatment alongside its one-colour mark and wordmarks. Each of the three [source directories](logo/) contains 16/32 px favicons, 192/512 px app icons, a 512 px maskable master, standalone and mono marks, and outlined Latin and Devanagari lockups. The maskable masters scale their foregrounds to 70%, 70% and 78% around the 48-unit centre so each fits inside the 19.2-unit safe radius. The gradient and rim continue through the crop. All 27 masters rendered with the local SVG rasteriser. The options sheet uses inline paths and locally scoped gradient IDs.

## What changed from v8

| Surface | V8 | V9 |
| --- | --- | --- |
| Identity | Flat, quiet colours and a sun over two furrows | Three new silhouettes with gradient tiles and a small glossy edge. Grainlift is the identity in the prototype. |
| Canvas and chrome | Warm paper and a header that blurred on scroll | A soft warm-white canvas with sage and gold light, a single faint furrow drawing, and frosted header and phone navigation. Dark has its own palette. |
| Signature comparison | A light surface and small tinted accents | The leading same-date estimate gets a deep emerald gradient, gold ₹ figure, layered shadows and a fine rim. The comparison names both mandis and retains the ₹2,120 delta. |
| Motion | A straight 240 ms price entrance | A short canvas settle, a rising card, a settling amount, a one-time light sweep and ±2° mouse tilt. The price is visible at first paint. Three shimmer passes use the same skeleton geometry. |
| Crop marks | One stroke colour | The same six crop silhouettes with a restrained second stroke, keyed to the comparison palette. |
| First desktop visit | Intro and selector | A large bilingual headline alongside a dated sample comparison. The selector and three trust facts follow in the first-view composition. |
| Returning desktop | Comparison beside a list and schematic | The signature card is the focal point, with the list and schematic retained. A 1,312 px content maximum balances 1280, 1440 and 1920 px. |
| Capture | DPR 2 page captures | Fresh pages at DPR 1, one explicit compositor clip, and a repetition check on the decoded pixels before saving. |

The sample Today shows **₹91,592** for 20 quintals in Badnagar Mandi and **₹89,472** in Ujjain Mandi, the nearest covered mandi. Old and offline prices retain their 30 November date and a neutral card. One quote gets a neutral estimate and an explanation of what is missing. Quote dates and capture timestamps remain separate. The receipt shows freight for both ways, the fee on the sale and the estimate per quintal and per load. Trip advice depends on field verification. [Design system](../../design-system.md) · [National scope](../../03-nationwide-plan.md)

## Tokens and measured contrast

The ₹ amount uses the existing Inter Semibold review font, with tabular lining figures and −0.071 em tracking on the signature card. The Hindi review uses the existing Noto Sans Devanagari subset. Hindi headings keep normal tracking, with 1.22 line height on the large welcome heading and 1.35 elsewhere. Body sizing stays 16 px. Controls target at least 48 × 48 CSS px, with a 3 px external focus ring.

| Token group | Light | Dark |
| --- | --- | --- |
| Canvas / sage / gold / furrow | `#FCFAF6` / `#EDF7EF` / `#FFF3DF` / `#EEEAE0` | `#101915` / `#182822` / `#21251A` / `#26342C` |
| Paper / neutral control | `#FFFEFA` / `#F0F1E9` | `#1C2923` / `#2A392E` |
| Ink / muted | `#182721` / `#46564D` | `#F3F4E9` / `#C2CEC2` |
| Control boundary / decorative line | `#66786C` / `#DEDFD4` | `#9EAFA0` / `#3E4D42` |
| Best / tint | `#1A513D` / `#E4EEE6` | `#C2E7CA` / `#2D4235` |
| Old / tint | `#714412` / `#FBECD1` | `#FFD69E` / `#443624` |
| Error / tint | `#89352E` / `#F9E8E4` | `#FFBFB7` / `#462B29` |
| Action / label / focus | `#203A30` / `#FFFDF8` / `#315980` | `#E5EFDF` / `#1E2D24` / `#BAE1FF` |
| Glass / worst composite | 94% paper / `#F0EFEB` | 94% paper / `#2A3630` |
| Signature gradient, lightest to deepest | `#215447` → `#12392F` → `#081D1C` | `#204F43` → `#11362E` → `#071A19` |
| Signature amount / text / secondary | `#FBE0A5` / `#FFF9EA` / `#D2E5D9` | Same |
| Signature outline / primary fill / label | `#ABBEAF` / `#F7E2B3` / `#1D3025` | Same |

### Signature card

WCAG relative sRGB luminance ratios are shown in the order of the named backgrounds. The light sweep’s maximum opacity is 9% of `#FFEBC3`. Compositing it over the brightest stop yields `#356252` in light and `#345D4F` in dark. The date/action band adds a 40% `#071F1D` layer. The table uses the worst sweep behind the band as well.

| Content | Gradient lightest stop light / dark | Brightest sweep light / dark | Other surfaces light / dark |
| --- | ---: | ---: | --- |
| Gold amount, crop and focus | 6.73 / 7.21 | **5.40 / 5.77** | Date band 7.99 / 8.33. Delta 11.19 / 11.19. Crop seal 10.26 / 10.26. Track 5.95 / 5.95. |
| Warm white mandi, date and control labels | 8.25 / 8.84 | **6.62 / 7.08** | Date band 9.80 / 10.21. Secondary control on the deepest stop 16.62 / 17.07 and on hover 12.10 / 12.57. |
| Secondary text, including load and baseline context | 6.58 / 7.05 | **5.28 / 5.65** | Date band 7.82 / 8.15. Delta background 10.94 / 10.94. |
| Boundary and nearest bar | The brighter sweep measurements are conservative | **3.55 / 3.79** | Band 5.25 / 5.47. Delta 7.35 / 7.35. Bar track 3.91 / 3.91. |
| Gold button boundary | The brighter sweep measurements are conservative | **5.46 / 5.84** | Dark label on gold fill 10.98 / 10.98. |

### Canvas, glass and neutral controls

The wash is measured at the canvas, sage and warm stops. The glass measurements composite over black in light and white in dark. The ranges include the opaque neutral cards, the pale non-winning card gradients and the relevant tints.

| Text or control pair | Light | Dark |
| --- | ---: | ---: |
| Ink on canvas / sage / warm stop | 14.91 / 14.18 / 14.17 | 16.15 / 13.86 / 14.08 |
| Muted on canvas / sage / warm stop | 7.46 / 7.10 / 7.09 | 11.01 / 9.45 / 9.60 |
| Ink / muted on furrows | 12.94 / 6.48 | 11.76 / 8.01 |
| Ink / muted on worst glass | 13.51 / 6.76 | 11.34 / 7.73 |
| Ink / muted on paper | 15.40 / 7.71 | 13.61 / 9.28 |
| Minimum ink / muted across soft, neutral hero and best tint | 13.08 / 6.55 | 9.75 / 6.64 |
| Best label on paper, soft, neutral hero and best tint | 7.72–9.09 | 8.02–11.20 |
| Old label on canvas, wash, furrows and old tint | 6.89–7.94 | 8.54–13.11 |
| Error on paper / error tint | 7.97 / 6.77 | 9.63 / 8.17 |
| Primary label / primary boundary minimum | 12.09 / 10.68 | 12.19 / 10.30 |
| Outline minimum across wash, surfaces, chart track and glass | 3.49 | 3.88 |
| Focus ring minimum across wash, glass and status surfaces | 6.09 | 7.88 |

The three logo marks on their brightest gradient stops measure **3.89:1**, **4.66:1** and **5.13:1** respectively. Logo rim, wallpaper, highlights and hairlines are decorative. Text and shape convey the lead, price date, comparison and connection state alongside colour.

## Motion and fallbacks

The canvas settles in 650 ms, the card rises in 470 ms, the number settles in 340 ms after a 120 ms offset, and the light sweep completes in 620 ms. These run together, once per initial view. Pressing scales controls to 0.98. Sheets enter in 240 ms and restore focus on Close or Save. Loading shimmers for three passes of 1,050 ms before resting.

- Reduced motion keeps the price and skeleton static. The capture profile uses this mode as well.
- Tilt is bounded to ±2° on a fine mouse pointer, updates at most once per animation frame and resets on exit, scroll or preference change. Touch, keyboard and devices without a fine pointer get the same stable card. No motion-sensor permission is needed.
- Browsers without backdrop filtering get opaque paper in the header and bottom bar. Missing CSS masking leaves the gradient canvas alone. The dark card has a solid emerald fallback, and the logo has a flat SVG master.

## Byte budget

These are gzip level 6 source slices and encoded font file sizes. The slices share strings in a real bundle, and the allowances below are net **Build projections**. The offline HTML contains every state and the same embedded review fonts as v8. It measures **116,275 B gzip** and **230,451 B raw**.

| Element | Measured source or file | Cold Build treatment |
| --- | ---: | --- |
| Palette, wash, glass and header/press CSS | 1,620 B gzip including wallpaper | +295 B net for the palette and chrome group after replacing old rules |
| Single furrow texture | 453 B gzip within that group | +455 B allowance, within the 2,048 B wallpaper limit |
| Grainlift inline gradient tile and single favicon | 530 B and 533 B gzip | +500 B net versus the existing header and favicon |
| Other logo assets | 211–253 B mark, 491–534 B tiles, 1,979–3,322 B outlined lockups | Load the selected header tile and favicon. The options and install masters stay outside the foreground. |
| Signature styles and comparison renderer | 935 B and 1,972 B gzip | +390 B net after replacing existing hero and comparison surface |
| Motion and shimmer | 579 B gzip | +210 B net replacing current animation and skeleton rules |
| Crop illustration | 248–274 B gzip each | +190 B net for the visible icon after replacing the current crop glyph group. Other icons stay with the selector. |
| Empty and error illustrations | 275 B and 249 B gzip | With the recovery views |
| Landing renderer and new layout | 2,087 B and 862 B gzip | +250 B net shared entry. Desktop excess uses the desktop reserve. |
| Fine-pointer tilt | 697 B gzip | Defer to wide-layout entry in the Build. The capture runner ships separately from the app. |
| Compact desktop map | 647 B gzip | Desktop reserve. Reuses the selection and makes zero tile requests. |
| Receipt and trip-sheet wrapper | 492 B gzip | Defer with supporting views. |
| Retire old ornament, count-up, duplicate travel presentation and portrait-only rules | Replacement saving to verify | −940 B budget credit after consolidation |
| Data and active font requests | Six existing data files | Data +0 B. Same font families as v8, scoped to covered labels and amounts. |

| Illustrated crop | gzip bytes |
| --- | ---: |
| Soybean | 257 |
| Wheat | 257 |
| Onion | 266 |
| Mustard | 274 |
| Cotton | 266 |
| Maize | 248 |

The font proof uses the same faces as v8. English uses the **5,600 B** fixed-label Inter subset. The v9 Hindi proof is **5,632 B** for five fixed Hindi labels, including the welcome headline, plus the existing **2,696 B** Inter amount subset. Dynamic labels and body can use the system stack on the cold route. Scope the subset to the supported strings and preserve full-word shaping. Review fonts add no new resources to v9.

| Projected first comparison | English | Hindi |
| --- | ---: | ---: |
| Largest recorded cold comparison | 141,467 B | 143,670 B |
| V9 mobile UI allowance | +1,350 B | +1,350 B |
| Active fonts versus the recorded baseline | −1,832 B | −388 B |
| **Phone total** | **140,985 B** | **144,632 B** |
| Wide welcome, compact map and fine-pointer reserve | +3,000 B | +3,000 B |
| **Desktop total** | **143,985 B** | **147,632 B** |
| Remaining before 150,000 B on desktop | 6,015 B | 2,368 B |

The projected phone totals also meet the recorded 145,000 B Build target. Measure real emitted CSS, script, images, fonts and all six data responses before promotion. The forecast assumes the stated replacement savings and the recorded replay data. [National shell measurements](../../../web/evidence/national-shell-budget/README.md) · [ADR 0011](../../adr/0011-nationwide-registry-and-bundle.md)

## Capture and verification

```sh
node docs/design/v9/capture.mjs --check-dom
```

The check covers all 100 screen variants, language through initial and live hashes, quote and winner states, pricing, crop fallback, trip focus, the history chart and reporting gaps, voice, alerts, maps, bounded pointer tilt and the 27 inline logo assets. The offline image guard passes a single painted frame and rejects valid-size PNGs that repeat their content as quadrants or strips, including slight shade differences.

The maintainer can run the same script with `CHROME_PATH` set to the local Chrome executable. It opens each case in a fresh page at DPR 1, holds the viewport fixed, waits for fonts and two frames, then asks Chromium’s compositor for one viewport clip. Capture uses reduced motion and solid papers on the glass bars to keep those surfaces in a single paint. The runner decodes each PNG, checks its dimensions, and compares painted edges across quadrants and horizontal and vertical strips before writing it. The history target is the exact `#daily-prices > summary` element. Browser geometry, PNG rendering and handset checks are pending outside the sandbox. [Capture runner](capture.mjs)

| CSS viewport | Screens | Variants |
| --- | --- | ---: |
| 390 × 844 | Welcome, Setup, Today, Older Quotes, Ranked Mandis, Detail and History, Trip Editor, Map, Alerts, Data Health, Voice, Offline, Error, Loading, Empty, Settings, Lone Quote, Calculation and Crop Details | 76 |
| 1280 × 900, 1440 × 900 and 1920 × 900 | Welcome and Returning Today | 24 |

Each viewport uses Hindi and English in light and dark, one file per case. Tall screens show their first viewport.

## Build sequence after approval

1. **Identity and foundation.** Implement the Grainlift mark and manifest sources. Add the light-first gradient, dark palette, glass and solid fallback in the shell, startup styles, Settings and navigation. Keep the current checked font files and scope any production subsets to their approved strings.
2. **Entry and comparison.** Wire the wide welcome, selector and trust facts through the real national catalogue and data-health summary. Reuse the exact-lot calculation, known distance origin and named nearest covered mandi. Apply the signature surface only when the existing freshness and ranking gates permit a lead. Keep stale, offline, lone, missing and gross-only cases neutral.
3. **Supporting views and motion.** Use the same stage geometry for the loading state. Add the bounded wide-layout tilt and one-time CSS sequence. Preserve the trip and receipt sheets, keyboard focus and installed/offline state. Defer unrelated crops, detailed health, chart history, maps and desktop-only paint.
4. **Release gates.** Rerun the national typical/largest and dense stress fixtures. Verify 320 px and larger phones, 200% zoom, 1280/1440/1920 px, reduced motion, stale dates, TalkBack, focus and 48 px targets, cold slow-network and installed-offline paths. Record actual bytes and ensure every case clears the 150,000 B gate. [National release gates](../../03-nationwide-plan.md)
