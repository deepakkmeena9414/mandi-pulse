MP-46 is implemented and verified against the v2 fixtures. The default build still opens the v1 pilot. Four sampled pilot Today screenshots matched the earlier build byte for byte. [Browser evidence and 80 screenshots](web/evidence/national-picker/README.md)

| Step | What the farmer sees |
|---|---|
| Language | Hindi or English. A saved comparison reopens when its IDs still resolve. If one is missing, the picker asks for that field and keeps the trip costs. |
| State | All 36 states and UTs, dated coverage, and Reported prices where available. |
| District | A searchable list, or an on-device GPS suggestion that requires confirmation. |
| Crop | Local crops first, then popular crops, with category filters, bilingual search and 20 initial results. |
| Prices | A dated exact-lot comparison, or dated gross prices through a separate state-and-crop flow. The gross flow preserves the saved comparison. |

**MP-42 handoff.** Every `markets[]` object in `gross/{stateId}/{cropId}/{partId}.json` must include `channel` alongside `districtId` and `reason`. The accepted values are `"wholesale"`, `"other"` and `null`, independently of `reason`. Missing or invalid values reject the part. Retail and unverified markets appear only in gross results.

### Measured first comparison

| Fixture | Foreground requests | Data requests | Data gzip bytes | Total bytes | CLS |
|---|---:|---:|---:|---:|---:|
| Compact, English | 19 | 6 | 3,469 | 139,569 | 0.000 |
| Compact, Hindi | 19 | 6 | 3,469 | 146,550 | 0.000 |
| 250 crops, English | 19 | 6 | 6,471 | 142,571 | 0.016 |
| 250 crops, Hindi | 19 | 6 | 6,471 | 149,552 | 0.010 |

All fixture runs met the budget. A warm saved comparison used two data requests. Delaying the pilot’s receipt chunk reproduced a shift in the trip row and rankings. The national view places the cost disclosure in the initial layout and loads history after a deliberate action. Gross-price and anchor data were absent from the service-worker precache.

### Screen states and evidence

| State | What the farmer sees | Test or capture |
|---|---|---|
| Loading | A comparison skeleton while the quote shard loads | `04b-loading.png` |
| Stale or daily-only | Dated coverage, the daily-only label where applicable, and actual fetch time | `restores a saved selection and shows stale, daily-only, fee unknown and actual fetched time` |
| Zero local quotes | Last known date and nearby alternatives | `searches districts by either script and shows dated zero quotes with alternatives` |
| Null fee | Fee unknown. The estimate waits for a fee. | `restores a saved selection and shows stale, daily-only, fee unknown and actual fetched time` |
| Unknown distance | A distance entry prompt and no assumed nearest mandi | `renders unknown distance without assuming a nearest mandi` |
| Offline with saved data | Saved comparison and cached-as-of time | `shows cached-as-of with a saved offline selection` |
| Offline without saved data | A reconnect message | `shows an offline empty state without a saved selection` |
| Failed shard | Retry with the chosen area retained | `shows a failed shard and retries without discarding the chosen area` |
| Update waiting | An update action that requires consent | `applies only explicit consent and reloads the accepting tab once` |

**Passed.** Lint, strict typecheck, 292 Vitest tests, both production builds, and headless Chromium in both languages and themes at 320 and 430 px.

**Skipped.** The MP-42 production bundle and MP-49 release gates are pending. The measurements cover the checked-in fixture and the synthetic 250-crop expansion. Physical handset and TalkBack checks were outside this run.

**Hindi for owner review.** `इकाई की पुष्टि नहीं हुई · भाव की तुलना उपलब्ध नहीं है`, `{time} IST तक की सेव जानकारी`, and `मिसाल की भाड़ा दर · {date}`.

**Rollback.** Build with `npm run build` without `--mode national`. If already deployed, redeploy the known-good v1 shell and bundle together and keep settings and caches in place. [Continuation summary](evidence/sessions/20261206-192614-build-mp46-picker-resume.md)