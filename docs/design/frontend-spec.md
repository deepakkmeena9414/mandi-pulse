# Mandi Pulse · Frontend Handoff Spec

**Version:** 1.0 · 30 Nov 2026
**Repo:** https://github.com/deepakkmeena9414/mandi-pulse (the app lives in `web/`)
**Design files:** `design_v3/` (light system, language/detail/alert screens), `design_v4/` (Today with hisaab, voice, map, night), `design_v5/prototype.html` (motion reference)

> **Contest note (read first).** Mandi Pulse is a solo entry in the GfG × OpenAI "Build with Codex" challenge. The rules require individual work, built with OpenAI Codex, with evidence. This spec is meant for **design review** and as the **input brief for Codex**. Code written by another person cannot be submitted as part of this entry.

---

## 1. Product in one line

**"Aaj kis mandi mein bechein?"** For a farmer's crop and location, Mandi Pulse shows which nearby mandi (APMC market) gives the highest **net price after transport** today, how much more that earns **per quintal and per trip** than the nearest mandi, and exactly how that number is calculated.

| | |
|---|---|
| Primary user | Small and medium farmers on low-end Android phones, often outdoors in bright sun, on 2G–4G, Hindi- or Punjabi-first, with mixed literacy |
| Secondary user | FPO staff and extension workers who explain the numbers to many farmers |
| Core promise | The answer on the first screen, with the calculation one tap away |
| Data | Government Agmarknet daily prices (data.gov.in), refreshed twice daily by GitHub Actions and published as static JSON |
| Cost to run | ₹0. Static PWA on GitHub Pages. **No runtime LLM, no paid API, no login, no analytics** |

## 2. Non-negotiable constraints

| Area | Requirement |
|---|---|
| Platform | Installable PWA (Vite + React + TypeScript strict + Tailwind) under base path `/mandi-pulse/` |
| Devices | Android 8+ Chrome, 320–430 px width first; desktop is a centred phone layout |
| Languages | Hindi and English everywhere (UI, errors, units). Punjabi is a stretch goal. Every string comes from i18n files; nothing is hard-coded |
| Readability | Light theme by default (sunlight). WCAG 2.1 AA contrast. 48 px minimum tap targets. Body text ≥ 15 px, key numbers ≥ 40 px. An **A+** control scales text 115%/130% |
| Offline | The last complete data bundle and the shell work offline. Show the saved date. Never mix files from two releases |
| Performance | First route ≤ 150 KB gzip (JS + CSS + data + active fonts). Lighthouse mobile ≥ 95 on Performance, Accessibility and Best Practices |
| Privacy | Preferences stay on the device (localStorage). GPS is used once to pick a district, then discarded. No trackers |
| Money | Calculations use exact decimals (`big.js`). Round only for display: ₹/q to whole rupees when ≥ ₹100 (paise when < ₹100), ₹/trip to whole rupees, Indian grouping (₹1,23,456) |

## 3. Information architecture

Bottom navigation with 5 slots. The centre slot is a raised voice button.

| Tab | Hindi | English | Route |
|---|---|---|---|
| Today | आज | Today | `#/` |
| Map | नक्शा | Map | `#/map` |
| Voice (raised centre) | बोलें | Speak | overlay |
| Alerts | अलर्ट | Alerts | `#/alerts` |
| Data health | डेटा | Data | `#/health` (opens directly without onboarding) |

Other routes: `#/onboarding` (first run), `#/mandi/{marketId}` (detail sheet), `#/settings`.

## 4. Screens

Each screen lists its purpose, layout top to bottom, copy (Hindi / English), interactions, and states.

### 4.1 Onboarding · first run only (3 steps, no login)

**Step 1, Language.** Title: "अपनी भाषा चुनें / Choose your language". Show a 2-column grid of language tiles, each name written in its own script with the English name underneath: हिन्दी, English, ਪੰਜਾਬੀ, मराठी, ગુજરાતી, বাংলা, தமிழ், తెలుగు, ಕನ್ನಡ, മലയാളം. Languages not yet supported show "जल्द आ रहा है / Coming soon" and are disabled. The selected tile shows a green border, a tint and a check. Footer: primary button "आगे बढ़ें / Continue" and trust line "सरकारी भाव · कोई साइन-अप नहीं · मुफ़्त / Govt. prices · No sign-up · Free".

