Rebuilt the 29 November 2026 bundle offline. It publishes **125 district anchors and route shards** across the three pilot states, with **1,296 estimated one-way distances**. [Bundle manifest](~/Desktop/mandi-pulse-worktrees/geo/pipeline/.tmp/geography/site/data/v1/latest.json)

**The first-open default is Ujjain, Madhya Pradesh · soybean.** Six mandis have quotes for the same `Soyabeen` / `FAQ` lot. The nearest covered mandi is Ujjain APMC, estimated at 25 km from the district anchor. The app’s trip calculation ranked all six with synthetic costs. Farmer-facing net estimates require confirmed freight, load, and fees.

| Market location evidence | Markets |
|---|---:|
| OpenStreetMap market-site point | 8 |
| OpenStreetMap town-centre fallback | 121 |
| District-centre fallback | 75 |
| District-centre fallback flagged `needs_review` | 64 |
| **Total** | **268** |

Of the 64 flagged matches, five exceeded 60 km from their district anchor and 59 had unconfirmed identities. All 64 have null gates. The eight mapped market sites still need field verification of their entrances. [Full review list](~/Desktop/mandi-pulse-worktrees/geo/pipeline/README.md:71)

| Sample district | Crop | Rankable mandis |
|---|---|---:|
| Ujjain | Soybean | 6 |
| Dhar | Soybean | 7 |
| Rewa | Wheat | 6 |
| Gonda | Common paddy | 12 |
| Hoshiarpur | Radish | 2 |

All **49 offline tests passed**, the app’s validators accepted every route shard, and replaying the 669 cached Nominatim responses reproduced both registries with **zero network requests**. [Verification record](~/Desktop/mandi-pulse-worktrees/geo/pipeline/README.md:48)