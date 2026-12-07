# Mandi Pulse · Premium v8

**Design for owner review · 7 December 2026**

Open [first visit](prototype.html#screen=welcome&lang=hi&theme=light), [Today in Hindi](prototype.html#screen=today&lang=hi&theme=light), [Today in English](prototype.html#screen=today&lang=en&theme=light) or [dark Today](prototype.html#screen=today&lang=hi&theme=dark) as a local file. The same file adapts to the phone and desktop widths. Settings includes the other quote and recovery states. [V7 baseline](../v7/prototype.html)

The review clock is fixed at 7 December 2026 IST. The only priced fixture is soybean around Ujjain. Other crops in the picker exercise the no-price state. Review prices, dates, distances and coverage figures are sample data. The map is schematic and voice and alerts are previews.

## Three logo directions

| Option | Mark | What it communicates |
| --- | --- | --- |
| Sun over Furrows | A round sun above two broad, rising furrows | The day’s mandi decision starts with the crop in the field. |
| Market Scale M | An M with two suspended pans | A mandi weighs produce and the farmer weighs two offers. |
| Rising Grain | Three rounded kernels on an upward diagonal | A crop can earn more at a different mandi. |

**Recommendation — Sun over Furrows.** The round sun and two field lines stay distinct at 16 px. The mark connects a fresh day at the mandi to the land the crop came from.

The [inline options sheet](logo/options.html) has nine previews per direction. The [SVG masters](logo/) include the free-standing mark, outlined Latin and Devanagari lockups, mono, 16 px favicon, 48 px tile, 192 and 512 px app icons and 512 px maskable icon. The lockups are shaped outlines with accessible names. The maskable marks on their 48-unit artboards fit inside a 19.2-unit radius, using scales of 84%, 84% and 70% respectively. All 27 standalone SVGs rasterised locally. The options sheet has inline paths and no image or font requests.

## What changed from v7

| Surface | V7 | V8 |
| --- | --- | --- |
| Brand | Seed and step could read as 4 | Three silhouettes and wordmarks reviewed as a system. The recommended tile uses evergreen and cream. |
| First comparison | White card, date strip and a light text inset | A warm layered surface and soybean engraving frame the date, mandi and tabular amount. A 240 ms one-time reveal moves the complete amount and comparison into place. |
| Nearest mandi | The difference appears in one sentence | A **+₹2,120** delta sits above two named amounts, **₹91,592** and **₹89,472**, with zero-based bars. The nearest covered mandi remains explicit. A lone quote keeps a neutral estimate and omits the delta and bars. |
| Illustration | Generic crop and state controls | Six related crop drawings, an empty-price field vignette and an incomplete-download illustration. Soybean is the only crop SVG instantiated on the first comparison. |
| Typography and surfaces | System fonts with paper cards | Embedded Inter Regular and Semibold and pinned Noto Sans Devanagari weights 400–650 for the review. Tighter Latin display spacing, extra Devanagari line height, hairlines and shallow layered elevation. |
| Desktop first visit | Welcome centred in a phone-sized column | An editorial introduction and field illustration beside the selector. Source format, capture time and the actual fixture’s coverage sit below. |
| Desktop returning | Answer and ranked list | The ranked list and a compact schematic map share a second column. The content stops growing at 1,312 CSS px, including gutters, at 1440 and 1920 px. |
| Header, navigation and feedback | Static header, standard Speak control and basic loading bars | Sticky header with a translucent surface on scroll, a labelled Speak pill with selected state and matching loading geometry. Native trip and calculation sheets enter in 220 ms; Close restores focus. |
| Files and capture | Linked logo assets, hash updates could miss language, and tall page captures | Inline logo previews, hash takes precedence over query and preferences, one fixed viewport per PNG, and history actions scoped by ID. |

The dated quote and capture timestamp have separate labels. Old and offline sample prices retain their 30 November quote date. The receipt gives sale amount, round-trip transport, fee on the sale, load and per-quintal estimate. Distances say where they start. Field verification determines when the Build can offer trip advice. [Design system](../../design-system.md) · [National scope](../../03-nationwide-plan.md)

## Tokens and contrast

| Role | Light | Dark |
| --- | --- | --- |
| Canvas / wallpaper | `#F6F3EA` / `#EAE7D9` | `#141B18` / `#1C2821` |
| Paper / neutral surface | `#FFFDF8` / `#EEEEE5` | `#202A24` / `#2B382E` |
| Hero gradient start / end | `#F3F7ED` / `#FFFDF8` | `#27382D` / `#202A24` |
| Ink / muted | `#1C2822` / `#4C5C53` | `#F0F1E7` / `#C2CEC1` |
| Outline / hairline | `#68766C` / `#DCDED1` | `#9CAE9E` / `#3C4B41` |
| Best / best surface | `#1D5541` / `#E3EEE4` | `#C0E7C8` / `#2D4235` |
| Old quote / old surface | `#74460E` / `#FAECD3` | `#FFD69B` / `#443522` |
| Error / error surface | `#8B342F` / `#F9E8E3` | `#FFBDB5` / `#452B29` |
| Action / on action | `#263D32` / `#FFFDF8` | `#E2EBDD` / `#1D2C24` |
| Focus | `#345B80` | `#BAE0FF` |
| Logo tile / logo ink | `#234C3B` / `#FFF9E9` | `#CFE6D1` / `#234433` |
| Sticky header | 94% paper, 14 px blur | 94% paper, 14 px blur |

Ratios below use WCAG relative sRGB luminance in the listed background order. The sticky header is measured over black in light and white in dark, its lowest-contrast backdrop in each theme. The gradient is measured at its two opaque endpoints, paper and hero start.

| Foreground or control | Background order | Light | Dark |
| --- | --- | --- | --- |
| Ink, chart line, control text and active navigation | Canvas, wallpaper, paper, soft, hero start, best, worst glass | 13.76, 12.30, 15.01, 13.08, 14.05, 12.80, 13.16 | 15.37, 13.41, 13.00, 10.80, 10.91, 9.49, 10.83 |
| Muted text and inactive navigation | Canvas, wallpaper, paper, soft, hero start, best, worst glass | 6.39, 5.71, 6.97, 6.07, 6.53, 5.95, 6.11 | 10.75, 9.38, 9.09, 7.55, 7.63, 6.64, 7.57 |
| Leading label, soybean drawing and leading bar | Paper, hero start, soft, best, track hairline | 8.51, 7.96, 7.41, 7.26, 6.35 | 10.93, 9.18, 9.08, 7.98, 6.82 |
| Old quote label and clock | Canvas, wallpaper, old | 7.21, 6.45, 6.86 | 12.79, 11.16, 8.63 |
| Error label and field edge | Paper, error | 7.85, 6.72 | 9.31, 8.09 |
| Primary button label and selected voice icon | Action | 11.50 | 11.93 |
| Primary button boundary and radio accent | Paper, soft, hero start, worst glass | 11.50, 10.02, 10.77, 10.08 | 12.10, 10.05, 10.16, 10.08 |
| Control edges, map pins, chart hatch and nearest bar | Canvas, wallpaper, paper, soft, hero start, best, track hairline, worst glass | 4.30, 3.85, 4.70, 4.09, 4.40, 4.01, 3.51, 4.12 | 7.47, 6.52, 6.32, 5.25, 5.30, 4.61, 3.94, 5.26 |
| Focus ring | Canvas, wallpaper, paper, soft, hero start, best, old, error, worst glass | 6.41, 5.73, 6.99, 6.09, 6.55, 5.96, 6.09, 5.98, 6.13 | 12.66, 11.05, 10.71, 8.90, 8.99, 7.82, 8.54, 9.32, 8.93 |
| Header mark | Logo tile | 9.21 | 8.17 |

The logo option tiles measure 9.21:1, 9.31:1 and 8.90:1 with cream ink. The lowest measured text ratio in the app tokens is **5.71:1**, and the lowest measured identifying control/graphic ratio is **3.51:1**. Wallpaper, field lines, chart grid and card separators are decorative. Visible words, labels and amounts convey the information in the illustrations and charts.

| Type or interaction | Spec |
| --- | --- |
| Amount | Inter 600, 44–94 px, 1.06 line height, −0.075 em tracking, lining tabular figures. ₹ and the separators remain readable at Indian grouping. |
| Headlines | Inter 600 with optical tightening. Noto Sans Devanagari 650 without negative tracking, line height 1.35 for page headings and 1.27 on the large landing heading. |
| Body and controls | Body 16 px and 1.5 line height; helper text 14 px. Interactive surfaces target at least 48 × 48 CSS px. |
| Focus and motion | 3 px outline outside the control. Price reveal 240 ms, sheets 220 ms and press response 200 ms, with motion removed on reduced-motion devices. |
| Font verification | Loaded all three embedded subset files offline. Shaped `मंडी शुल्क फ़सल क्षेत्र त्रुटि दृष्टि ज्ञात` at weight 650 and reviewed the proof image. HarfBuzz measured all ten tabular digits at 1,888 font units after normalising the local Inter Semibold subset’s 4 by three units. Actual browser wrapping and zoom remain in the capture and Build checklists. |

The Inter source came from a locally installed OFL distribution. The preview uses the lockfile-pinned Noto Sans Devanagari font and keeps OFL notices in the HTML. The production checkout’s current cold routes load Anek. [Current fonts and first-visit rules](../../../web/AGENTS.md)

## Byte budget

Source snippets below use gzip level 6 independently. Their compressed sizes overlap, so the first comparison gate uses the sum of the emitted responses instead. The self-contained approval HTML includes every state, both full review scripts and all embedded fonts. It measures **112,776 B gzip** and **215,649 B raw**.

| Element | Measured prototype or asset bytes | Cold Build treatment |
| --- | ---: | --- |
| Palette and glass values | 560 B gzip | +220 B after replacing theme tokens and startup styles |
| Paper furrows | 325 B gzip | +325 B, within the 2,048 B wallpaper allowance |
| Sun over Furrows mark and favicon source | 246 B and 327 B gzip | +230 B net allowance including replacement of the existing header mark and favicon |
| Other logo options and masters | 201–246 B per standalone mark, 281–327 B per favicon, 273–333 B for app and maskable icons, 1,692–3,019 B per outlined lockup | The app loads the selected mark and favicon. Install masters and the other identities are outside the foreground. |
| Hero, delta and side list renderer | 1,955 B gzip | +340 B for changes to the renderer and matching skeleton, reusing the result and rows |
| Surface, desktop, navigation and motion CSS | 3,613 B gzip for the whole v8 craft layer, 7,031 B total CSS without font data | +260 B net for mobile navigation, surface and motion changes. Desktop allocation below. |
| Existing glyphs | 827 B gzip for the prototype's full set | Reuse production glyphs in their existing chunks |
| Crop art | 222–251 B gzip per icon | +235 B allowance for the one first comparison crop. Keep the rest in the picker or crop-specific entries. |
| Empty and failed-download art | 275 B and 249 B gzip | Defer with the recovery views |
| First-visit selector and coverage markup | 1,464 B gzip | Replace the existing welcome. Desktop uses the desktop allowance below. |
| Field illustration | 395 B gzip | +400 B on entry |
| Compact desktop map | 647 B gzip | In the shared desktop allowance. Reuse comparison rows and zero tile requests. |
| Sheet container | 492 B gzip | Keep with trip and receipt code |
| Existing duplicate route/ETA, portrait-only rules and count-up | Retired during Build | Plan to recover at least 1,160 B. Measure the emitted replacement. |
| Active fonts | Review embeds Inter 400 at 10,508 B, Inter 600 at 10,924 B and variable Noto at 61,576 B | Proof subsets below replace the baseline’s active bytes. The whole review fonts are unnecessary for the initial comparison. |
| First-comparison data | Existing contract | +0 B. Keep six foreground data files and reuse the validated selection. |

### SVG crop and state inventory

These numbers include the inline SVG wrapper.

| SVG | gzip level 6 |
| --- | ---: |
| Soybean | 232 B |
| Wheat | 232 B |
| Onion | 242 B |
| Mustard | 251 B |
| Cotton | 241 B |
| Maize | 222 B |
| Empty-price field | 275 B |
| Incomplete download | 249 B |
| Landing furrows | 395 B |

### Projected totals on the recorded largest comparison

The offline font proof produced a **5,600 B** Inter Semibold subset for fixed English comparison labels and amounts. For Hindi it produced a **6,436 B** Noto Semibold subset for fixed Hindi labels and a **2,696 B** Inter amounts subset. All three are encoded WOFF files that loaded locally. Dynamic labels and body use the system stack initially. Scope the fonts to covered strings so place names can shape as a whole and missing glyphs cannot split a word across faces. Full review type is a separate decision after remeasuring the bundle.

| Budget line | English | Hindi |
| --- | ---: | ---: |
| Recorded cold first comparison | 141,467 B | 143,670 B |
| V8 mobile UI net allowance | +850 B | +850 B |
| Active fonts versus recorded baseline | −1,832 B | +416 B |
| **Projected phone cold comparison** | **140,485 B** | **144,936 B** |
| Desktop landing and compact map reserve | +2,400 B | +2,400 B |
| **Projected desktop cold comparison** | **142,885 B** | **147,336 B** |
| **Remaining to 150,000 B on desktop** | **7,115 B** | **2,664 B** |

The forecast depends on the measured replacement savings and the same replay data. Measure the complete build, including active fonts, with the existing typical/largest and dense stress fixtures. Keep the recorded 145,000 B phone target and hold a release that exceeds any ADR hard gate. [Recorded cold budget](../../../web/evidence/national-shell-budget/README.md) · [ADR 0011](../../adr/0011-nationwide-registry-and-bundle.md)

## Capture and verification

Run the DOM matrix with the existing locked dependencies.

```sh
node docs/design/v8/capture.mjs --check-dom
```

It checks 92 planned PNG cases and eight additional 1920 px desktop DOM cases, direct hash and live hash changes, language and dark/light paths, arithmetic and focus on the native sheet interface, omitted winner states, crop fallback, voice, map, alert threshold and history gaps. It also parses all 27 inline logo previews and SVG masters. The DOM harness emulates the dialog lifecycle and the media-query result. It does not measure actual geometry or browser focus trapping.

The maintainer can capture outside the sandbox using installed Chrome.

```sh
node docs/design/v8/capture.mjs
```

Set `CHROME_PATH` to the local Chrome executable. The [runner](capture.mjs) opens the file offline, takes one fixed viewport screenshot per case and checks PNG dimensions. It uses the exact `#daily-prices > summary` and `#daily-price-table` elements. The output is `screens/<screen>-<lang>-<theme>-<width>.png`. The phone view is 390 × 844 CSS px and desktop views are 1280 × 900 and 1440 × 900 CSS px, all at 2×. Tall screens show their first viewport. The renderer also checks visible target sizes, document overflow and inline logo bounds. PNG generation and those real Chrome checks are pending outside the sandbox.

| Capture viewport | Screen keys | Themes and languages | Count |
| --- | --- | --- | ---: |
| 390 px | `welcome`, `setup`, `today`, `stale`, `ranked`, `detail`, `trip`, `map`, `alerts`, `health`, `voice`, `offline`, `error`, `loading`, `empty`, `settings`, `lone`, `calculation`, `lot` | English and Hindi, light and dark | 76 |
| 1280 px and 1440 px | `welcome`, `today` | English and Hindi, light and dark | 16 |
| 1920 px | `welcome`, `today` | English and Hindi, light and dark | 8 DOM cases |

## Build sequence after approval

1. **Identity and foundation.** Replace the header and install identity in `Logo.tsx` and manifest files. Update the CSP-hashed startup, Settings and `styles.css`/`vivid.css` together so a new dark-mode phone still opens light. Add the theme, focus and surface tokens. Confirm keyboard focus stays visible on the sticky header and desktop and phone navigation.
2. **Entry and comparison.** Adapt `Onboarding.tsx`, `NationalFlow.tsx` and `NationalChoices.tsx` to the real catalogue, source and coverage summary. Keep state, district and crop selection and saved-entry restoration. Replace the hero and loading geometry in `Today.tsx`, `NationalToday.tsx` and `NationalDated.tsx`. Reuse the exact-lot and trip-engine values for counts, date, rank, baseline and bars. Hide bars for invalid comparisons. Use the existing price-status contract for stale, missing and gross-only cases.
3. **Supporting views.** Apply the styling in `BottomNav.tsx`, the receipt, trip editor, detail and history components, Voice, Alerts, Map and Health. Preserve focus restore for Close and Save, checked offline states, local input and permissions. Keep chart history, detailed health, other crop icons and desktop-only content on lazy paths. Use only validated comparison coordinates for real map previews and keep a list when they are missing.
4. **Gate and verify.** Measure the emitted assets and active fonts on the national audit. Verify 320/390/430 px, 1280/1440/1920 px, 200% zoom, Devanagari markets and labels, both palettes, keyboard and TalkBack, reduced motion, cold slow-network journeys and installed/offline paths. Record bytes, requests, failures and recovery before enabling v8. [National release gates](../../03-nationwide-plan.md) · [Current browser and worker contract](../../../web/AGENTS.md)
