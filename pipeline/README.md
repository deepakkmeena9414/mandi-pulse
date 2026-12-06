# Mandi Pulse data pipeline

Run from the repo root with Python 3.10+ on macOS or Linux. The pipeline uses only the standard library.

```sh
python3 -m unittest discover -s pipeline/tests

python3 -m pipeline run --date 2026-11-29 \
  --offline data/snapshots/2026-11-29.json \
  --archive-dir /tmp/mandi-pulse-archive --output-dir /tmp/mandi-pulse-site

# Live collection for today's IST arrival date
python3 -m pipeline run
```

For live collection, set `DATA_GOV_IN_API_KEY` in the environment or in the repository's local `.env`. Scheduled jobs should use the environment. Live collection requests the national feed with an exact arrival-date filter. Add `--date YYYY-MM-DD` to override the target. Offline runs use the recorded fixture clock and accept either a snapshot or scripted pages. A failed, partial or empty attempt exits with code 1 and records public health when storage is writable.

## Operations

The capture workflow uses GitHub-hosted Ubuntu at 07:15 and 17:15 IST. Each run clears `pipeline/.tmp/capture` before restoring history and the last published bundle from GitHub Releases. The live step uses GitHub OIDC credentials to sign data.gov.in requests through the AWS Lambda proxy in Mumbai. [Capture workflow](../.github/workflows/capture.yml) · [ADR 0009](../docs/adr/0009-aws-capture-proxy.md)

Set `CAPTURE_PROXY_URL` to the Mumbai Function URL and supply temporary `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` and `AWS_SESSION_TOKEN` values to use the proxy. A blank or invalid URL or missing temporary credentials fails the capture. From India, leave `CAPTURE_PROXY_URL` unset to use the direct connection. [Proxy deployment](../infra/aws/README.md)

