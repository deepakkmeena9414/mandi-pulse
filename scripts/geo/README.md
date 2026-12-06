# MP-40 geography import

The importer produces one atomic handoff for MP-41 from the frozen audit inventory, a frozen MP-40 registry snapshot and dated geography evidence. The default run is offline.

```sh
python3 -m scripts.geo.import_geography
python3 -m unittest discover -s scripts/geo/tests
```

The default output is `scripts/geo/.work/handoff.json`. The default registry is the [MP-40 snapshot](../../data/geo/registry-mp40.json.gz), pinned to revision `b3f25b1d…`. Pass `--output` for a separate handoff or `--registry` to exercise another validated registry directory. The MP-39 roster supplies 36 state and union territory identities. The importer uses the pilot roster and exact aliases where the corresponding district or market tuple has no registry history. A closed, pending or missing dated binding cannot recover the old pilot point. The pilot's published geography is reproduced byte for byte by the offline suite.

Rebuild the inventory with `python3 -m scripts.geo.inventory` when all four audit inputs are present. The inventory keeps exact strings, counts by feed and IST arrival date, and file hashes. It contains 50,712 observations counted across 575 district and 2,544 market tuples. The historical and daily inputs can overlap, and the counts retain the separate observations. The audit files are local and only the derived inventory belongs in version control.

## Identity and precedence

1. Owner-supplied reviewed location overrides or explicit nulls have first priority. The pilot's reviewed search overrides retain their pinned OSM IDs and methods. A reviewed Hindi override precedes accepted OSM Hindi.
2. The 669 committed Nominatim responses are evaluated before new enrichment. This includes selected pilot negatives and rejections. A new exact lookup may find a prior limit-one positive without an accepted pilot decision. It enters review because that response cannot establish uniqueness. Accepted pilot matches must still satisfy the importer's state, district, endpoint and distance checks.
3. Wikidata district items must be direct instances of district of India and have no dissolution statement. The query follows administrative parents transitively to states and UTs and retrieves ISO, LGD and available 1991, 2001 and 2011 census codes. For a registered district use the exact reviewed source and display spellings and scoped pilot search aliases. For an unbound district use the exact source spelling only. Both remove the conventional trailing ` district` descriptor. The state must agree with the ISO code or, when the item lacks a code, a reviewed English state label. Available registry LGD codes must agree. Multiple district items go to review even if only one has coordinates. A unique match is district evidence with a null accepted anchor. A reviewed registry ID establishes identity. An accepted cached OpenStreetMap point or a reviewed location override establishes an anchor. A unique item with no coordinates stays a district identity candidate.
4. Settlement batches share capacity across districts in one Wikidata state, with 12 distinct district and place pairs by default. `--batch-size` accepts 1 to 16. The query matches exact labels or aliases tagged `en`, `en-in` or `hi` and requires a human settlement in the expected district. The district path excludes conflicting district parents. The settlement's own state and union territory ancestors are returned for validation. A missing or conflicting ancestor blocks the point, and two eligible items for the same place in one district go to review even when only one has coordinates. Locality points over 60 km from the district anchor go to review. A point that depends on a candidate district coordinate stays a candidate. An accepted district anchor supplies the distance check for a settlement endpoint.
5. Public Nominatim is an optional, owner-approved fallback for a small unresolved remainder with completed Wikidata evidence. Remaining points stay null. When an anchor for the actual display district exists, a market can carry a separately labelled district fallback. Markets retain the exact source district, including Ahmedgarh's Sangrur tuple and the pilot's Malerkotla display correction.

The schema 2 handoff has exact district and market tuples, their available registry IDs, `located`, `candidate`, `in_review` or `unresolved` status, and reason codes. Coordinates are `[longitude, latitude]` in degrees. Accepted anchors carry source, source entity ID, fetch or review date, precision and evidence. A reviewed display district is also resolved by ID when absent from the inventory. Its point can support a market anchor or separately labelled district fallback.

The offline pin hashes canonical handoff JSON with `registryRevision` omitted. The handoff carries the full revision for provenance. Dated state, district and market aliases determine the resolved IDs and review outcomes. State ISO and LGD codes, district LGD codes, applicable English names, parent links and display-district IDs affect the match and plan. Reviewed Hindi locale entries contribute the emitted names and their provenance. The handoff's `matchingSha256` also fingerprints the district matching decisions before overrides and pilot precedence, including display-district corrections, the exact place and name rules for each market, and the full settlement batches with their source tuple assignments. These details can change while the published rows or aggregate counts stay the same. Commodity and census changes and display names that have no effect on the frozen match leave the pin stable.

MP-41 can read these fields on candidate rows.

