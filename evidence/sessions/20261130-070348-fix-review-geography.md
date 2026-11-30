Fixed the pipeline and geocoder findings for PR #6 and rebuilt the [29 November seed bundle](~/Desktop/mandi-pulse-worktrees/geo/pipeline/.tmp/geography/site/data/v1/latest.json) offline. All **46 pipeline tests and 7 release tests** passed. A repeat build produced the same manifest.

The cache-only resolver used **zero network requests**. Every query was cached, and both regenerated registries were byte-for-byte identical. Market counts were **8** `osm_market`, **121** `osm_town`, **139** `district_fallback` (64 flagged `needs_review`), and **0** `field_verified`.

The bundle publishes **1,157 estimated distances and 139 unknown distances** across 125 route shards. All 139 unknowns are district-centre fallbacks less than 1 km from the origin anchor. Madhya Pradesh accounts for 51, Uttar Pradesh for 86, and Punjab for 2.

| District | Crop | Rankable mandis with valid costs |
|---|---|---:|
| Ujjain | Soybean | 6 |
| Dhar | Soybean | 6 |
| Rewa | Wheat | 5 |
| Gonda | Common paddy | 12 |
| Hoshiarpur | Radish | 2 |

Dhar and Rewa require manual distances for Kukshi and Chaakghat, respectively, before establishing the nearest baseline and showing gains. The [published contract](~/Desktop/mandi-pulse-worktrees/geo/docs/02-plan.md:102) documents the fields for the web branch.

| Finding | Fix | Test | Status |
|---|---|---|---|
| P1 · Zero-distance district fallback | Publish null with a reason when a district fallback is less than 1 km from the origin anchor. | Dhar/Kukshi bundle regression and near-coincident point test | Passed |
| P2 · Surveyed gates | Use the configured surveyed point for both the gate and the route endpoint, with its verification date. | Synthetic `pb-ahmedgarh` publication fixture | Passed |
| P2 · Published contract | Include `destinationMethod` on every route and publish first-open defaults and OSM attribution with `licence`. | Golden assertions across all route shards and the catalogue | Passed |
| P3 · Geocoder stops after rejection | Continue to later queries, retain usable matches, and check pinned overrides. | Mocked rejection, recovery and override cases, plus cache-only replay | Passed |