The transport accepts the named `daily` and `historical` sources. `python3 -m pipeline run` uses the daily source. For a dated check, `pipeline.collect.probe(source, target)` requests one row and returns the validated total, source update and version tokens, and the echoed date when a row exists. Use `LivePages(key, target, source)` to share the request budget across a probe and `collect(probe_result)`. Collection requests 1,000 rows at a time from offset zero, re-probes once on version drift, and returns raw rows in source order with their original field names and decimal precision. The caller allows 70 seconds and 4,400,000 raw bytes per response. [Two-feed request contract](../docs/adr/0010-two-feed-capture-and-schedule.md#request-and-commit-one-receipt)

After checking the echoed offset, the collector checks for a changed version or total before validating page counts. A daily capture restarts once and a probe-based capture re-probes once, including when the new total falls below the current offset. Repeat detection compares entire pages by their full raw rows and each row's multiplicity. It rejects a reordered copy of an earlier page and allows partial overlaps, keeping every row in source order.

### Source-aware receipts

The pilot entry point continues to write and publish v1 daily receipts. A serialized caller holding the archive's `.run.lock` can use `Archive.store_source(capture, *, page_size=LIMIT)` to write a v2 receipt from `LivePages.collect()`. The returned `Capture` carries the probe that validated the completed rows, including its raw update and version tokens after any re-probe. A repeated delivery of the latest live receipt's source version and rows returns that receipt with its original fetch time. If the latest live receipt differs, a return to earlier rows creates a new receipt and reuses the original raw blob.

`Archive.check_unchanged(probe, attempted_at) -> UnchangedCheck | None` returns a check when the date, resource, total and update metadata match the latest live receipt for that source and day and the receipt passes verification. A missing update token or a latest live receipt in legacy format requires collection. Each journal entry records its UTC attempt time and receipt reference. The `checks/` journal is local to one job and is not uploaded to Releases. The slot runner owns publishing attempt health.

`Archive.complete_receipts(day: date) -> list[Receipt]` returns verified v1 and v2 receipts grouped by source and ordered newest first within each source. Use `Receipt.version_order` for the upstream update, capture instant and receipt-hash tie-break. A legacy receipt without an upstream update uses its captured time. Use `Receipt.is_seed` to identify first-run examples.

`Archive.iter_complete_receipts(day: date, *, receipt_ids: Collection[str] | None = None) -> Iterator[tuple[Receipt, list[dict]]]` yields each receipt and its verified original rows in the same order. Supply receipt hashes to require those receipts and open only their blobs. Use it one day at a time to decode each distinct blob once while validating every selected receipt against its rows. `Receipt.read_records() -> list[dict]` independently verifies and reads a single receipt's rows. Both row APIs preserve source field names, record order and decimal precision.

Check Actions for job status and the app's Health page for stale quotes or an overdue attempt. From `main`, dispatch with an explicit IST `arrival_date` to retry a missed date, or set `recover` to rebuild from its archived receipt.

Both capture slots stay at 07:15 and 17:15 IST. The exact-date source total measures what the API has published when it answers. The 2 December job completed at 09:09 IST with 238 rows after an 08:30 source update, compared with 5,746 rows on 1 December. The evening slot can pick up additional reports. A thin complete capture on a new date advances the pointer and retains eligible earlier prices. On the same date, a later complete capture with both fewer raw rows and fewer screened pilot quotes leaves the fuller capture active. The stable health report records the newer attempt as complete with `same_day_thinner_capture`.

## Shadow daily merge and replay

Use `pipeline.observations` for the MP-42 comparison writer, MP-43 history writer and MP-47 slot runner. The pilot entry point still calls `select_daily_capture`. The shadow API returns in-memory results and a private Release checkpoint.

| Priority | Decision for the exact source market, commodity, variety, grade and IST arrival date |
|---|---|
| Screen one receipt | Identify copies by the entire original row. Coalesce numerically equal valid triples. Differing triples quarantine every row on the key, including ABB, AAB and ABA. Missing or invalid prices, negative values, impossible bounds and modal below 100 block the key. Incomplete identities retain their available fields and rejection reasons. |
| Latest admitted post-refresh historical receipt | An accepted triple wins. A rejection blocks daily alternatives. A key missing in this replacement falls through to daily. An older historical-only key is withdrawn. The receipt must have an upstream update and capture on or after the next IST midnight, and the arrival day must precede the execution day. |
| Admitted daily receipts | The newest receipt containing the key decides, including a block. Earlier snapshots fill keys absent from later snapshots. Accepted daily-only observations retain their source and capture time on a final day. |
| Seed | Supplies labelled examples only while the day has no live receipt. A live receipt removes all seed keys from selection. |
| Reviewed aliases on the arrival date | Resolve each selected spelling with its own feed. A block on any spelling blocks the canonical market and exact lot. Equal triples coalesce with every applicable reference. Differing triples block with `conflicting_market_alias`. Unresolved markets keep their exact source tuple. |

Source version order is descending upstream update, fetch instant and receipt SHA-256. Legacy receipts with no update use their fetch instant for the first field. Equal accepted aliases use this same priority for primary attribution, with the exact key breaking a same-receipt tie. All cited prices are screened source values. Publication uses the scoped unit decision, current-claim and field-verification gates.

### Consumer API

```python
from pipeline.observations import merge_day, replay_window

# MP-47 inspects a day or supplies the receipt IDs that passed promotion checks.
day = merge_day(archive, arrival_day, registry, execution_day=ist_today, receipt_ids=admitted_ids)
record = day.record()

# inventory maps IST dates to the admitted receipt SHA-256s from the Release journal.
window = replay_window(archive, newest_promoted_day, registry, execution_day=ist_today,
                       inventory=inventory, checkpoint=verified_asset)
actuals = window.history(eligible)   # MP-43, canonical exact lot -> {arrival date: Decision}
quotes = window.current(eligible)    # MP-42, canonical exact lot -> CurrentQuote
older = window.older_last_quotes(older_eligible)  # MP-42, market and exact crop label -> date
checkpoint_bytes = window.checkpoint()
```

`receipt_ids=None` inspects every complete receipt for the day. For visibility, MP-47 supplies the admitted hashes, so it can hold a suspect complete capture in the archive. Pass every window date in the replay inventory, including explicit empty collections for known gaps. Include older contributing dates for last-quote context. The caller obtains this inventory independently of the restored local files. Pin the newest promoted arrival date when correcting an earlier point. A missing required receipt, failed archive verification, unaccounted window date or unobserved endpoint prevents a candidate window from being returned.

The window contains the newest promoted IST arrival date and its 29 predecessors. A missing or blocked series point reads as `actuals.get(lot, {}).get(day)` returning `None`. `CurrentQuote.through_date`, `.observation.quote_date`, `.observation.fetched_at`, `.observation.source` and `.carried` describe the latest eligible observation through age seven inclusive. Carry is a view over actual observations. A day with a blocked current lot can still show a separately dated earlier estimate.

`window.history(eligible)` and `window.current(eligible)` pass the full `Decision` to the predicate, which can follow its references through the merged day's receipts to look up the feed and supplied commodity codes. `window.older_last_quotes(eligible)` passes only `market_crop` (market identity and exact source crop label), `quote_date`, and `provenance` with the winner's `feed`, `source`, `source_market` (exact state, district and market labels), and `commodity_codes` (sorted tuple of supplied codes).

The older call's signature is `older_last_quotes(eligible: Callable[[OlderObservation], bool] | None = None) -> dict[MergedMarketCrop, date]`. All three calls accept `None` for any accepted price. The older view evaluates the newest date per provenance and omits that provenance if a dated rule rejects that date. MP-42 derives the latest known quote date from these three calls with the applicable eligibility predicates.

### Packed exact-lot history

ADR 0010 reserves legacy seeds for labelled first-run examples. The v2 receipt dictionary supports daily and historical receipts. The history packer skips selected seed observations before projection and counts them under `seed_example_only` in `size_report(packed).skipped_by_reason`. Any other source value fails the build.

When multiple source keys map to the same published state, crop, market, variety, grade and day offset, the packer omits every point at that key and packs the remaining dates and lots. `PackedHistory.quarantined` contains one record per colliding key with its offset and all contributing source keys. Projected observations with invalid IDs, invalid prices or dates outside the history window still fail the build.

### Merged-day and checkpoint schemas

| Record | Fields and interpretation |
|---|---|
| Merged day | `algorithmRevision`, `configRevision`, `quoteDate`, `dayStatus`, `finalizedAt`, `historicalReceipt`, `receipts`, `withdrawn`, `reports`, `counts`, `lots`. Status is `so_far` or `final` for an observed day. A gap has null status. Final refers to the capture time and hash of the winning complete historical refresh, including a correction. |
| Lot decision | `lot` contains a market identity and exact commodity, variety and grade. The market is a one-element array for a reviewed ID or a three-element exact source tuple. `winner`, `applicable` and `superseded` cite pairs of receipt SHA-256 and six-field source lot. The receipt supplies the arrival date. `source`, `quoteDate`, `fetchedAt`, `disposition`, `prices` (min, modal, max or null), `reasons` and `dailyOnly` describe the decision. `withdrawn` cites superseded keys without a remaining source. |
| Receipt evidence and reports | The day record indexes original metadata, role, screening counts and incomplete identities by receipt hash. In Python, `day.receipts[ref.receipt].screen.lots[ref.key]` returns the individual disposition and its commodity codes. Reports retain feed, exact place, source crop and dated market identity from applicable receipts, including reports with an invalid price or missing grade. `window.pilot_serving_crops(coverage)` applies pilot pins and exclusions across the 30 dates. |
| Private Release checkpoint | Canonical JSON bytes with `schemaVersion`, `algorithmRevision`, `configRevision` (registry hash), `throughDate`, `days`, `olderInventory` and `olderLastQuotes`. Each date records the historical replacement hash and a receipt-hash map containing metadata (including raw SHA-256), counts, keyed dispositions, incomplete keys and additional reports. A disposition row contains key, triple or null, reasons, physical rows, exact copies, equivalent rows, invalid-price rows and original commodity codes. Reports derivable from keys are stored once. Schema version 2 stores older admitted receipt hashes by date and one newest accepted date per market, exact crop label and winning provenance. Version 1 checkpoints trigger a rebuild from raw receipts. |

Pass `checkpoint=None` for raw replay or `(pinned_sha256, canonical_bytes)` for a Release restore. Pin the SHA-256 of the uncompressed checkpoint bytes in the Release inventory. The reader checks the hash, schema, registry revision and algorithm revision before reuse. It reselects the historical replacement from receipt versions on every replay. A changed date can combine cached dispositions with newly restored receipts. A changed older inventory invalidates its older last-quote summary. Keep the checkpoint outside Pages.

### Reconcile counts

`counts.bySource` has entries for historical, daily and seed. The day totals distinguish the union of exact source keys from the number of canonical lots after alias resolution.

- Physical rows partition as `rawRows = acceptedRows + equivalentRows + exactCopies + quarantinedRows`. An accepted row here represents one receipt-local valid key. `invalidPriceRows` includes copies and counts each price-invalid row once even when several reasons apply.
- Receipt-key occurrences partition as `keyEntries = acceptedKeys + blockedKeys + supersededEntries + inactiveEntries`. The first two count selected source spellings after alias blocking. `blockedRows` includes exact copies on those selected keys. `blockedConflictKeys` and `blockedConflictRows` identify the conflict subset.
- Distinct keys partition as `distinctKeys = acceptedKeys + blockedKeys + supersededOnlyKeys + inactiveOnlyKeys`. `supersededKeys` also counts keys with an earlier superseded version and a selected later version. `dailyOnlyKeys` counts accepted daily-only keys on a final day. `canonicalLots = acceptedLots + blockedLots` counts coalesced identities once.

## Coverage and an output tree

The v1 runner uses the pilot coverage configuration. For the MP-38 registry, call `load_coverage(root, use_registry=True)` from `pipeline.coverage`. The opt-in loader exposes feed- and date-specific identity, scoped unit decisions and pending review records. [Registry files and API](../config/registry/README.md)

Edit [coverage.json](../config/coverage.json) to change enabled states or crops. Set `enabled` to `false` on a state or crop to retire it from publication while retaining its configured identity. Crops apply to all enabled states by default. An optional `stateIds` list narrows a crop. Preserve IDs when editing display names. Exact source labels govern matching. The catalogue exports this coverage and the selected opening district/crop.

- `data/archive/YYYY-MM-DD/` holds gzipped raw records by checksum, capture receipts under `captures/`, and screened revisions under `screened-v4/{configRevision}/{receiptSha256}.json` for legacy receipts and `screened-v5/` for source-aware receipts. A receipt hash scopes the cache to its date, source and adapter version. Exact duplicates use every original source field. Quarantine entries identify rows by zero-based index. Review lists include unknown source labels and spelling candidates. Exclusions reconcile as exact duplicates plus equivalent quotes plus quarantined rows. Individual quarantine reasons can overlap.
- `pipeline/dist/data/v1/latest.json` is the stable manifest. Its site-relative `basePath` and `cataloguePath` point to an immutable release. Within the catalogue, `rulesPath` and `boundaryPath` are relative to the release base. The release includes current state/crop quotes, 30 calendar days per market and exact lot, and a copy of complete-capture health. Null history prices mark missing observations.
- `pipeline/dist/data/v1/health.json` records the latest attempt and identifies the release its quality and coverage describe. Attempt order uses target date first and attempt time second. A failed attempt preserves the existing price pointer. Historical corrections can update the release while keeping a newer attempt's status and recalculating its gaps.

Read `latest.json` first, then use stable health when its `lastComplete.releaseId` matches the manifest. If stable health is missing or its release differs, use the manifest's `basePath/health.json` for release details. A separately recorded newer attempt still supplies the attempt fields. Compute its gaps over its 30-day window using the manifest release's gaps plus the dates after that release's arrival date. With no manifest, use stable health when `lastComplete` is null. The pipeline's `read_health()` implements this lookup.

Keep the archive outside the public output. Use the same archive and output paths for scheduled runs. The archive lock serializes collection and publication, and previous releases remain readable.

### Quote carry-forward

The active capture date is the reference for the preceding seven calendar days in IST. For each exact market, commodity, variety and grade, a screened active-date quote wins. If it is missing, put the latest screened observation up to seven days older in `carriedQuotes` with `carriedForward: true`, its own `arrivalDate` and its original `fetchedAt`. The legacy `quotes` array contains only active-capture rows in both the state and district shards. A quote eight or more days older leaves the comparison. Historical charts continue to show actual observations and gaps. Health coverage and quality count the active capture, with `carriedForwardQuotes` counting the older observations included in the release separately.

The release-scoped `quote-observations.json` keeps the last 30 days of screened observations and capture times for enabled state/crop pairs. After those prices age out of history, it keeps only the latest observed date per market and crop within enabled coverage. The runner restores it as part of the bundle. Bundles without this shard initialize it from the restored raw archive. A replacement daily revision updates its date's observations. A historical repair within the window can rebuild from the restored observations and complete-capture health when the newest raw receipt is unavailable. District quote shards list other crops with quotes in the same local comparison area and the last known date for the selected crop.

## Geography and first open

The pipeline reads the checked-in [district registry](../config/geo/districts.json) and [market registry](../config/geo/markets.json) offline. Each district has a public catalogue entry and a `routes/{districtId}.json` shard. Eligible destinations are the markets in that district and same-state districts with anchors up to 90 km away. Each one-way estimate is great-circle distance × 1.3 rounded to the nearest kilometre. The route identifies the destination method and the date of its coordinate evidence. GeoJSON boundaries are empty pending district boundary work.

Each complete capture in the trailing 30-day window adds reporting evidence for exact pilot crop labels and market source tuples. Reports with valid identities and arrival dates establish crop presence. Prices still pass screening before they enter quotes or history. Multiple complete captures on one date can establish presence, and the daily promotion rule chooses that day's price revision. The release-scoped `market-crop-reports.json` preserves the earliest and latest observed arrival dates as `firstSeen` and `lastSeen` for enabled state/crop pairs. The capture workflow restores it with the last bundle, carrying evidence forward when receipts age out of the window. Bundles without a report shard acquire evidence from archived captures in the window. Raw captures retain observations for retired pairs, and reactivation can recover evidence from captures still in the window.

The publisher includes a reported crop in `cropIds` through day 29 after the last report and removes it on day 30, relative to the latest complete arrival date. The observation dates remain available for review and renewal. Set `marketCropOverrides` in [coverage.json](../config/coverage.json), keyed by market ID, with optional `pin` and `exclude` lists of crop IDs. An exclusion wins if both lists name the same crop. Explicit `cropIds` in the primary config's `markets` entries also act as pins. Both lists respect enabled state and crop coverage. The geography registry supplies market identities and endpoints. Its historical crop lists have no effect on publication.

Routes cover every registered market in the origin's district or neighbourhood and are shared across crops. A new exact source tuple receives a stable ID and can accumulate evidence immediately. It needs a registered district and market channel before it can enter the trip comparison. The health field `positiveLocalPairs` retains the original [saved adjacency definition](../data/snapshots/2026-11-29-district-adjacency.json) for capture-to-capture comparison.

An `osm_market` gate is an OpenStreetMap market-site point. A field-surveyed gate in coverage config with `verifiedOn` takes precedence and gives the route endpoint method `field_verified`. `osm_town` uses a named locality, and `district_fallback` uses the destination district anchor. A district fallback less than 1 km great-circle from the origin anchor publishes an unknown distance and requires a manual distance for freight and the nearest covered mandi. The seed has no field-validated routes or alert eligibility.

The catalogue prefers **Ujjain, Madhya Pradesh · soybean** (`mp-ujjain` / `soybean`) when the pair has rankable quotes. Otherwise it prefers a crop in the same district, then the district/crop with the largest rankable exact-lot group. When no route is rankable it can open a pair with gross quotes. It records the chosen count in `defaults.rankableMandis`. The 29 November capture has six rankable mandis for `Soyabeen` / `FAQ`. The rebuilt 2 December release has 14, using 12 observations from 30 November and two from 29 November. The nearest covered mandi is the mapped Ujjain APMC site at an estimated 25 km from the district anchor.

### Regenerate the registries

```sh
python3 scripts/geo/geocode.py
```

The command above replays the checked-in Nominatim responses, including empty responses. Keep [the Nominatim usage policy](https://operations.osmfoundation.org/policies/nominatim/) with the tool. For this bounded one-time collection, `--online` fills uncached queries on one machine, sequentially, with an identifying User-Agent and at least one second between requests. Cache the results and stop on HTTP errors. Use an offline replay for CI, scheduled publication and ordinary rebuilds. A compatible private endpoint can be selected with `--endpoint`. Public geography derives from [© OpenStreetMap contributors, ODbL 1.0](https://www.openstreetmap.org/copyright).

### Offline rebuild evidence

The 30 November crop coverage fix replays the saved 29 and 30 November snapshots into one archive. The 30 November fixture has a different raw checksum from the published India-runner capture. The exact-lot wholesale market IDs and route distances match for Ujjain soybean, Dhar soybean, Gonda common paddy and Rewa wheat. The app's validators accepted the rebuilt shards for release `44305a64b0b7ba460f11f6faa95c6f1bd3df93a044e39671a38447c0f363e255`. Its ranking code returned 6 → 13, 6 → 14, 9 → 11 and 4 → 4 mandis, respectively. The 51 pipeline, 7 release and 160 web tests passed offline. This was a scoped publisher fix using the existing v1 contract. The session exposed the GPT-6 family. Exact model variant, reasoning effort and token counters were unavailable. No subagent ran. [Published manifest](https://deepakkmeena9414.github.io/mandi-pulse/data/v1/latest.json)

The 30 November 2026 IST geography collection produced 669 cached HTTP responses. The PR #6 review fix replay used zero network requests and reproduced both registries byte for byte. All required queries were cached and all market method counts stayed the same. The 29 November seed publishes 125 route shards with 1,157 estimated and 139 unknown one-way distances. All 139 unknowns are near-coincident district fallbacks, with 51 in Madhya Pradesh, 86 in Uttar Pradesh and two in Punjab.

| State | District anchors | Mapped market sites | Town centres | District centre | District centre, needs review |
|---|---:|---:|---:|---:|---:|
| Madhya Pradesh | 50 | 4 | 73 | 30 | 21 |
| Uttar Pradesh | 66 | 3 | 39 | 43 | 43 |
| Punjab | 9 | 1 | 9 | 2 | 0 |
| **Total** | **125** | **8** | **121** | **75** | **64** |

The 268 markets comprise 8 `osm_market`, 121 `osm_town`, 139 `district_fallback` (including 64 flagged `needs_review`) and 0 `field_verified`. Sample counts include distinct wholesale mandis with an estimated route and screened quotes for the listed exact lot. These mandis can be ranked once the farmer supplies valid costs. Dhar and Rewa still require manual distances for Kukshi and Chaakghat respectively to establish the nearest baseline and show gains.

| Origin district | Crop | Variety and grade | Rankable mandis |
|---|---|---|---:|
| Ujjain, Madhya Pradesh | Soybean | Soyabeen / FAQ | 6 |
| Dhar, Madhya Pradesh | Soybean | Soyabeen / FAQ | 6 |
| Rewa, Madhya Pradesh | Wheat | Mill Quality / FAQ | 5 |
| Gonda, Uttar Pradesh | Common paddy | Common / FAQ | 12 |
| Hoshiarpur, Punjab | Radish | Raddish / Grade A | 2 |

Review fix run for PR #6, 30 November 2026 IST. All 46 pipeline tests and seven release tests passed offline. The regression fixtures cover the published Dhar/Kukshi distance, a synthetic field survey for Ahmedgarh, and geocoder recovery after a rejected result. Seed release ID `594130c0ca38077975d46440cb0df185a49c0ed29d9a4966f09cac85cd00a8e1`. The session did not expose the exact model variant, reasoning effort or token counters. No subagent ran.

### Market matches needing review

The five distance rejections exceeded 60 km from their district anchor. The other 59 results did not establish an identity at market or locality precision. All 64 estimate to the district centre and have a null gate. The registry keeps the specific query, candidate and source for each rejection. District names in parentheses below are the raw feed labels.

**Madhya Pradesh**

- Distance rejections — Kukshi APMC (Dhar), Beohari APMC (Shehdol).
- Unconfirmed identities — Betul APMC (Betul), Bhind APMC (Bhind), Damoh APMC (Damoh), Harda APMC (Harda), Timarni APMC (Harda), Gautampura APMC (Indore), Mundi APMC (Khandwa), Bedia APMC (Khargone), Sanawad APMC (Khargone), Maihar APMC (Maihar), Pipariya APMC (Narmadapuram), Kareli APMC (Narsinghpur), Narsinghpur APMC (Narsinghpur), Pandhurna APMC (Pandhurna), Panna APMC (Panna), Raisen APMC (Raisen), Budhar APMC (Shehdol), Sidhi APMC (Sidhi), Khargapur APMC (Tikamgarh).

**Uttar Pradesh**

- Distance rejections — Sultanpur APMC (Amethi), Jahanabad APMC (Fatehpur), Maigalganj APMC (Khiri (Lakhimpur)).
- Unconfirmed identities — Charra APMC (Aligarh), Tanda Akbarpur APMC (Ambedkarnagar), Amroha APMC (Amroha), Auraiya APMC (Auraiya), Rudauli APMC (Ayodhya), Ujhani APMC (Badaun), Rupaidiha APMC (Bahraich), Balrampur APMC (Balrampur), Utraula APMC (Balrampur), Atarra APMC (Banda), Baberu APMC (Banda), Banda APMC (Banda), Safdarganj APMC (Barabanki), Baheri APMC (Bareilly), Basti APMC (Basti), Gopiganj APMC (Bhadohi(Sant Ravi Nagar)), Nagina APMC (Bijnor), Etawah APMC (Etawah), Kayamganj APMC (Farukhabad), Bindki APMC (Fatehpur), Fatehpur APMC (Fatehpur), Saidpur APMC (Ghazipur), Yusufpur APMC (Ghazipur), Madhoganj APMC (Hardoi), Sandila APMC (Hardoi), Jalaun APMC (Jalaun (Orai)), Konch APMC (Jalaun (Orai)), Orai APMC (Jalaun (Orai)), Chhibramau APMC (Kannuj), Kannauj APMC (Kannuj), Kasganj APMC (Kasganj), Banthara APMC (Lucknow), Khatauli APMC (Muzaffarnagar), Muzzafarnagar APMC (Muzaffarnagar), Puranpur APMC (Pillibhit), Jalalabad APMC (Shahjahanpur), Shahjahanpur APMC (Shahjahanpur), Tilhar APMC (Shahjahanpur), Bhinga APMC (Shravasti), Purwa APMC (Unnao).