| Field | What it carries |
|---|---|
| `sourceTuple`, `stateId`, `entityId` | Verbatim source tuple, resolved registry state ID and existing place ID if assigned. This importer allocates no IDs. |
| `candidate` | Wikidata `entityId`, `coordinates` when available, `source`, `date`, `precision`, `evidence` and `matchMethod`. Districts also carry `stateEntityId`, `codes` for LGD and 1991/2001/2011 census, and `otherSourceTuples` matching the same item in the state. |
| `names.en`, `names.hi` | Text, source, date, evidence and `needsReview`. Wikidata Hindi and existing transliterations need review. Missing Hindi has null text and an entry in the review queue. |
| `dependsOnDistrictCandidate` | Candidate district Wikidata ID, exact district source tuple and cache evidence. |
| `sourceDeclaredDescriptors` | Verbatim text removed from recognized brackets. The channel, gate, fee and right to trade fields stay null. |
| `candidateIds`, `reviewEvidence` | Candidate source IDs and cache reference with fetch date when available, including Nominatim rejections. |

Candidate points leave `anchor` and `districtFallback` null. `coverage` counts the resulting handoff statuses by source state. `wikidataDistrictCounts` separately counts unique eligible items, review and unmatched tuples across the inventory, including tuples that retain higher-priority pilot evidence. `wikidataSettlementByState` covers queried tuples, with the pilot accuracy test recorded separately. The queue retains exact tuples, reason codes, candidate IDs and available cache evidence. The pilot accuracy report uses great-circle kilometres between the reviewed route point and the unique Wikidata settlement point. It records the median, the inclusive 90th percentile, the maximum and each pair over 10 km.

## Market place names

Remove standalone `APMC` and trailing `Market` case-insensitively. The parenthetical allowlist contains `Uzhavar Sandhai`, `F&V`, `Grain` and `Rythu Bazar`, with surrounding spaces and case variation permitted inside the bracket. Preserve the removed text exactly, including spaces. Unrecognized, nested or unmatched brackets lead to `market_place_qualifier` review. Preserve any already-reviewed point and skip settlement lookup for those spellings. This covers place qualifiers such as `(Subhashgram)`, `(Ambedkar Nagar)`, `(Dharashiv)` and `(Kakinada Rural)`. Keep punctuation and internal spacing in the remaining place string for exact matching.

| Rule | Market tuples |
|---|---:|
| Standalone APMC removed | 1,836 |
| Trailing Market removed | 259 |
| Uzhavar Sandhai bracket | 178 |
| F&V bracket | 84 |
| Grain bracket | 6 |
| Rythu Bazar bracket | 4 |
| Exact literal with no removal | 114 |
| Bracket needs review | 149 |

Counts apply to all 2,544 frozen tuples. Rules can overlap. Of the 149 bracket reviews, five also contain recognized descriptors. All 178 Uzhavar Sandhai occurrences are in Tamil Nadu.

An optional `--overrides` file is an array of records with `sourceTuple`, `stateId`, `districtId`, `coordinates`, `precision`, `entityId`, `date`, `names` and `evidence`. Use ISO dates and `names.en` and `names.hi` for reviewed names where available. For an explicit null, set `coordinates`, `precision` and `entityId` to null. Review the raw tuple and registry IDs together before supplying an override.

## Owner network runs

