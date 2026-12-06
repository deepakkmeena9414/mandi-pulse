# MP-40 geography import

The importer produces one atomic handoff for MP-41 from the frozen audit inventory, a validated MP-38 registry revision and dated geography evidence. The default run is offline.

```sh
python3 -m scripts.geo.import_geography
python3 -m unittest discover -s scripts/geo/tests
```

The default output is `scripts/geo/.work/handoff.json`. Pass `--output` for a separate handoff and `--registry` for a validated identity-only snapshot with the reviewed state and district bindings. The stacked MP-38 seed has just three pilot state entries and no district or market rows. For the pilot, the importer can also use the exact roster and district aliases from the existing pilot configuration. Unbound national tuples remain unresolved until the registry supplies reviewed identities. An unidentified district blocks settlement acceptance. A source-only market can carry candidate locality evidence with a null market ID.

Rebuild the inventory with `python3 -m scripts.geo.inventory` when all four audit inputs are present. The inventory keeps exact strings, counts by feed and IST arrival date, and file hashes. It contains 50,712 observations counted across 575 district and 2,544 market tuples. The historical and daily inputs can overlap, and the counts retain the separate observations. The audit files are local and only the derived inventory belongs in version control.

## Identity and precedence

1. Owner-supplied reviewed location overrides or explicit nulls have first priority. The pilot's reviewed search overrides retain their pinned OSM IDs and methods. A reviewed Hindi override precedes accepted OSM Hindi.
2. The 669 committed Nominatim responses are evaluated before new enrichment. This includes selected pilot negatives and rejections. A new exact lookup may find a prior limit-one positive without an accepted pilot decision. It enters review because that response cannot establish uniqueness. Accepted pilot matches must still satisfy the importer's state, district, endpoint and distance checks.
3. Wikidata district items must be direct instances of district of India and have no dissolution statement. The query follows administrative parents transitively to states and UTs and retrieves ISO, LGD and available 1991, 2001 and 2011 census codes. District checks use the exact reviewed source and display spellings, scoped pilot search aliases and the conventional trailing ` district` descriptor. The state must agree with the ISO code or, when the item lacks a code, a reviewed English state label. Available registry LGD codes must agree. Distinct eligible district items go to review, even if only one has coordinates.
4. Settlement queries use batches of at most 16 distinct place names in a single identified district. The market place rule is unchanged and removes the standalone token APMC using the pilot's `market_name` helper. The query matches exact labels or aliases tagged `en`, `en-in` or `hi`, restricts results to human settlements within the district, and excludes settlements with a conflicting district parent. A second item with the same name goes to review even if it has no coordinate. Locality points over 60 km from the accepted district anchor go to review.
5. Public Nominatim is an optional, owner-approved fallback for a small unresolved remainder with completed Wikidata evidence. Remaining points stay null. When an anchor for the actual display district exists, a market can carry a separately labelled district fallback. Markets retain the exact source district, including Ahmedgarh's Sangrur tuple and the pilot's Malerkotla display correction.

The handoff has district and market tuples, their available registry IDs, `located`, `in_review` or `unresolved` status, and reason codes. Coordinates are `[longitude, latitude]` in degrees. Each accepted anchor has source, source entity ID, fetch or review date, precision and evidence. Wikidata Hindi says `wikidata` and carries `needsReview: true`. Hindi transliterations from the existing table also carry `needsReview: true`. Missing Hindi is explicit null with a review entry and the literal source spelling in the tuple. Channel, gate, fee and right to trade remain null. The coverage report counts source tuples by state label. The Wikidata counts are separate and cover only registry-resolved districts and fetched settlement batches. The review queue carries exact tuples, reason codes and available candidate IDs or cache references.

An optional `--overrides` file is an array of records with `sourceTuple`, `stateId`, `districtId`, `coordinates`, `precision`, `entityId`, `date`, `names` and `evidence`. Use ISO dates and `names.en` and `names.hi` for reviewed names where available. For an explicit null, set `coordinates`, `precision` and `entityId` to null. Review the raw tuple and registry IDs together before supplying an override.

## Owner network runs

