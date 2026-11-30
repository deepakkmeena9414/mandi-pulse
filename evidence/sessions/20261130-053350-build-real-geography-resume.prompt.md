> **Resume note:** a previous run of this exact task was interrupted after ~1 hour because the machine went to sleep (network dropped). Its partial work is already in this worktree. Start by inspecting `git status` and `git diff` (and `data/geo/cache/` if present), keep what is correct, finish everything that is missing, and verify it all. Do not repeat cached geocoding requests.

BUILD stage (backlog MP-08 and MP-09): **real geography** for Mandi Pulse. You are on branch `feat/real-geography` in a git worktree. A parallel track is changing `web/src/**`, so stay inside `pipeline/`, `config/`, `scripts/geo/` and `data/` (and docs for this work). Do not edit `web/src/**`.

## Why
The live app shows no map, Directions are disabled ("market gate coordinates unavailable"), and every distance says "Example distance", with only one illustrative Hoshiarpur pair. The published bundle has no district anchors, no market gates, and no routes. This makes the product look fake to judges and farmers.

Read first: `AGENTS.md`, `pipeline/AGENTS.md`, `pipeline/README.md`, `config/coverage.json`, `docs/02-plan.md` (Published JSON v1: catalogue districts with `anchor`, markets with `gate`, `routes/{districtId}.json` with `method`), `docs/adr/0003-distances.md`, and `data/snapshots/2026-11-29.json` (the real market list).

## Implement
1. **Geocoding script** `scripts/geo/geocode.py` (standard library only):
   - Build the list of every **district** and every **market** that appears for the pilot states (Madhya Pradesh, Uttar Pradesh, Punjab) in the committed snapshots.
   - Geocode with **OpenStreetMap Nominatim** (`https://nominatim.openstreetmap.org/search?format=jsonv2&countrycodes=in&limit=1&q=...`). Follow its usage policy strictly: **at most 1 request per second**, a descriptive User-Agent `MandiPulse/0.1 (open-source farmer price tool; contest prototype)`, no parallel requests, and cache every response under `data/geo/cache/` so re-runs never repeat a request. Queries: districts as "<district> district, <state>, India"; markets as "<market name without APMC> mandi, <district>, <state>, India", then fall back to "<market name>, <district>, <state>" and finally the district centre.
   - Write the reviewed outputs to `config/geo/districts.json` (id, names, `anchor: [lon, lat]`, source, query, `matchedName`, confidence, fetchedOn) and `config/geo/markets.json` (market id, sourceTuple, `gate: [lon, lat]` or null, method: `osm_market` | `osm_town` | `district_fallback`, source, confidence, fetchedOn). Mark low-confidence matches (e.g. a result more than 60 km from its district anchor, or the wrong state) as `needs_review` and do **not** use them as gates (use the district fallback instead, labelled as such).
   - Neighbouring districts: compute `neighbourIds` as districts whose anchors are within 90 km.
2. **Distances:** for each pilot district, compute one-way distances to every market in the same or a neighbouring district: `haversine × 1.3`, rounded to 1 km, `method: "estimated"`, with a source note. Keep the ADR's option of road distances later, but do not call any routing API now.
3. **Publish:** wire the geography into the pipeline so the v1 bundle publishes real `anchor`, `neighbourIds`, market `gate` and `routes/{districtId}.json` for **all** pilot districts, and markets get their configured crop-serving entries from the reporting data. Then the app can rank many mandis for any pilot district. Keep the illustrative Hoshiarpur example only as a test fixture, not in the published default.
4. **Default region:** pick the default district and crop for first open so that it shows a rich, real comparison (at least 4 ranked mandis with quotes on the latest snapshot), for example in Madhya Pradesh wheat or soybean. Record the choice and the measured counts in `pipeline/README.md`. Expose it in the catalogue (e.g. `defaults: {districtId, cropId}`).
5. Run the geocoder for real (it needs network; be patient, ~8–10 minutes at 1 req/s), commit-ready outputs in `config/geo/`, then rebuild the bundle from `data/snapshots/2026-11-29.json` offline and report: districts geocoded, markets with an OSM gate vs fallback vs needs_review, and for 5 sample districts the number of rankable mandis.

## Tests
Offline unit tests (no network): haversine, the ×1.3 rule, neighbour computation, the low-confidence rejection rule, cache-hit behaviour (no request when cached), routes shard shape, and a golden check that the published bundle contains anchors, gates and routes for the pilot districts. Keep all existing pipeline tests passing.

## Rules
Standard library only. No secrets. Respect Nominatim's policy (1 req/s, cache, User-Agent). Do not run git commands (repo metadata is read-only in this sandbox). Finish with the counts above, any `needs_review` items, and the chosen default region.
