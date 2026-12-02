# Mandi Pulse · Plan

**29 November 2026 · solo build · freeze 16 December · submit 18 December.** “Aaj kis mandi mein bechein?” means choosing a destination for the *same load*. The first screen should answer in estimated rupees, name the comparison mandi, and show which quote and cost assumptions produced the answer.

## What Sunday establishes

The complete 29 November capture contains 7,995 rows, 609 markets and 167 commodity labels across 21 state/territory labels. Screening retained 7,967 rows. In the proposed basket, 415 comparable quotes formed 53 groups. Positive same- or neighbouring-district pairs numbered 450 in Madhya Pradesh, 197 in Uttar Pradesh and 3 in Punjab. These counts describe gross quotes on one Sunday. Punjab Grade A radish had a ₹500/q gap between Tanda Urmur and Kalanaur. Grade A carrot favoured the opposite route by ₹400/q. [Understand findings](01-understand.md#full-day-snapshot-results-personal-key) · [Capture](../data/snapshots/2026-11-29.json) · [Offline profiler](../scripts/explore/profile.py)

**Coverage decision on 30 Nov.** Capture the weekday with the same dated method. Record capture time, comparable groups, matched quotes and positive local pairs by state/crop for both dates, and count repeated pairs before departure where timing is known. Retain the three defaults pending this review. Keep Punjab’s field-validation routes. Rank other raw crops by screened matched quotes, breaking ties by source label. Record any swap and its evidence in a config revision. Keep direct-sale and wholesale channels separate. Missing Monday data extends observation and leaves Sunday explicitly dated.

| Initial configuration | Values |
|---|---|
| State allowlist | Madhya Pradesh, Uttar Pradesh, Punjab |
| Exact commodity allowlist | Paddy(Common), Wheat, Maize, Cotton, Bajra(Pearl Millet/Cumbu), Potato, Soyabean, Paddy(Basmati), Onion, Tomato, Bengal Gram(Gram)(Whole), Mustard, Ginger(Green), Raddish, Carrot |
| Planned config under `config/` | Stable IDs ↔ exact source labels, translated display names, states/crops, local district network, gates and anchors, vehicle presets, fee provenance, departure windows, validated routes and lot labels. Both publishers and clients consume the same revision. Adding a supported state or crop is a data edit plus republish. |

## Jobs and acceptance

| User and job | Story | Acceptance at release |
|---|---|---|
| Farmer preparing to leave | Choose my language, crop and area on a basic Android phone. | Three selection steps reach Today. GPS permission is optional. District selection works after denial. Next launch remembers my choices. |
| Farmer with a known lot | Compare the proceeds from carrying this lot to nearby wholesale markets. | Today names the best estimated net and baseline when eligible. Show up to five comparable mandis with ₹/q and ₹/trip gains. A missing baseline has a visible reason. |
| Farmer with a different vehicle or load | Substitute the distance and freight I actually pay. | Editing one-way km, rate, load or fee updates both the ordering and trip gain. Invalid inputs retain the last valid result with an explicit pending edit. |
| Farmer deciding whether to wait | See how this market’s reported range and modal have moved. | Detail shows a 30-calendar-day window, gaps and a seven-day directional outlook or the reason it is unavailable. Table and chart agree. |
| Farmer who cannot keep checking | Hear from the bot when the extra trip clears my threshold. | Opt in with a confirmed lot and trip profile. Eligible alerts identify the baseline, gain, assumptions and quote date. Repeated runs suppress duplicates and opt-out takes precedence over delivery. |
| FPO or extension worker | Explain where today’s numbers came from and what is missing. | Public Health opens by direct link before onboarding. It identifies the last attempt, last complete capture, coverage, exclusions and affected states. |
| Farmer returning without signal | Read the last saved comparison in Hindi or English. | Installed PWA reopens the saved view offline, shows the saved date and allows local cost edits. New uncached crops explain how to download on reconnect. |

**Scope.** Hindi and English throughout, including bot text and errors. Punjabi, Hindi browser speech, a WhatsApp image card and an FPO district digest follow the freeze only if the core is complete. Exclude all-India launch, payments, trade execution, exact forecasts, runtime LLMs and paid APIs.

## Farmer journey and screen states

| Surface | First useful view and controls | Loading, empty, failure and recovery |
|---|---|---|
| Onboarding | 1 Language tiles in their own script. 2 Crop tiles with search. 3 Use GPS or tap a named district in a state-grouped list. GPS resolves district locally from a simplified boundary asset, then uses its labelled anchor. Ambiguous boundary prompts district selection. | Static language shell first. Skeleton for catalogue. Empty search offers clear. Permission denied, timeout or outside coverage opens district list. Retry config on network error. No login. |
| Today | Show crop and district above the hero. Use today’s title and freshness wording only when the active IST capture contains a local quote for the selected exact lot. Default to the lot with the most rankable local mandis, breaking ties by exact labels. Show estimated net, gains vs the named nearest mandi and the edit-trip action. Each carried quote shows its arrival date in the ranking and detail. A carried hero quote also dates the hero and uses the stale styling. Tap a row for detail. | Preserve layout with skeleton rows. One quote gives a quote card. Use labelled example costs where inputs are missing. A missing baseline leaves the gain unavailable. Stale, offline and failed updates show the date and health link. With no matching quote, show the most recent nearby quote date for the crop when known, one-tap crops with nearby quotes, and the area picker when no alternative crop is available. Never pad to five. |
| Trip settings sheet | Tractor-trolley, pickup or truck. Show editable rate with units, actual load, per-mandi one-way km and fee %, origin, source and reset for each override. Review which bundled costs the rate covers. Save locally. | Show the example value and its label when a published cost is missing. Ask for unknown distances. Show unit beside numeric keyboard and inline error at field. Cancel restores previous inputs. Storage failure keeps session edits and announces they may be lost. |
| Mandi detail | Name, district, exact lot and arrival date. Min/modal/max in ₹/q. Thirty-day range ribbon and modal line, same data in a table. Direction text and evidence window. Itemised trip calculation, fee source and return to ranked list. | Load history on demand. One day draws a point. Gap breaks line. Missing history leaves current quote usable. Cached history has an as-of date. Retry affects only history. |
| Alerts | Select language, district/crop/lot, vehicle/load/rate, fee and distance overrides, minimum extra ₹/trip and departure cutoff. Review profile and send opt-in command to bot. Show next processing window and how to revise or stop. | Preview locally during setup. No Telegram opens copyable command. Bot confirms at cron poll. A local handoff is labelled pending. No eligible route explains the gate. Failed sends never block Today. |
| Public health | Link from every freshness chip. Show arrival date, source update when available, fetched time, last attempt/outcome, active capture, requested vs received rows, exclusions, coverage by state/crop, history gaps and next scheduled attempt in IST. | Partial/failed attempts show last good data and cause. No successful capture gives first-run empty state. A missed job is derived from clock vs expected run plus grace. Cached report displays its retrieval time. |
| Install and settings | Install affordance when supported, simple browser-menu instructions otherwise. Change language, theme or district. Clear local trip data. | Offline banner survives navigation. First-ever offline visit requires an initial download. Cached shell with no shard offers reconnect. Failed new downloads keep last complete bundle. |

## From a quote to a comparison

1. Define a local candidate set from the selected district and its reviewed neighbours in the same state, same wholesale channel, verified mandi identity and relevant crop. A mandi serves the crop if it has reported it in the trailing 30 calendar days or config pins it, subject to explicit exclusions. Resolve the nearest by effective one-way km before looking at today’s prices. Show “nearest covered mandi” and its origin. Equal distances use mandi ID. If a candidate lacks distance, the nearest is unknown until resolved.
2. Match exact state, commodity, variety and grade across distinct mandis. Keep generic labels such as Other visible and ask the farmer to confirm the lot. Use each market’s screened quote in the active capture for that exact lot when present. Otherwise use the newest screened observation from the preceding seven IST arrival dates, including day seven, with its original arrival and capture timestamps. Rank both together as a dated what-if comparison. A current winner claim, validated trip prompt or alert preview requires today’s quotes at both the winning and baseline mandis. When the baseline leads, a current winner claim also needs today’s quote at the runner-up. If the nearest has no comparable quote, show “gain unavailable” and its name.
3. For each mandi let M = reported modal ₹/q, d = one-way km, R = vehicle operating rate **per vehicle-km travelled** (₹/km), Q = load in quintals (100 kg each), f = fee as percentage points of gross. Both legs use R. Transport ₹/trip = 2 × d × R. Transport ₹/q = 2 × d × R / Q. Fee ₹/q = M × f / 100. **Net ₹/q = M − transport ₹/q − fee ₹/q.** Equivalently the brief’s distance multiplier is 2R/Q in ₹/(q·one-way km). A quoted round-trip lump sum converts to an effective R only with known distance. Display applicable handling or other unmodelled costs beside the estimate.
4. Require finite values, d ≥ 0, Q > 0, R ≥ 0 and 0 ≤ f ≤ 100. Unknown differs from confirmed zero. Accept fractional prices and loads. Presets carry source, date and units. Farmer-entered costs take precedence over published costs, which take precedence over clearly labelled examples. Example freight rates are ₹20 (tractor-trolley), ₹28 (pickup) and ₹45 (truck) per vehicle-km. The shared example fee is 0% of gross, so it contributes nothing to the gain. Keep example defaults out of saved farmer overrides. A manual distance overrides both road and fallback estimates. Apply overrides consistently to the baseline and rankings. Rank unrounded nets descending, then shorter distance, then stable ID. Gain ₹/q = net − nearest net. Gain ₹/trip = Q × gain ₹/q. Preserve losses and zero ties. Round only display values (₹/q to paise, trip to nearest rupee).
5. **Arithmetic fixture, hypothetical costs.** With the observed radish modals of ₹1,200 and ₹1,700, assume 10 and 30 one-way km, ₹20/vehicle-km, 10 q and confirmed zero fee. Nets are ₹1,160/q and ₹1,580/q. The farther mandi gains ₹420/q or ₹4,200/trip. Its additional freight is ₹800/trip. These distances and costs are test inputs.
6. **Trust boundary.** Before field validation show “estimated best with your inputs” only as a what-if comparison with the inputs visible. Keep general trip advice and proactive sends disabled. Enable a specific route/lot in config after a committee/field check of grade and units, sale slips, actual freight and fees, load, reachability, arrival window and observed timely quotes on repeat trading days. Show the validation date when the estimate uses published or farmer-entered costs. Example costs support what-if estimates only. For alerts require both endpoints covered by this check, user-confirmed profile and lot, an attainable pre-departure window, positive gain strictly above the user’s threshold, latest successful complete run and same-day arrival. Disable on failed fetch, missing baseline, ambiguous route or fallback-only/unconfirmed distances.

### Seven-day direction

Build one daily modal for the same mandi, crop, variety and grade from the last complete revision of each date. Chart the last 30 calendar days in IST. Missing dates remain null. For the **next seven days**, use recent momentum as a heuristic. Compare the median modal in days D−6…D with the median in D−13…D−7. Require a screened quote on D (today) and at least four distinct reporting days per window. With relative change (recent − prior)/prior, label **likely up** above +3%, **likely down** below −3%, otherwise **likely flat**, including both boundaries. Unknown if either window fails. A zero denominator is invalid.

The 3% deadband and four-day minimum are proposed settings. Show the dates, sample counts and “based on recent reported prices” beside the label. Before exposing “likely”, use rolling, time-ordered evaluation against the next week’s median change using the same deadband and minimum coverage. Compare with always-flat, record coverage and class counts. With insufficient validation or no improvement over always-flat on held-out weeks, display the observed change and mark the outlook unavailable. A cold start is expected by submission. Direction never triggers an alert.

## Collection and cleaning contract

| Step | Planned rule and observable outcome |
|---|---|
| Capture | Fetch a target IST arrival date with exact keyword filtering. Use exact commodity filters when narrowing. Validate HTTP **and** body status, offset, count vs page length, stable total and source update across pages, record dates and final total. Advance by actual count. Bound retries, honour Retry-After with backoff for 429/5xx/timeouts. Re-start a changed snapshot. A zero total is a no-data attempt. |
| Page size | Sample key returned at most 10 rows. Personal-key full capture finished in eight requests at requested limit 1,000. Monitor cap and request budget. Abort oversized/capped runs cleanly. Never publish fetched prefixes. [Exploration fetcher](../scripts/explore/fetch_snapshot.py) |
| Raw identity | Keep original ten fields and all raw rows. Parse day-first dates strictly to ISO. Require nonblank state, district, market, commodity, variety, grade, date and finite numeric min/modal/max. Preserve raw precision and source strings. |
| Duplicates | Collapse exact copies once. Business key = exact (state, district, market, commodity, variety, grade, arrival date). Multiple distinct price triples on a key quarantine every row for that key before screening. Count copies, conflicting keys and affected rows separately. |
| Price checks | Quarantine negative prices, inverted bounds and modal < ₹100/q. Count zero, (0,10] and (10,100) separately. Retain flat min=modal=max. Never multiply suspicious prices by 100. Sunday had 20 near-zero and 8 other positive sub-100 rows, with 2,145 flat ranges. |
| Identity and geography | Generate review candidates at case/punctuation equivalence or character similarity ≥0.85 (markets within reported district, commodities across labels). Never merge automatically. Apply reviewed geography to routing only. Snapshot lookup contains 34 district aliases and Ahmedgarh’s market override to Malerkotla. Source labels including Raddish survive translation. [Geography lookup](../data/snapshots/2026-11-29-district-adjacency.json) |
| Promotion and clocks | Archive complete raw capture and screened daily revision before publishing. A complete fetch exhausts the source total at capture time. The morning slot can see fewer reports as the daily source fills in. The active release can advance to a newer date while the comparison retains its eligible earlier quotes. Separate IST arrival date, source update, UTC fetch and attempt times. Health describes the active capture, with carried quote counts reported separately. After the scheduled slot plus 60 min flag overdue. |
| Failure or correction | Publish health for each attempt. Failed, partial and empty attempts keep the prior price pointer. On the same arrival date, retain the fuller complete capture when a later fetch has both fewer raw rows and fewer screened pilot quotes. Record the newer attempt and retention in health. Otherwise the latest complete correction replaces that date in derived history. Retain raw revisions and deduplicate identical content. |

## Architecture

```mermaid
flowchart LR
  Feed[data.gov.in] --> Job[Actions cron in IST]
  Config[Coverage and validated routes] --> Job
  Geo[Verified gates and precomputed roads] --> Job
  Job --> Raw[Compressed dated raw archive]
  Raw --> Clean[Screen and build daily revisions]
  Clean --> Pub[Immutable release shards]
  Job --> Health[Attempt report and last good pointer]
  Pub --> Pages[GitHub Pages]
  Health --> Pages
  Pages --> Web[Static PWA and offline cache]
  Web --> Calc[Local trip comparison]
  Pub --> Bot[Cron alert evaluator]
  Bot <--> Private[Private subscription state]
  Bot <--> TG[Telegram]
```

Proposed cron slots are **07:15 and 17:15 IST** (`45 1,11 * * *` UTC). The morning slot tests pre-departure availability. Measure actual publication and adjust config/workflow together. Schedule delay is visible. Serialise runs, use manual rerun for recovery, and send only after verifying the public release. Vite, React, TypeScript and Tailwind supply the shell. Python handles collection/cleaning. Share a pure TypeScript net/eligibility module between PWA and cron alert evaluation. uPlot loads on detail. Keep one versioned service-worker shell and atomically cache the selected crop, district and manifest revision. History loads on demand.

[Static app and cron](adr/0001-static-pwa-and-cron.md) · [history](adr/0002-dated-history.md) · [distances](adr/0003-distances.md) · [charts](adr/0004-price-chart.md) · [hosting](adr/0005-pages.md) · [alerts](adr/0006-telegram.md)

### Published JSON v1

All paths below are relative to the site base. Stable pointers revalidate online. Release-scoped files live under `data/v1/r/{releaseId}/`. A release identifies the complete snapshot and config revision. Shards include `schemaVersion:1` and their `releaseId`. Dates are ISO calendar strings, timestamps RFC 3339 UTC, IDs stable strings, distances numeric one-way km. Money fields are finite JSON numbers in nominal ₹/q unless named otherwise. Unknown scalar values use null with a reason. Zero is a valid value. A quote flag is a string reason code, such as `generic_variety`. Rejected quotes appear only in archive and health counts. Unknown schema or mismatched references keep the last compatible release and offer refresh.

| Public path | Required payload beyond version | Consumer and invariant |
|---|---|---|
| `data/v1/latest.json` | releaseId, arrivalDate, fetchedAt, sourceUpdatedAt (nullable), configRevision, cataloguePath, basePath | Load manifest first. Resolve shards under this release only. No active release gives explicit first-run status in health. |
| `catalogue.json` | states[{id,sourceLabel,names}], crops[{id,sourceLabel,names,stateIds}], districts[{id,stateId,names,anchor,neighbourIds}], vehicles[{id,names,ratePerVehicleKm,source,asOf}], defaults{districtId,cropId,…}, geographyAttribution{text,url,licence}, boundaryPath, rulesPath | names has hi/en and optional pa. Anchor is [lon,lat]. The default district and crop IDs are published together when the selection is enabled. Null rate needs farmer input. Boundary file is GeoJSON FeatureCollection keyed by districtId and release. |
| `rules.json` | validatedRoutes[{districtId,baselineId,marketId,cropId,variety,grade,validatedOn,validThrough,latestArrivalIST}], directionEnabled, deadbandPct, minDaysPerWeek | Expired or absent entry suppresses proactive advice. Publish only reviewed market information. |
| `markets/{stateId}.json` | markets[{id,sourceTuple,displayDistrictId,names,cropIds,channel,gate,verifiedOn,feePct,feeSource,feeAsOf}] | sourceTuple = [state,district,market]. Gate is a surveyed or mapped market-site [lon,lat], or null. A non-null verifiedOn records field confirmation of the published gate, which takes precedence over geocoded points. Recent reporting and explicit config overrides determine `cropIds` for nearest lookup, including on missing-report days. |
| `market-crop-reports.json` | throughDate, windowDays, reports[{sourceTuple,sourceCrop,firstSeen,lastSeen}] | Restored with the published release. Complete captures in the window contribute exact reporting dates for enabled state/crop pairs. At 30 days since `lastSeen`, the crop expires from the market's published coverage. Config can pin or exclude a crop within the enabled pilot scope. |
| `routes/{districtId}.json` | districtId, anchor, routes[{marketId,oneWayKm,method,asOf,destinationMethod,source?,reason?}] | One route per registered market in the district or its neighbourhood, shared across crops. method = road, estimated or unknown. Every entry carries destinationMethod. Estimates include source and an ISO date for coordinate evidence. Unknown entries carry null oneWayKm and asOf, plus a reason. Farmer edits stay local or in the explicitly confirmed bot profile. |
| `quotes/{stateId}/{cropId}.json` | stateId, cropId, arrivalDate, quotes[{marketId,variety,grade,min,modal,max,flags}], optional carriedQuotes | One screened quote per exact lot/market. The legacy `quotes` array contains only active-capture rows, which inherit the manifest dates. Each row in `carriedQuotes` adds `carriedForward: true`, its own `arrivalDate` and `fetchedAt`. District comparison quote shards use the same arrays and list `availableCropIds` and the selected crop’s latest observed local quote date, when known. |
| `quote-observations.json` | throughDate, days keyed by arrival date with fetchedAt, total and screened pilot quotes, optional olderLastQuotes | Restore with the bundle. It preserves up to 30 days of actual prices and the last screened quote date per market and crop from older retained history for enabled state/crop pairs. Archived daily revisions initialize and update the observations. Carried display rows never fill missing chart days. |
| `history/{stateId}/{cropId}/{marketId}.json` | marketId, stateId, cropId, throughDate, series[{variety,grade,days:[{date,min,modal,max}]}] | Ordered screened dates in trailing 30-day window. Missing dates become gaps. Compute weekly direction from the same series. |
| `data/v1/health.json` | attemptedAt, targetDate, status (ok/empty/partial/failed), reason, expectedRows, receivedRows, sourceUpdatedAt, lastComplete (null or {releaseId,arrivalDate,fetchedAt}), nextAttemptAt, quality, coverage, missingDates | quality counts raw, screened, excluded and reason counts (reasons may overlap). coverage rows include stateId,cropId,markets,groups,matchedQuotes,positiveLocalPairs. Counts from lastComplete are labelled with its ID. Unknown attempt totals are null. |

The pilot prefers `mp-ujjain` and `soybean` for first open. The publisher retains that pair while it has rankable quotes. Otherwise it prefers another crop in the same district and then a district/crop with the strongest measured comparison. Counts use the largest exact lot among covered wholesale mandis with known routes. If only gross quotes are available, the publisher still prefers a pair with quotes. `defaults.rankableMandis` records the chosen pair’s count. The app validates the pair against the enabled catalogue and preserves the farmer’s saved selection.

`geographyAttribution` is `{"text":"© OpenStreetMap contributors","url":"https://www.openstreetmap.org/copyright","licence":"ODbL 1.0"}` for the OSM-derived pilot registry. Display the linked credit beside maps that use those coordinates. The field is null without that registry.

`destinationMethod` is one of `osm_market` (mapped market site), `osm_town` (named town or locality centre), `district_fallback` (destination district centre), or `field_verified` (surveyed gate). Show this endpoint precision in route comparisons and the trip editor. A surveyed gate can still have an estimated distance. Publish `coordinates_unavailable` if either endpoint is missing. For a district fallback less than 1 km great-circle from the origin anchor, publish `district_fallback_too_close_to_origin`. This includes same-district fallbacks flagged `needs_review`. An unknown distance requires a manual one-way distance before using that route for freight or establishing the nearest covered mandi.

Illustrative quotes shard using the two observed radish rows. IDs and release name below are proposed identifiers.

```json
{
  "schemaVersion": 1,
  "releaseId": "example-sunday",
  "stateId": "pb",
  "cropId": "radish",
  "arrivalDate": "2026-11-29",
  "quotes": [
    {"marketId":"pb-tanda-urmur","variety":"Raddish","grade":"Grade A","min":1000,"modal":1200,"max":1500,"flags":[]},
    {"marketId":"pb-kalanaur","variety":"Raddish","grade":"Grade A","min":1700,"modal":1700,"max":1700,"flags":[]}
  ]
}
```

Phone preferences are private to the device. Keep district ID, lot, language, theme, vehicle, costs, threshold and overrides. Discard GPS after district selection. Private bot state stores chat ID and a separately consented profile, polling cursor and delivery keys. No private identifiers, raw GPS, API keys or Telegram message bodies in public reports or evidence.

## Verification and release gates

| Layer | Required cases and passing evidence |
|---|---|
| Unit | Decimal prices, invalid load, round-trip factor, percentage fee, rate/load change, equal nets, signed gains, nearest without quotes, unknown distance, midnight IST, weekly boundary ±3%, sparse windows and no future leakage. Web and bot consume identical vectors. |
| Golden pipeline | Freeze small extracts for Patti, comparable radish, mismatched grade, corrected district and equal bounds. Add synthetic duplicate/conflict, missing field, impossible range, 429, 200 with body error, total drift, short tail and interrupted promotion. Compare canonical JSON, counters and last-good pointer. Run the saved national fixture offline against 7,995 raw / 7,967 screened and the configured basket’s 53 groups / 415 quotes. |
| Browser / Playwright | Local fixture host, deny external requests. Three-step GPS success and district fallback, edits reorder hero, baseline missing, date rollover, detail gaps, bot handoff, direct health, install manifest, cache warm → network off → reload → reconnect. Assert content in Hindi and English, light and dark. |
| Accessibility | axe on every screen, theme, dialog and error state. Resolve WCAG A/AA violations. Manual TalkBack reading order, keyboard focus/return, 200% text, long Hindi labels, contrast, 48 px targets and nonvisual chart equivalents. |
| Speed / craft | Production build, cold mobile Lighthouse on Today, detail and health, median of three runs per route ≥95 in Performance, Accessibility, Best Practices and SEO. Record version/profile, reports and transfer sizes. Separately test slow 3G at 400 kbps/400 ms RTT and 4× CPU slowdown. Target useful Today in ≤5 s after selection, ≤150 KiB compressed first-route shell/data, lazy fonts/history and immediate cached revisit. |
| Operations | Replay two cron slots, failed capture, same-day correction, quota error, opt-out, ambiguous send and rerun without duplicate. Verify public pointer, rollback and health independently. Release checklist includes URL, public history, tests, reviewed evidence and ₹0 account limits. |

## Risk register

| Risk / trigger | Response and owner evidence |
|---|---|
| Sunday density disappears or prices arrive after departure | Builder compares 30 Nov and repeat captures at both slots. Narrow configured coverage, surface time, hold route alerts. |
| A large gross gap disappears at sale | Owner checks slips and grade, actual route cost/load, market acceptance and destination baseline on Punjab routes. Publish assumptions and gate activation per route. |
| Names, units or origin send farmer the wrong way | Data review retains all raw rows, quarantines anomalous prices, verifies gates and channel, and labels district anchors and manual overrides. |
| Partial upstream file, stale offline screen or revised quotes | Atomic releases, independent attempt status, IST clock check on resume, rollback to last complete. Demo a failed refresh. |
| Short history yields confident-looking direction | Show gaps, suppress sparse/unvalidated outlook, publish walk-forward evaluation and observation count. |
| Bot outage, missed stop or duplicate trip message | Drain updates first, persist cursor, bound sends and suppress on ambiguous subscription state. See alert ADR for outage recovery. |
| Public logs or evidence expose a credential or farmer | Restrict secrets to scheduled jobs. Review and redact logs/fixtures before making repo public. Keep chat state outside all public artifacts. |
| Solo schedule or free tier exhausted | Ship the core with honest empty states, cut all stretch first, keep quotas hard-capped, validate free account status before launch. |

## Milestones and contest evidence

| Date (2026) | Stage | Exit artifact |
|---|---|---|
| 29 Nov | Understand | Sample API probes, full snapshot/profile and local-pair findings. |
| 29 Nov | Plan | This spec, six ADRs, design tokens, issue queue, guidance, role definitions and evidence index. |
| 30 Nov | Understand → Plan | Weekday capture and side-by-side basket decision. Open field log for freight, sale time and route checks. |
| 1–3 Dec | Build → Automate | Capture/archive first, run two daily jobs early to accumulate history. Publish compatible shards and attempt health. |
| 4–6 Dec | Build | Reviewed pilot geography, trip calculator, onboarding, Today and health vertical slice on mobile. |
| 7–9 Dec | Build | Detail/history, direction gate, local preferences, offline install, complete Hindi/English copy. |
| 10–11 Dec | Build → Automate | Bot profile, private state and gated evaluator. Rehearse opt-in/out and replay on fixtures. |
| 12–13 Dec | Test | Golden fixtures, Playwright, axe, 3G/Lighthouse reports, offline and handset walkthrough. |
| 14–15 Dec | Review | Review PRs, request `@codex review` when available, resolve findings, record field results and release-mode decision per route. |
| **16 Dec** | **Review → Test** | **Feature freeze**. Only defect fixes and release checks. Verify core stories on the release candidate. |
| 17 Dec | Document → Ship | README with live URL, costs/limits, attribution, runbook, bilingual screenshots, reproducible tests, evidence reconciliation and public repo history. |
| **18 Dec** | **Ship → Automate** | Submit public repo and live URL. Smoke-test public app and latest scheduled run, confirm rollback procedure and record delivery receipt. **21 Dec** is contingency only. |

Evidence owner records the actual capability, model, effort, rationale, token ledger and artifact for each stage. Keep a clean public history with reviewable increments and only original or attributed material. Record reviewer findings and their disposition. The scoring emphasis is lifecycle (30), capability fit (25), model discipline (20), working craft (15), and problem/originality (10). Link real runs and farmer-facing examples to each. [Evidence index](../EVIDENCE.md) · [Backlog](backlog.md) · [Design system](design-system.md)

**Codex config verification.** Official docs specify one TOML file per custom role in `.codex/agents/`, with top-level name, description and developer_instructions. This plan pins model and model_reasoning_effort per role. CLI here reports 0.171.0. The managed workspace protects the target path, so the four files are staged under `docs/codex-agents/`. In a writable checkout create `.codex/agents/` and copy the four TOMLs there. Verify discovery and the selected model/effort in a fresh trusted session before recording any role as used. Runtime discovery and account-specific model availability remain unverified. [Codex subagent guide](https://learn.chatgpt.com/docs/agent-configuration/subagents#custom-agents)

**Owner decisions outstanding.** Who can verify the first two gates, grade, actual trip costs, fees and departure times? Which farmer threshold and typical load should the first opt-in profile suggest? Can the pilot use a Free-only private Cloudflare D1 database for Telegram state? Which crops/routes should change after Monday’s matched-pair review?
