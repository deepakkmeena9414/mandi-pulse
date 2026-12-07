# Mandi Pulse · Premium v7 design

**Owner approval draft · 7 December 2026**

Open [the offline prototype](prototype.html) for the first visit or [the sample comparison](prototype.html#screen=today&lang=hi&theme=light) for Today. The language control switches between Hindi and English. Settings has Light, Dark and Match phone, plus shortcuts to the dated, loading and recovery states. The [logo sheet](logo/sheet.html) shows the wordmarks and icon sizes.

## Design decisions

- The heading, price date, mandi and estimated in-hand amount answer the farmer’s question together. The fresh sample shows Badnagar Mandi at **₹91,592 for 20 quintals**, **₹2,120 more than Ujjain Mandi**, the nearest covered mandi. The old view opens with “Older mandi prices” and shows 30 November 2026 before the amount. Saved offline prices keep that same date and also show when the data was captured.
- Warm paper and faint field furrows frame opaque cards. Green identifies the single leading estimate in a fresh comparable set. Amber flags dated prices and red flags errors. Each has a matching text label or icon. The laptop view puts nearby mandis beside the answer and keeps the same reading order on a phone.
- “How we worked it out” opens the itemised sale value, round-trip freight, percentage fee on the sale, and estimate for the load and per quintal. The same page explains the crop, variety and source grade. Distances name the district-centre origin. Hindi uses everyday words such as “हाथ में”, “भाड़ा” and “फेरे का खर्च”. The trip editor explains that a quintal is 100 kg.
- First visit asks for language, then state, district and crop. The prototype has one fictional selection and a fixed **7 December 2026** review clock in IST. All prices, distances, costs, history and capture events are marked as examples. Trip settings update the example locally for the current tab. The voice preview uses a preset phrase, the map is an illustrated schematic and alerts preview a message before any delivery exists.
- The prototype calls the leading amount an estimate. With one quote it gives the price and the estimate with the same neutral treatment, and explains why a comparison needs another matching quote. The build also needs the unconfirmed-lot, missing nearest quote, mixed-date, unknown fee, unknown distance, gross-only and no-coverage cases. Trip advice and route timing require the plan’s field evidence and arrival checks. [Nationwide plan](../../03-nationwide-plan.md)

## Before and after

| Issue at 390 px | V7 decision |
| --- | --- |
| Dark-mode phone opens dark, with a heavy green card and a yellow microphone | Open on warm light paper with faint furrows and white cards. Dark and Match phone are saved choices. A labelled Speak button sits with the main navigation. |
| “Today’s prices are in” sits beside a 30 November quote | Use one dated state for the heading and the price strip. Write “Older mandi prices” above the dated estimate. Show capture time separately. |
| FAQ, lot confirmation, example gain, travel minutes, chips and underlined links compete for attention | Lead with the mandi, the estimated in-hand total, the load and one comparison sentence. Give the calculation and trip editor two visible actions. Put FAQ, raw lot labels, the exact calculation and distance method one action away. Show a distance from a named origin and omit ETA where the route is unverified. |
| The generic tile and pulse line have little character | Draw a seed over a price step with a single ink. Use the free-standing mark in the header and the filled icon for browser and installed surfaces. |
| Desktop looks like a centred phone | At 880 CSS px, keep the comparison and ranked shortlist side by side. At 1280 px, use a 1,184 px content area with 48 px side gutters. Keep the same estimate, date and list on smaller screens. |

## Logo

The seed represents the farmer’s crop. The rising step shows how the mandi choice can change the money in hand. The two solid shapes have a small silhouette that holds at favicon size and in one ink.

The [asset directory](logo/) includes the standalone mark, Latin and Devanagari lockups, black mono, 16 px favicon and 192/512 px app icon masters. The lockups use live script text with system fallbacks for review, so a typeface change can be checked before outlining them for formal distribution. The full-bleed maskable source scales the mark to 88% around its midpoint. Its bounding box lies within **17.43 of 48 units** from the centre, inside the **19.20-unit** safe radius. The logo sheet shows the unmasked icon, safe circle and a circular crop.

## Type, space and motion

| Token | Prototype sizing | Build choice |
| --- | --- | --- |
| Main in-hand amount | 40–76 px, 1.08 line height, weight 770, tabular numerals | Inter subset for Latin and numbers, with Indian digit grouping and ₹ |
| Mandi heading | 26–34 px, 1.17 Latin and 1.34 Devanagari | Inter and Noto Sans Devanagari |
| View heading | 28–42 px, with room for two Hindi lines | Inter and Noto Sans Devanagari |
| Labels and body | 16 px / 24 px, weight 400 or 660 | Use the active language face and legible fallbacks |
| List title and metadata | 18 px row header. 14 px / 21 px for date detail, provenance and units | Keep the main quote date at 16 px. Use metadata for secondary context |
| Space and targets | 8 px grid, 16 px phone gutters, 24 px panels and 12 px control radius. 48 px minimum targets | Keep spacing and font sizing responsive through 320 px and enlarged text |
| Motion | 180 ms entry and press feedback. The price appears at its final value. | Use immediate changes with reduced motion. Keep skeletons static |

The prototype uses local system fonts. This checkout pins Anek and Noto Sans Devanagari. Inter has no shipped asset here, and the existing Noto fallback is **40,176 encoded bytes** in the default production build. The Build needs licensed subsets and a fresh transfer measurement before activating the proposed faces on Today. [Current font rules](../../../web/AGENTS.md)

## Colour tokens

The wallpaper stroke is the darkest canvas pixel tested in light and the lightest tested in dark. Gradients and shadows sit outside text-bearing surfaces. Focus uses a 3 px ring with a 3 px gap, so the relevant adjacent colour is the outline’s surrounding surface.

| Token | Light | Dark | Role |
| --- | --- | --- | --- |
| Canvas | `#F7F5ED` | `#171D19` | Background |
| Furrow | `#EAE8DB` | `#202920` | Wallpaper stroke |
| Paper | `#FFFDF8` | `#222B24` | Opaque card and control surface |
| Soft | `#EEEEE4` | `#303A31` | Selected, hover, chart and neutral status surfaces |
| Ink | `#1B2820` | `#F3F1E6` | Text and icons |
| Muted | `#4C5B51` | `#C0CBBE` | Secondary text and inactive navigation |
| Outline | `#6B786C` | `#9EAE9F` | Control boundary, chart hatching and selected underline |
| Divider | `#DEDFD2` | `#424D42` | Decorative separation |
| Best ink / fill | `#19543D` / `#E3EEE2` | `#BCE5C5` / `#2C4233` | Leading estimate and green comparison inset |
| Old ink / fill | `#72440C` / `#FAECD2` | `#FFD599` / `#433521` | Old-price headline and date strip |
| Error ink / fill | `#8F332D` / `#F9E7E2` | `#FFBEB5` / `#482D2A` | Error notice and invalid field edge |
| Action fill / text | `#243C30` / `#FFFDF8` | `#E3EADB` / `#1B2820` | Primary button and native selection accent |
| Focus | `#355A80` | `#B6D9FF` | Keyboard ring |

### Measured contrast

Ratios use WCAG relative sRGB luminance, rounded here to two decimals. Within each row, numbers follow the listed background order. Normal text requires at least 4.5:1. Large text, meaningful graphics and identifying control boundaries require at least 3:1.

| Foreground or control | Backgrounds in order | Light ratios | Dark ratios |
| --- | --- | --- | --- |
| Ink, labels, active navigation, chart line and map origin | Canvas, furrow, paper, soft | 14.03, 12.45, 15.07, 13.12 | 15.12, 13.25, 12.88, 10.44 |
| Muted, helper text, inactive links and chart labels | Canvas, furrow, paper, soft | 6.58, 5.84, 7.07, 6.15 | 10.22, 8.95, 8.71, 7.06 |
| Best ink and inline mark | Canvas, furrow, paper, soft, best fill | 8.09, 7.18, 8.69, 7.57, 7.40 | 12.36, 10.83, 10.53, 8.54, 7.83 |
| Old label and clock | Canvas, furrow, old fill | 7.55, 6.70, 7.06 | 12.42, 10.88, 8.61 |
| Error text or field edge | Error fill, paper | 6.55, 7.71 | 7.89, 9.23 |
| Primary label, icon and hover inset | Action fill | 11.71 | 12.44 |
| Primary fill and radio accent boundary | Canvas, furrow, paper, soft | 10.91, 9.67, 11.71, 10.20 | 13.91, 12.19, 11.85, 9.61 |
| Outline, fields, secondary buttons, selection and chart hatching | Canvas, furrow, paper, soft, best fill | 4.25, 3.77, 4.56, 3.97, 3.89 | 7.35, 6.44, 6.26, 5.07, 4.66 |
| Focus | Canvas, furrow, paper, soft, best fill, old fill, error fill | 6.58, 5.83, 7.06, 6.15, 6.01, 6.15, 6.00 | 11.71, 10.26, 9.98, 8.09, 7.42, 8.11, 8.52 |
| Logo variants | Cream on green, black on cream, white on dark paper | 8.69, 20.66, 14.59 | Same fixed swatches |

Visible numbers, labels and selectable rows duplicate the map schematic. The history chart includes both a patterned band and a day-by-day table with gaps labelled. Decorative dividers, contours, map guides and chart grid lines carry no information on their own. These are palette measurements. Native control rendering, target dimensions, focus visibility and screen-reader behaviour still need browser and handset checks.

## Byte budget

Measured prototype bytes are UTF-8 source slices compressed independently using gzip level 6. The slices overlap and share compressed strings in a real bundle. Production change allowances in the last column are **net changes from recorded Build evidence**, with the active assets measured again after conversion to React.

| Element | Measured in prototype | First-comparison Build allowance |
| --- | ---: | --- |
| Wallpaper CSS and inline vector | 325 B gzip | +325 B, within the 2,048 B asset limit |
| Inline mark and browser favicon SVG | 163 B and 313 B gzip | +200 B combined, including replacement of the 283 B baseline favicon |
| App icon and lockup masters | 312–386 B gzip each | 0 B foreground. Manifest icons are installed separately. |
| Palette tokens, focus, theme preference and startup | 415 B gzip for palette tokens | +100 B net after replacing the current tokens and system-dark startup |
| Desktop track and spacing | 367 B gzip | +375 B for CSS, sharing the same ranked rows across widths |
| Icons and navigation | 827 B gzip for all glyphs | 0 B net. Reuse the existing icon set and replace the voice treatment. |
| Today, ranked preview, dates and sample panels | 1,761 B gzip for the markup slice. 4,207 B for the entire prototype stylesheet, including preceding rows. | +250 B for residual layout and state styles. Reuse existing result fields and compare code. |
| Removed hero pattern, count-up and route/ETA motion | Existing files and branches replaced during Build | −500 B minimum, confirmed with gzip level 6 on emitted chunks |
| Welcome, crop details and calculation | 1,399 B gzip renderer slice | 0 B net in foreground. Replace the current welcome, keep the receipt and lot UI lazy. |
| Detail + history, trip editor, map | 1,972 B, 974 B, 1,050 B gzip | 0 B foreground. On-demand code and data, with cached table/list fallback. |
| Alerts, public health, voice | 568 B, 437 B, 470 B gzip | 0 B additional foreground. Keep the existing compact health file and open detail on demand. |
| Loading, empty, error and settings markup | 933 B gzip | Use existing state slots. Net state CSS is counted with Today. |
| English and Hindi copy | 2,659 B and 3,422 B gzip across all prototype screens | 0 B net. Keep the active locale’s comparison copy and defer other strings. |
| Active font files | 0 B | EN ≤9,500 B total, +2,068 B max. HI ≤9,296 B total, +580 B max. Count encoded WOFF2 bytes. |
| First comparison data | Inline synthetic fixture | +0 B from design. Keep the measured six data requests and existing contracts. |
| Whole approval HTML | **21,512 B gzip**, 72,138 B raw | Design artifact. The deployed comparison uses the component and asset budgets above. |

The shared net allowance is **+750 B**. On the recorded largest comparison, the projected cap is **144,285 B in English** (141,467 + 750 + 2,068) and **145,000 B in Hindi** (143,670 + 750 + 580). That leaves 5,715 B and 5,000 B respectively to the **150,000 B** hard gate on that replay. The target also retains the ADR’s limits of six data requests and twenty total foreground requests, with install traffic reported separately. Hold promotion if emitted v7 assets or larger replay data break a gate. [Recorded baseline and reproduction](../../../web/evidence/national-shell-budget/README.md) · [ADR 0011](../../adr/0011-nationwide-registry-and-bundle.md)

## Approval capture matrix

Each phone row plans three PNGs with CSS width 390 px. The filename pattern is `<screen>-hi-light-390.png`, `<screen>-en-light-390.png`, `<screen>-hi-dark-390.png`. Desktop Today adds `today-hi-light-1280.png` and `today-en-light-1280.png`. The renderer uses a 2× device scale and captures full content.

| Screen | Screen key | Light Hindi preview |
| --- | --- | --- |
| Welcome and language | `welcome` | [Welcome](prototype.html#screen=welcome&lang=hi&theme=light) |
| Place and crop | `setup` | [Setup](prototype.html#screen=setup&lang=hi&theme=light) |
| Today and desktop Today | `today` | [Today](prototype.html#screen=today&lang=hi&theme=light) |
| Old quotes | `stale` | [Older prices](prototype.html#screen=stale&lang=hi&theme=light) |
| Ranking | `ranked` | [Nearby mandis](prototype.html#screen=ranked&lang=hi&theme=light) |
| Mandi and history | `detail` | [Mandi detail](prototype.html#screen=detail&lang=hi&theme=light) |
| Trip editor | `trip` | [Trip costs](prototype.html#screen=trip&lang=hi&theme=light) |
| Map | `map` | [Map](prototype.html#screen=map&lang=hi&theme=light) |
| Alerts | `alerts` | [Alert preview](prototype.html#screen=alerts&lang=hi&theme=light) |
| Data health | `health` | [Data health](prototype.html#screen=health&lang=hi&theme=light) |
| Voice | `voice` | [Voice preview](prototype.html#screen=voice&lang=hi&theme=light) |
| Offline | `offline` | [Saved prices](prototype.html#screen=offline&lang=hi&theme=light) |
| Error | `error` | [Retry](prototype.html#screen=error&lang=hi&theme=light) |
| Loading | `loading` | [Loading](prototype.html#screen=loading&lang=hi&theme=light) |
| Empty | `empty` | [No comparable quote](prototype.html#screen=empty&lang=hi&theme=light) |
| Appearance | `settings` | [Settings](prototype.html#screen=settings&lang=hi&theme=light) |
| Lone quote | `lone` | [One quote](prototype.html#screen=lone&lang=hi&theme=light) |
| Cost receipt | `calculation` | [Calculation](prototype.html#screen=calculation&lang=hi&theme=light) |
| Exact lot | `lot` | [Crop details](prototype.html#screen=lot&lang=hi&theme=light) |

**Capture status.** The 59 PNGs are pending. Google Chrome 158 at `CHROME_PATH` aborted before rendering even a minimal headless page. The macOS crash trace reached `TransformProcessType` and `RegisterApplication`. Default Playwright launch and the existing repository’s single-process settings both failed. An alternate desktop inspection was unavailable because Chrome computer-use access was denied. The runner stays in the design folder and uses the locked Playwright dependency, local files, offline mode and a blocked HTTP(S) route. [Capture script](capture.mjs) · [Screenshot directory](screens/)

```sh
node docs/design/v7/capture.mjs
```

The default and national app builds passed. A local jsdom smoke rendered 76 combinations across 19 screens, two languages and two themes. It exercised first entry, sample freight and fee calculations, an edit and cancelled reset, the old and lone-quote variants, chart gaps, a map pin, voice confirmation and alert thresholds. SVG previews of both lockups and the regular icon also rendered locally. PNG dimensions and sizes, Chrome layout, keyboard geometry, and TalkBack remain unverified.

## Build plan after owner approval

1. **Foundation and welcome.** Replace colour and type tokens in `styles.css` and `vivid.css`. Update `Logo.tsx`, the manifest assets, `SettingsScreen.tsx`, `settings.ts`, `App.tsx` and the CSP-hashed startup in `web/index.html` together. Default stored preferences without an explicit theme to Light. Preserve explicit Dark and Light and offer Match phone from Settings. Verify start-up paint on a dark phone. Adjust `Onboarding.tsx`, `NationalFlow.tsx`, `NationalChoices.tsx` and welcome strings using the real state, district and crop pickers, GPS consent and manual fallback. Keep Health reachable before setup.
2. **First comparison.** Bring the same presence and freshness checks into `Today.tsx`, `NationalToday.tsx` and `NationalDated.tsx` against the validated data. Replace the existing hero, count-up and ETA with the date strip, final amount and named baseline. Use the existing exact-decimal comparison and validated coverage data. Keep quote and capture dates separate. Add the desktop grid without fetching a separate sidebar. Fold in `BottomNav.tsx`, the native voice entry and active-locale comparison strings.
3. **Details and status.** Restyle `Receipt.tsx`, `TripEditor.tsx`, `NationalTrip.tsx`, `MandiDetail.tsx`, `NationalMandi.tsx` and `HistoryChart.tsx` behind their current lazy boundaries. Keep raw lot labels, fee base, distance source, live calculation and saved-date behaviour. Apply the same tokens to `MarketMap.tsx`, `Alerts.tsx`, `VoiceOverlay.tsx`, `Health.tsx`, `NationalHealth.tsx`, `GrossPrices.tsx`, and retry and update notices. Check optional permission denial, focus restoration, colour-independent status and labelled no-coverage states. Keep Telegram at preview scope for launch.
4. **Measure and release.** Pin and shape the active font subsets with a native system fallback for unshipped glyphs. Measure the exact emitted chunks after each step using the frozen typical/largest replay and a dense national stress case. If fonts exceed their envelope, recover the measured overage from duplicated shell styles or copy and rerun the transfer gate before enabling those fonts. Keep the service worker install after useful paint, defer history and geography, and check both locales in cold and installed runs. Run 320/390/430 px and desktop, English/Hindi and both themes, zoom, keyboard/TalkBack, sunlight, stale/empty/offline/invalid releases and slow-3G. Record actual transfer, timing, and focus/target checks before asking for release sign-off. [Design system](../../design-system.md) · [National release gates](../../03-nationwide-plan.md)