**Step 2, Crop.** Title: "आज क्या बेच रहे हैं? / What are you selling today?". Search field "15 फ़सलें खोजें / Search 15 crops", then a 3-column grid of crop tiles with a custom line icon, the name in the chosen language, and the other language small. Crops come from `catalogue.json`. Empty search shows "कोई फ़सल नहीं मिली · साफ़ करें / No crop found · Clear".

**Step 3, Location.** Title: "आप कहाँ से चलेंगे? / Where are you starting from?". Primary button "मेरी लोकेशन लें / Use my location". Helper text: "लोकेशन सिर्फ़ ज़िला चुनने के लिए, फ़ोन पर ही रहती है / Used only to pick your district, stays on this phone". Below it, a searchable district list grouped by state. If GPS is denied, times out, is outside coverage, or the fix is uncertain near a boundary, open the list and say why.

### 4.2 Today (home) · answer first

1. **Header** (green band with a subtle jaali pattern, safe-area aware): logo, then "Mandi Pulse / आज का सही भाव", then **A+** and language buttons. Greeting (text only, no emoji): "नमस्ते / Namaste" plus the date, e.g. "सोमवार, 30 नवंबर · आज के मंडी भाव आ गए". Context chips: district (pin icon), crop · load (e.g. "मूली · 20 क्विंटल"). Tapping a chip opens the change sheet.
2. **Answer card** (white, 2 px green border, elevated):
   - Badge: "★ आज यहाँ बेचें / Sell here today"
   - Mandi name, ~34 px bold: "कलानौर मंडी / Kalanaur"
   - **Route strip:** You ● – – – "30 km · ~50 मिनट" – – – ● Mandi (time = km ÷ 36 km/h, rounded; label it "लगभग / approx.")
   - **Gain box** (green tint): "+₹9,200" at 40–58 px with a **count-up animation**, plus "इस फेरे में ज़्यादा · पास की मंडी से / more this trip · vs nearest mandi"
   - **Lot confirmation row:** "माल: **मूली · ग्रेड A** · यही है? / Your lot: **Radish · Grade A** · correct?" with buttons [हाँ / Yes] and [बदलें / Change]. **Before confirmation**, the card is an assumption: no ★ badge glow, no "exceeds threshold" text, and no alert eligibility. After confirmation, the button becomes "✓ पक्का / ✓ Confirmed".
   - Source line: clock icon "सरकारी भाव (Agmarknet) · 29 नवं, रात 9:00"
3. **पूरा हिसाब / Full calculation** card (receipt style, collapsible, open by default on first visit):

| Row | Hindi | Value |
|---|---|---|
| Mandi price | कलानौर मंडी भाव | ₹1,700 /q |
| Freight | भाड़ा (ट्रैक्टर, 30 km आना-जाना) | − ₹60 /q (red) |
| Fee | मंडी शुल्क | − ₹0 |
| Total | 20 क्विंटल पर हाथ में / In hand for 20 q | **₹32,800** (green) |

   Below the table, a two-column comparison: Kalanaur ₹32,800 (highlighted) vs Tanda Urmur (10 km) ₹23,600.