Wikidata requests use a neutral client name and version. An owner can supply an optional contact through `GEO_IMPORT_CONTACT`. The request User-Agent and contact are excluded from caches, handoffs and logs. [Wikimedia User-Agent policy](https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_User-Agent_Policy) · [WDQS limits](https://www.mediawiki.org/wiki/Wikidata_Query_Service/User_Manual#Query_limits)

```sh
python3 -m scripts.geo.import_geography --online --districts-only --request-budget 1
python3 -m scripts.geo.import_geography --online --sample-district QID --request-budget 4
python3 -m scripts.geo.import_geography --online --sample-state tn --request-budget 12
python3 -m scripts.geo.import_geography --online --national --pause-seconds 4 --request-budget 25
```

Replace `QID` with an identified district item. Repeat the district or state selectors to fetch more samples. A selected district fetches any whole batch containing it so the same cache entries work for replay and the full plan. The request budget includes retries. Sampling is capped at 40 attempts per invocation. WDQS allows 60 seconds per query, 60 seconds of processing per client per minute and 30 error queries per minute. The importer uses one thread, defaults to a configurable four-second pause after each attempt, and stops immediately on 403 or 429. It records the status and Retry-After deadline. A request that reaches the transport timeout stops in place for a smaller batch. Investigate a saved service stop before re-running with `--resume-blocked`. That switch still applies the saved deadline. The importer shares the pilot cache lock. The cooldown and cursor live under `scripts/geo/.work/`. Keep that directory across retries. Successive runs load completed batches from the cache, including empty responses. The write order is response, cursor, then complete handoff. An interruption after a response has been saved resumes without re-requesting it. An interruption before the service response can be saved can require retrying the in-flight request after the persisted cooldown. Existing output remains available until the next complete handoff replaces it.

Wikidata cache entries are keyed by the full query and endpoint and include fetch date, entity IDs and the result bindings. New responses go under `scripts/geo/.work/wikidata/` as compact gzip files. Copy reviewed entries to `data/geo/wikidata/` to freeze them. The importer reads frozen entries first. The same inventory, registry, overrides, batch size and response caches produce the same handoff bytes. Changing the batch size changes settlement query keys. A read-only playback of owner-run Nominatim evidence additionally uses the same allowlist and saved Nominatim cache.

Before enabling public Nominatim, the owner must review the service policy and approve the small, one-off remainder. Add `--allow-nominatim --nominatim-allowlist FILE` to the national command with its owner contact. The allowlist is an array of at most ten distinct exact `sourceTuple` records, each with an `evidence` string documenting the approval. The importer shares its request budget and service stops between providers and raises the pause to at least 16 seconds in this mode. It caches public Nominatim separately in the working directory. The import uses no public Overpass endpoint. [Nominatim usage policy](https://operations.osmfoundation.org/policies/nominatim/)

## Frozen measurements

The 6 December frozen district query returned 1,138 bindings. Across 575 district tuples, 406 had a unique eligible item, 103 went to review, and 66 had no exact match or resolved identity. This includes independently measured Wikidata matches in the pilot states. The observed inventory contains 29 of the 36 state and UT jurisdictions. [Inventory](../../data/geo/inventory-2026-12-06.json) · [Replay and per-state measurements](../../data/geo/import-evidence-2026-12-06.json)

The district query took 4.38 seconds and the frozen response occupies 48,902 bytes. Five 16-pair settlement attempts across three query shapes returned no response, including one interrupted while awaiting headers. Attempt seven, an exact-name diagnostic, returned HTTP 429 and a 1,000-second Retry-After. Collection stopped. No settlement responses or paired pilot points were captured, so settlement match rates and point-distance statistics remain unmeasured.

On 6 December 2026 at 18:26 IST, after the stated 18:23 IST retry time had passed, one small exact-label request with the same neutral client name was refused in 0.3 seconds. It returned HTTP 429, a 1,000-second Retry-After and the generic Wikimedia error page. The settlement match rate and the accuracy check against pilot points remained unmeasured. The next retry time is 18:43 IST or later. [Recorded observation](../../data/geo/import-evidence-2026-12-06.json)

The clean national plan uses 1,508 distinct district and place pairs in **139 requests** before retries, including one district request and 138 settlement batches. At four seconds the minimum is **9 minutes 12 seconds of pauses** plus response time and rounding. The 12-pair default is below the attempted size of 16. Its live timing, including the under-one-hour target, remains unverified. Two network-blocked replays with registry revision `b3f25b1d…` produced identical 3,362,752-byte handoffs and made zero requests. [Frozen district response](../../data/geo/wikidata/) · [Replay pin and request measurements](../../data/geo/import-evidence-2026-12-06.json)

CI runs the geography suite in the offline pipeline and publication step. Tests block network access and cover frozen responses, synthetic cases, and byte-for-byte recreation of the pilot geography.

## MP-41 place registry owner review

Run `python3 -m scripts.geo.build_places` from the repository root. Use `--output DIRECTORY` to stage the generated registry, geography and reports for inspection. The tool reads the stored ID allocations and the accepted alias log.

To clear an exact pending district, remove its entry from `districtHolds` in `config/geo/place-review.json` and add the exact `sourceTuple`, reviewed Wikidata `item` and `reason` to `districtAliases`. To date the decision, add an ISO `effectiveFrom` to that entry or use the document's `reviewDate`. The date must follow the start of each open hold. The build closes both pending bindings and appends their replacements while retaining the allocated ID. Before the review date, the exact spelling still resolves as pending. A new canonical spelling starts on the review date. Review any change that would join separate allocated district IDs before rebuilding.

The [coverage report](../../config/geo/national-coverage.md) gives active bindings, Hindi provenance by state and the review priority. The [owner sheet](../../config/geo/national-owner-review.csv) records proposals in `hindi_proposal` and paired spellings in `related_source_tuple`.

## About-page attribution

State and administrative codes come from India's Local Government Directory. Geography and names include structured data from Wikidata, available under CC0. Pilot geography and any Nominatim-derived points use OpenStreetMap data © OpenStreetMap contributors, available under the Open Database License (ODbL). Derivative OSM databases are distributed under the ODbL with their provenance identified. [Local Government Directory](https://lgdirectory.gov.in/) · [Wikidata licensing](https://www.wikidata.org/wiki/Wikidata:Licensing) · [OpenStreetMap attribution and licence](https://www.openstreetmap.org/copyright)
