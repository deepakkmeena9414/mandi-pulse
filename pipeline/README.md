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

`Archive.iter_complete_receipts(day: date) -> Iterator[tuple[Receipt, list[dict]]]` yields each receipt and its verified original rows in the same order. Use it one day at a time to decode each distinct blob once while validating every receipt against its rows. `Receipt.read_records() -> list[dict]` independently verifies and reads a single receipt's rows. Both row APIs preserve source field names, record order and decimal precision.

Check Actions for job status and the app's Health page for stale quotes or an overdue attempt. From `main`, dispatch with an explicit IST `arrival_date` to retry a missed date, or set `recover` to rebuild from its archived receipt.

Both capture slots stay at 07:15 and 17:15 IST. The exact-date source total measures what the API has published when it answers. The 2 December job completed at 09:09 IST with 238 rows after an 08:30 source update, compared with 5,746 rows on 1 December. The evening slot can pick up additional reports. A thin complete capture on a new date advances the pointer and retains eligible earlier prices. On the same date, a later complete capture with both fewer raw rows and fewer screened pilot quotes leaves the fuller capture active. The stable health report records the newer attempt as complete with `same_day_thinner_capture`.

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