4. **Trip row:** truck icon "20 क्विंटल · ट्रैक्टर-ट्रॉली · ₹20/km भाड़ा मानकर" with a [बदलें / Change] button that opens the Trip sheet.
5. **Nearby mandis / पास की मंडियाँ** ("भाड़ा घटाकर / after freight"): up to 5 rows. Each row shows a rank badge (#1 green), the mandi name, km, a relative gain bar (animated width), net ₹/q, and gain ₹/trip (green), or "आधार / baseline" for the nearest. Never pad to 5. Tapping a row opens Mandi detail.

**States:** skeleton (same layout); one quote only shows a quote card; missing costs show gross prices plus "भाड़ा डालें / Add freight"; missing baseline shows "फ़ायदा पता नहीं: पास की मंडी (टांडा) का आज भाव नहीं / Gain unknown: no quote today at the nearest mandi (Tanda)"; zero matches offers changing lot, crop or district; stale data shows an amber chip "कल का भाव / Yesterday's price" and links to Health; offline shows a blue banner "नेटवर्क कमज़ोर है · सेव किए भाव (कल 5:15 PM) / Weak network · showing saved prices (yesterday 5:15 PM)".

### 4.3 Trip settings sheet
Vehicle segmented control: ट्रैक्टर-ट्रॉली / पिकअप / ट्रक (Tractor-trolley / Pickup / Truck), each with an editable ₹/km rate. Load in quintals (numeric keyboard, unit shown). Per-mandi one-way km and fee %, each with a source label and reset. Buttons: [सेव करें / Save] and [रद्द करें / Cancel]. Inline errors at the field, e.g. "0 से 100 के बीच / Between 0 and 100". When a field inside a collapsed section is invalid, the footer summary names it and a tap focuses it.

### 4.4 Mandi detail (bottom sheet, spring in)
Name "कलानौर मंडी", then "Kalanaur APMC · गुरदासपुर, पंजाब". Chips: "● आज भाव आया / Reported today", the lot. Modal price ₹1,700 at 44–52 px "/ क्विंटल", min/max labels with a range rail and a modal knob. **30-day chart** (30D/7D toggle): min–max ribbon, modal line, gaps break the line, holidays are labelled "छुट्टी", and the line **draws in** on open. "दिनवार भाव देखें / View daily prices" opens the table. **7-day outlook** card: "अभी नहीं · 14 दिन के भाव के बाद / Not yet · after 14 days of prices", or when the gate passes: "शायद ऊपर / नीचे / स्थिर (likely up / down / flat)" with the dates and sample counts. Buttons: [रास्ता देखें / Directions] (opens a maps intent) and [अलर्ट लगाएँ / Set alert].

### 4.5 Voice · "बोलकर पूछें / Ask by voice"
Full-screen overlay (green or near-black). Status "सुन रहे हैं · हिन्दी / Listening · Hindi". The transcript types in live with crop and place words highlighted in haldi: "आज **मूली** कहाँ **बेचूँ**?". A breathing orb with 3 rings, and a live waveform (11 bars). Suggestion chips: "मूली कहाँ बेचूँ?", "कलानौर का भाव", "अलर्ट लगाओ". The answer card slides up: "आज मूली **कलानौर** में बेचें। टांडा से **₹9,200 ज़्यादा**।" Use the browser Web Speech API (`hi-IN`/`en-IN`), with an explicit mic tap, transcript confirmation, and a fallback to the crop picker when unsupported or denied. **No paid speech API.**

### 4.6 Map · "नक्शा"
Search bar "मंडी या ज़िला खोजें / Search mandi or district" and a locate button. Filter chips: crop, "30 km तक / within 30 km", "भाड़ा घटाकर / after freight". OpenStreetMap tiles (free) with the user dot (pulsing, neel), 15/30 km dashed rings, and price pins "कलानौर · ₹1,640" (best pin green with a ★). Pins **drop in** with a stagger. A bottom sheet lists the same ranking. On 2G or tile failure, fall back to the list only.

### 4.7 Price alerts · "भाव अलर्ट"
Toggle "जब फ़ायदा हो, तभी बताएँ / Notify only when it pays", schedule "सुबह 8 बजे, दिन में एक बार". Threshold slider (₹500–₹5,000, default **₹1,000 per trip**). Channel: Telegram (MVP), WhatsApp (shown as "जल्द / soon"). Message preview bubble: "मंडी पल्स: आज कलानौर में मूली बेचें: टांडा उड़मुड़ से ₹9,200 ज़्यादा (20 क्विंटल, भाड़ा घटाकर)। सरकारी भाव · 29 नवं · बदलें / बंद करें". Primary button "अलर्ट चालू करें / Turn on alerts". Requires a confirmed lot and trip profile.

### 4.8 Data health · "डेटा"
Opens by direct link. Status ring (rows received %), "आख़िरी कैप्चर: पूरा / Last capture: Complete", "29 नवं · रात 9:00 IST · 7,995 में 7,995 rows", "अगला: 30 नवं, सुबह 7:15". KPI tiles: mandis reporting (609), rows quarantined (28), pilot states (3), crops (15). A timeline of attempts (ok green / low amber / scheduled dashed). Coverage by state and crop. Missing dates. Every freshness chip in the app links here.

### 4.9 Night mode
Automatic by system setting, or a manual toggle. Same layout, dark tokens (section 5.1). Greeting "शुभ यात्रा / Safe journey" between 3 and 5 AM.

## 5. Design system

### 5.1 Colour tokens

| Token | Light | Night | Use |
|---|---|---|---|
| `--paper` | #F7F4EC (Khadi) | #0D1611 | App background |
| `--card` | #FFFFFF | #14211A | Cards and sheets |
| `--ink` | #13201A | #EEF5F0 | Primary text |
| `--ink-2` | #3B4A41 | #C7D6CD | Secondary text |
| `--muted` | #66756C | #8FA397 | Captions |
| `--line` | #E6E1D4 | #24352B | Hairlines |
| `--green` | #0B7A43 (Krishi) | #22A862 | Primary, best, gain |
| `--green-50` | #E7F4EC | #103222 | Gain box tint |
| `--haldi` | #F2A516 | #F2A516 | Voice, highlights, ★ |
| `--haldi-50` | #FDF3DC | #3A2A0A | Badge background |
| `--neel` | #2E3F9E | #AAB6FF | Info, user location, offline |
| `--loss` | #B4401A | #F59E6B | Deductions, losses |

*Vividness:* the owner wants a richer, more saturated "AMOLED-like" punch. Final accent saturation is pending sign-off. Keep every token as a CSS variable so it can be tuned in one place.

### 5.2 Typography
**Anek Devanagari** (Ek Type, OFL) for Devanagari and Latin, with Noto Sans fallback for other scripts. Tabular numerals for all money.

| Style | Size / line / weight |
|---|---|
| Display number (gain) | 40–58 / 0.95 / 800 |
| Mandi name | 34 / 1.1 / 800 |
| H2 | 20 / 1.25 / 700 |
| Body | 16 / 1.45 / 500 |
| Caption | 13 / 1.35 / 600 |

### 5.3 Spacing, radius, elevation
8-pt grid (4 for tight spacing). Screen padding 16. Radii: chips 999, buttons 13–16, cards 22, answer card 24–30, sheets 34 (top). Card shadow `0 8px 24px rgba(60,50,20,.06)`. Answer card shadow `0 12px 30px rgba(11,122,67,.16)`.

### 5.4 Motion (all respect `prefers-reduced-motion`)

| Element | Motion | Duration / easing |
|---|---|---|
| Splash logo | Arch stroke draws, then the pulse draws, then the dot pops | 1.0 s + 0.9 s, `cubic-bezier(.2,.8,.2,1)` |
| Screen entry | Fade + 14 px rise, staggered 60 ms | 700 ms, same ease |
| Gain number | Count-up from 0 with ease-out-quart | 1.3 s |
| Route strip | Dashed line fills, truck dot travels | 2.4 s after 1.4 s delay |
| Gain bars | Width from 0 | 1.2 s |
| Live dot | Ring ping | 1.8 s loop |
| Hisaab accordion | `grid-template-rows` 0fr→1fr, chevron rotates | 500 ms |
| Detail sheet | Slide up with spring overshoot; chart line draws | 600 ms `cubic-bezier(.34,1.56,.64,1)`; 1.4 s |
| Voice orb | 3 rings breathe; waveform bars | 2.4 s loop; 1 s loop |
| Map pins | Drop + spring, staggered 150 ms | 700 ms |
| Press feedback | Scale 0.94–0.98 | 180 ms |

### 5.5 Icons and logo
Custom 24 px line icons, 1.9–2 px stroke, rounded caps. **No emoji in the UI.** Logo "Mandi Arch" (mandi gateway plus a haldi price pulse ending higher). SVG source is in `design_v3/logo.html`. Use it on a green tile (app icon, splash) or as the green line mark on white. Minimum size 16 px. Do not use GfG or OpenAI logos inside the app. Credit goes in About/README as text: "Built with OpenAI Codex · GfG × OpenAI Build with Codex Challenge".

## 6. Data and calculations

### 6.1 Published JSON v1 (static, under the site base)
Load `data/v1/latest.json` first, then resolve every shard under `data/v1/r/{releaseId}/`. Never mix releases.

| File | Key fields |
|---|---|
| `latest.json` | releaseId, arrivalDate, fetchedAt, sourceUpdatedAt, configRevision, cataloguePath |
| `catalogue.json` | states, crops (names hi/en/pa, stateIds), districts (anchor [lon,lat], neighbourIds), vehicles (ratePerVehicleKm, source, asOf) |
| `markets/{stateId}.json` | markets[{id, sourceTuple, names, cropIds, gate, feePct, feeSource}] |
| `routes/{districtId}.json` | routes[{marketId, oneWayKm, method: road / estimated / unknown, asOf}] |
| `quotes/{stateId}/{cropId}.json` | quotes[{marketId, variety, grade, min, modal, max, flags}] |
| `history/{stateId}/{cropId}/{marketId}.json` | series[{variety, grade, days:[{date, min, modal, max}]}] (30 days, gaps allowed) |
| `health.json` | attemptedAt, status (ok / empty / partial / failed), expectedRows, receivedRows, lastComplete, nextAttemptAt, quality, coverage, missingDates |

### 6.2 Net-price formula
For each mandi: M = modal ₹/q, d = one-way km, R = ₹ per vehicle-km, Q = load in quintals, f = fee %.
- Transport ₹/q = 2 × d × R ÷ Q
- Fee ₹/q = M × f ÷ 100
- **Net ₹/q = M − transport − fee**
- Gain ₹/q = net − net(nearest covered mandi); Gain ₹/trip = Q × gain ₹/q
- Rank by unrounded net (descending), then shorter distance, then stable ID
- Validation: d ≥ 0, Q > 0, R ≥ 0, 0 ≤ f ≤ 100. Unknown is different from 0.
- Test fixture: modals ₹1,200 (10 km) and ₹1,700 (30 km), ₹20/km, 10 q, fee 0 → nets ₹1,160 and ₹1,580 → gain **₹4,200 per trip**.

### 6.3 Preferences stored on the device
language, theme, textScale, districtId, cropId, lot {variety, grade, confirmed}, vehicle, rate, load, per-mandi km/fee overrides, alert threshold.

## 7. Copy deck (core strings)

| Key | हिन्दी | English |
|---|---|---|
| app.tagline | आज का सही भाव | Today's best price |
| today.sellHere | आज यहाँ बेचें | Sell here today |
| today.moreThisTrip | इस फेरे में ज़्यादा | more this trip |
| today.vsNearest | पास की मंडी से | vs nearest mandi |
| today.lotConfirm | माल: {crop} · {grade} · यही है? | Your lot: {crop} · {grade} · correct? |
| today.yes / change | हाँ / बदलें | Yes / Change |
| hisaab.title | पूरा हिसाब | Full calculation |
| hisaab.inHand | {q} क्विंटल पर हाथ में | In hand for {q} q |
| list.title | पास की मंडियाँ | Nearby mandis |
| list.afterFreight | भाड़ा घटाकर | after freight |
| list.baseline | आधार | baseline |
| source | सरकारी भाव (Agmarknet) · {date} | Govt. prices (Agmarknet) · {date} |
| stale | कल का भाव | Yesterday's price |
| offline | नेटवर्क कमज़ोर है · सेव किए भाव ({time}) | Weak network · showing saved prices ({time}) |
| voice.listening | सुन रहे हैं · हिन्दी | Listening · Hindi |
| voice.cta | बोलकर पूछें | Ask by voice |
| alert.title | भाव अलर्ट | Price alert |
| alert.onlyWhenPays | जब फ़ायदा हो, तभी बताएँ | Notify only when it pays |
| outlook.notYet | अभी नहीं · 14 दिन के भाव के बाद | Not yet · after 14 days of prices |
| gain.unknown | फ़ायदा पता नहीं: पास की मंडी का आज भाव नहीं | Gain unknown: no quote today at the nearest mandi |
| units.q | क्विंटल | quintal (q) |

## 8. Accessibility, performance, offline (QA checklist)
- [ ] All flows work at 320 px, in both languages, in light and night, at A+ 130%
- [ ] Contrast AA everywhere; meaning never depends on colour alone (icons and labels too)
- [ ] Focus moves to the new heading on every screen change; TalkBack reads numbers with units ("1,640 रुपये प्रति क्विंटल")
- [ ] Lighthouse mobile ≥ 95; first route ≤ 150 KB gzip; slow-3G first load < 4 s
- [ ] Installed PWA reopens offline with the saved date; cost edits work offline
- [ ] Never shows a winner before lot confirmation for real (non-example) data
- [ ] Every number on Today is reproducible from the पूरा हिसाब card

## 9. Assets (Desktop → Codex_Submission)
- `design_v3/logo.png`, `design_v3/logo.html` (SVG source of all logo variants and palette)
- `design_v3/screens*.png` (Language, Today Hindi/English, Mandi detail, Price alert)
- `design_v4/v4*.png` (Today with hisaab and route, Voice, Map, Night)
- `design_v5/prototype.html` (motion reference: open it in Chrome)
- Current implementation and tests: repo `web/` (83 passing tests)
