# Mandi Pulse · Design system

A farmer should see where the price was reported, what the load could earn after costs, and how old the quote is at a glance. Keep the mandi name, net ₹/q and arrival date visible at 320 CSS px. Put trip assumptions one action away.

## Tokens

| Semantic colour | Light | Dark | Use |
|---|---|---|---|
| Canvas | #F7F8F6 | #111613 | Page background |
| Surface | #FFFFFF | #1B211D | Cards, sheets and table |
| Text | #18211B | #F2F5F2 | Body, headings and primary button fill |
| Secondary text | #48554B | #B8C5BA | Units, dates and sources |
| Control outline | #69766C | #87978B | Field edges, focusable boundaries |
| Divider | #DCE2DD | #38453B | Decorative separators |
| Best foreground / tint | #11633D / #E2F4E8 | #8AE3AC / #173825 | Only the winning estimate, paired with a text label |
| Stale foreground / tint | #754600 / #FFF1CD | #FFD181 / #3C2E16 | Dated or overdue status with clock icon |
| Focus | #18211B | #F2F5F2 | 3 px solid ring with 2 px surface-colour gap |

Neutral primary buttons invert text and surface colours. Errors use text, an alert icon and an outlined field. Use a neutral modal line, patterned min–max area and legend. A positive number in a losing row does not receive the best accent.

| Token | Specification |
|---|---|
| Families | Inter for Latin/numerals, Noto Sans Devanagari for Hindi, Noto Sans Gurmukhi for Punjabi. System sans fallback. Self-host licensed WOFF2 subsets, load the active script on demand and keep system text visible during download. |
| Type scale, size/line in px | Metadata 14/22, body 16/24, row title 18/28, section 24/32, hero net 32/40. Use rem equivalents, 400/500/600 weights, tabular numerals in money columns. Allow extra line height for script marks and wrapping. |
| Spacing | 8 px grid with steps 8, 16, 24, 32, 48, 64. A 4 px optical gap may connect a value to its unit. Use 16 px phone gutters and 24 px between sections. |
| Shape and depth | Radius 8 px for controls, 16 px for cards and sheets, pill radius for chips. Flat cards with subtle dividers. Modal backdrop and border distinguish sheets in both themes. |
| Motion | 120 ms for pressed/focus transitions, 180 ms ease-out for sheets. Respect reduced motion with immediate transitions and static skeletons. Avoid looping chart or price animations. |
| Sizing | 48 × 48 CSS px minimum interactive area, 8 px between adjacent controls where possible. Let Hindi labels wrap onto another line. Desktop retains a readable single comparison column. |

## Components and interaction

| Component | Anatomy and required variants |
|---|---|
| Language/crop/district picker | Autonyms, text labels, search/clear, visible selection, back navigation. GPS denied opens the same district options. |
| Context header | Current district, lot and date. Label the origin “distance from district centre” or actual named anchor. Keep language and settings within reach. |
| Best mandi card | Mandi name → estimated net ₹/q → gain ₹/trip with load → named baseline and gain ₹/q. Freshness and edit-cost action on the card. Suppress winner treatment for a lone quote. |
| Ranked mandi row | Rank, name, distance/method, transport, net, both gains and freshness. Wrap into two columns on narrow phones. Whole row has a single consistent detail link. |
| Freshness chip and banner | “Today, 29 Nov”, “Last quote, 28 Nov”, “Saved offline”, “Update failed”. Localize actual dates. Link to the public health report. An offline label can accompany either quote date. |
| Trip editor | Label every input with ₹/vehicle-km, q, one-way km or %. Show effective defaults, source, override/reset and live itemised preview. On save restore focus to Edit trip. |
| History and outlook | Dated point/range chart, gaps, table toggle and date/value labels. Separate text for likely up/flat/down or insufficient history. No direction conveyed solely by an arrow. |
| Alert consent | Human-readable summary of district/lot, trip and threshold, expected poll time, Telegram action and stop instructions. Pending handoff and confirmed subscription have distinct text. |
| Data-health summary | Last attempt, last complete capture, source update and counts with units. Expand reasons and state/crop coverage. Unknown values read “unavailable”. |
| Feedback and shell | Skeleton uses final box sizes. Empty state gives one useful action. Errors keep cached data plus retry. Install, offline, storage failure and reconnect states share one banner region. |

## Accessibility and language checks

- Meet WCAG 2.2 AA. Normal text ≥4.5:1, large text and meaningful graphics/control boundaries ≥3:1. Measure actual foreground/background combinations in both themes.
- Native links, inputs and buttons first. Provide heading order, skip link, field-level errors, accessible names and focus visible on every control. Trap focus in open sheets and restore on dismissal.
- Announce recalculated gain after a committed edit and connection changes in a polite live region. Mark skeleton containers busy. Prevent repeated announcements on every keystroke.
- At 200% text zoom and on a 320 px viewport, show all actions and currency units. Offer a labelled scroll region for a wide data table. Check keyboard-only and Android TalkBack workflows.
- Use hi-IN/en-IN formatting, Indian digit grouping, ₹ and consistent q/trip units. Explain the unit on first use (“1 क्विंटल = 100 किलो”). Preserve source labels in detail. Human-review translations for mandi, grade, charge and estimate.
- Check Today, detail, Health, onboarding and alerts in both themes and languages with axe, long market names, missing quotes, failed sync and offline data. Capture release-candidate screenshots and manual checks.

## About and data

`#/about` opens before setup and from Settings, Data Health and the dated source in Today’s footer. Keep the separate “How we calculated this” action beside the source. On entry, focus the page heading. Use the app’s light and dark tokens, a single column and at least 48 × 48 CSS px for links and buttons. Report links open in a new tab. Keep the microphone disabled on About and Data Health until a catalogue is available. Keep release IDs wrapping on narrow screens.

Keep source credit, trip caveats, privacy and reporting instructions readable with an offline shell and when release details are unavailable. Show the official dataset title in English in both languages. Keep the data date, capture time in IST and release ID together under price provenance. Use a saved comparison manifest offline, with the validated Health manifest as a fallback. The privacy section explains which mandi information is passed to Google Maps when a farmer taps directions.

Allow clearing data offline. Open a labelled dialog that says what is removed and retained, focuses Cancel first, and restores focus to the trigger after cancellation. Escape and tapping the backdrop cancel. On confirmation, remove the app’s settings, install dismissal and validated data cache. Keep the service worker and offline shell. Other open app tabs return to the first screen and discard their prior settings. After an offline reset, tell farmers to reconnect to download prices. Show a retry message if the browser refuses to clear data.

The production HTML runs the preference script under a CSP hash. The startup styles preserve the selected theme and language while React loads. Keep About and its styles lazy on Today and include them in the service worker’s offline shell.