Wikimedia's User-Agent policy asks bulk clients for contact information. The owner must set `GEO_IMPORT_CONTACT` before a national pass and chooses what it discloses. With the variable unset, bounded Wikidata sampling uses the neutral client name and version. The request User-Agent and contact are excluded from caches, handoffs and logs. [Wikimedia User-Agent policy](https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_User-Agent_Policy) · [WDQS limits](https://www.mediawiki.org/wiki/Wikidata_Query_Service/User_Manual#Query_limits)

```sh
python3 -m scripts.geo.import_geography --online --districts-only --request-budget 1
python3 -m scripts.geo.import_geography --online --sample-district QID --request-budget 4
python3 -m scripts.geo.import_geography --online --national --request-budget 25
```

Replace `QID` with an identified district item, and repeat `--sample-district` to select more than one. The request budget includes retries. Sampling is capped at 12 attempts per invocation. The importer uses one thread, waits at least 60 seconds after each HTTP attempt, and stops immediately on 403 or 429. It records the status and Retry-After deadline. Investigate a saved service stop before re-running with `--resume-blocked`. That switch still applies the saved deadline. The importer shares the pilot cache lock. The cooldown and cursor live under `scripts/geo/.work/`. Keep that directory across retries. Successive runs load completed batches from the cache, including empty responses. The write order is response, cursor, then complete handoff. An interruption after a response has been saved resumes without re-requesting it. An interruption before the service response can be saved can require retrying the in-flight request after the persisted cooldown. Existing output remains available until the next complete handoff replaces it.

Wikidata cache entries are keyed by the full query and endpoint and include fetch date, entity IDs and the result bindings. New responses go under `scripts/geo/.work/wikidata/`. Copy reviewed entries to `data/geo/wikidata/` to freeze them. The importer reads frozen entries first. The same inventory, registry, overrides and response caches produce the same handoff bytes. A read-only playback of owner-run Nominatim evidence additionally uses the same allowlist and saved Nominatim cache.

Before enabling public Nominatim, the owner must review the service policy and approve the small, one-off remainder. Add `--allow-nominatim --nominatim-allowlist FILE` to the national command with its owner contact. The allowlist is an array of at most ten distinct exact `sourceTuple` records, each with an `evidence` string documenting the approval. The importer shares its request pause, budget and service stops between providers. It caches public Nominatim separately in the working directory. The import uses no public Overpass endpoint. [Nominatim usage policy](https://operations.osmfoundation.org/policies/nominatim/)

## Frozen measurements

The 6 December district request ended at HTTP 429 with Retry-After of 1,000 seconds. There is no positive or negative Wikidata result for the district query. District match counts and sample settlement match rate are unmeasured. The recorded offline coverage is pilot-cache evidence and shows 50 of 55 district tuples in Madhya Pradesh, 8 of 20 in Punjab, and 66 of 73 in Uttar Pradesh located. Other states had no reviewed state bindings in the stacked seed. [Inventory](../../data/geo/inventory-2026-12-06.json) · [Probe and offline coverage](../../data/geo/import-evidence-2026-12-06.json)

The raw-inventory planning estimate is one district query plus 585 settlement batches across 575 source district groups, or **586 requests** before retries. At a 60-second pause it takes **9 hours 45 minutes of pauses**, plus response time. The actual plan depends on accepted district identities, display corrections, deduplication by district item and the unresolved remainder after cache reuse. A run capped at 25 attempts can resume with the same caches and cursor.

The existing CI job discovers only `pipeline/tests` and `scripts/ci`. MP-49 must add `python3 -m unittest discover -s scripts/geo/tests` to the `Run offline pipeline and publication tests` script in `.github/workflows/ci.yml`. The geography suite blocks network access and uses synthetic Wikidata responses and the real pilot cache.

## About-page attribution

State and administrative codes come from India's Local Government Directory. Geography and names include structured data from Wikidata, available under CC0. Pilot geography and any Nominatim-derived points use OpenStreetMap data © OpenStreetMap contributors, available under the Open Database License (ODbL). Derivative OSM databases are distributed under the ODbL with their provenance identified. [Local Government Directory](https://lgdirectory.gov.in/) · [Wikidata licensing](https://www.wikidata.org/wiki/Wikidata:Licensing) · [OpenStreetMap attribution and licence](https://www.openstreetmap.org/copyright)
