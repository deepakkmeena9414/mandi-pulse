MP-41 is complete. The offline build reconciles **50,712 feed rows into 575 district tuples and 2,544 market tuples**. It preserves all **125 pilot district IDs and 268 pilot market IDs**, including Ahmedgarh’s Sangrur source tuple and its Malerkotla display correction. The default pilot replay matched all **2,558** Sunday golden files byte for byte. [Continuation summary](evidence/sessions/20261206-192611-build-mp41-places-resume.md) · [Evidence index](EVIDENCE.md)

The district pass confirmed **568 LGD identities**, held **4** for disambiguation and held **3** for missing exact evidence. In descending feed-row order, the seven pending tuples are Delhi (242), Bengaluru (90), Fatehgarh (64), West District in Tripura (40), Lakhimpur in Uttar Pradesh (34), Nagaon (23) and Chhapra (6). [Pending reasons](config/geo/national-coverage.md#pending-district-identities)

### Coverage by state and UT

The anchor column counts observed districts. Malerkotla adds one separately retained pilot anchor. The 123 own market points comprise **121 locality points and two OSM market sites**. [Full coverage, including LGD, reviewed Hindi, channel and endpoint review counts](config/geo/national-coverage.md)

| State or UT | Districts confirmed / observed | Anchors | Markets | Own point | Fallback | Neither |
|---|---:|---:|---:|---:|---:|---:|
| Andaman and Nicobar Islands | 1/1 | 0 | 2 | 0 | 0 | 2 |
| Andhra Pradesh | 27/27 | 0 | 193 | 0 | 0 | 193 |
| Arunachal Pradesh | 0/0 | 0 | 0 | 0 | 0 | 0 |
| Assam | 6/7 | 0 | 12 | 0 | 0 | 12 |
| Bihar | 26/27 | 0 | 39 | 0 | 0 | 39 |
| Chandigarh | 1/1 | 0 | 1 | 0 | 0 | 1 |
| Chhattisgarh | 30/30 | 0 | 88 | 0 | 0 | 88 |
| Dadra and Nagar Haveli and Daman and Diu | 0/0 | 0 | 0 | 0 | 0 | 0 |
| Delhi | 0/1 | 0 | 7 | 0 | 0 | 7 |
| Goa | 2/2 | 0 | 2 | 0 | 0 | 2 |
| Gujarat | 29/29 | 0 | 149 | 0 | 0 | 149 |
| Haryana | 21/21 | 0 | 87 | 0 | 0 | 87 |
| Himachal Pradesh | 9/9 | 0 | 25 | 0 | 0 | 25 |
| Jammu and Kashmir | 11/11 | 0 | 14 | 0 | 0 | 14 |
| Jharkhand | 0/0 | 0 | 0 | 0 | 0 | 0 |
| Karnataka | 30/31 | 0 | 125 | 0 | 0 | 125 |
| Keralam | 14/14 | 0 | 255 | 0 | 0 | 255 |
| Ladakh | 0/0 | 0 | 0 | 0 | 0 | 0 |
| Lakshadweep | 0/0 | 0 | 0 | 0 | 0 | 0 |
| Madhya Pradesh | 55/55 | 50 | 316 | 74 | 222 | 20 |
| Maharashtra | 34/34 | 0 | 266 | 0 | 0 | 266 |
| Manipur | 5/5 | 0 | 5 | 0 | 0 | 5 |
| Meghalaya | 2/2 | 0 | 3 | 0 | 0 | 3 |
| Mizoram | 0/0 | 0 | 0 | 0 | 0 | 0 |
| Nagaland | 6/6 | 0 | 7 | 0 | 0 | 7 |
| Odisha | 30/30 | 0 | 87 | 0 | 0 | 87 |
| Puducherry | 1/1 | 0 | 1 | 0 | 0 | 1 |
| Punjab | 19/20 | 8 | 78 | 10 | 31 | 37 |
| Rajasthan | 34/34 | 0 | 126 | 0 | 0 | 126 |
| Sikkim | 0/0 | 0 | 0 | 0 | 0 | 0 |
| Tamil Nadu | 37/37 | 0 | 197 | 0 | 0 | 197 |
| Telangana | 30/30 | 0 | 97 | 0 | 0 | 97 |
| Tripura | 7/8 | 0 | 29 | 0 | 0 | 29 |
| Uttar Pradesh | 72/73 | 66 | 243 | 39 | 185 | 19 |
| Uttarakhand | 7/7 | 0 | 23 | 0 | 0 | 23 |
| West Bengal | 22/22 | 0 | 67 | 0 | 0 | 67 |
| **Total** | **568/575** | **124** | **2,544** | **123** | **438** | **1,983** |

### Ten weakest reporting jurisdictions

This ranking uses the confirmed-district share first and market endpoint coverage second. Seven jurisdictions had no observations. [Ranking method and counts](config/geo/national-coverage.md#ten-weakest-reporting-jurisdictions)

| Jurisdiction | Main gap |
|---|---|
| Delhi | The raw district label is ambiguous. All 7 markets lack a point or fallback. |
| Assam | Nagaon lacks an exact cached district label. All 12 markets lack a point or fallback. |
| Tripura | West District produced a state mismatch. All 29 markets lack a point or fallback. |
| Punjab | Fatehgarh lacks an exact district join. 37 of 78 markets lack a point or fallback. |
| Bihar | Chhapra lacks an exact district join. All 39 markets lack a point or fallback. |
| Karnataka | Bengaluru is ambiguous at district level. All 125 markets lack a point or fallback. |
| Uttar Pradesh | Lakhimpur produced a state mismatch. 19 of 243 markets lack a point or fallback. |
| Tamil Nadu | All district identities are confirmed. All 197 markets lack a point or fallback. |
| Maharashtra | All district identities are confirmed. All 266 markets lack a point or fallback. |
| Rajasthan | All district identities are confirmed. All 126 markets lack a point or fallback. |

### What farmers will see

The live pilot continues to use its existing release. In the nationwide views, eligible quotes can appear as dated gross prices when geography or channel is unresolved. Distance remains unknown when an endpoint is missing. A district fallback is labelled approximate. **520 channels remain unknown.** The source descriptors identify **1,836 APMC wholesale**, **178 Uzhavar Sandhai direct retail** and **4 Rythu Bazar direct retail** markets. Six other pilot wholesale decisions retain their prior evidence. Fees remain unknown outside the **256 dated Madhya Pradesh and Uttar Pradesh pilot cases**. All surveyed gates and rights to trade remain null. [Channel and fee contract](docs/adr/0011-nationwide-registry-and-bundle.md) · [Owner review queue](config/geo/national-owner-review.csv)

### Verification and open evidence

- **Passed:** 216 pipeline tests, 36 geography tests, 37 CI tests and the Ruby capture workflow check. Two network-blocked CLI rebuilds matched all ten workspace outputs. The generated data totals **7,330,349 bytes**, or **645,454 bytes** with each file gzipped.
- **Skipped:** One optional CloudFormation lint check because `cfn-lint` is absent.
- **Distance audit:** The first cached point per item gives a **15.69 km** median, with **36/123** over 20 km and **12/123** over 30 km. Last-point and farthest-point selection yield the maintainer’s **31%** and **11%** thresholds respectively. The original selection rule is missing for the 24 multi-point items. Every pass finds the Damoh and Rajgarh outliers at **247.46 km** and **229.28 km**. Wikidata district points remain candidate evidence. [Distance audit](config/geo/national-coverage.md#wikidata-distance-check)
- **Outside the verified scope:** MP-40 has no successful live settlement responses after the recorded refusals. Synthetic refreshes verified that reviewed anchors and exact settlement points can fill a rebuild while retaining IDs. The MP-36 merge implementation is absent from this checkout. The fixture verified that the blocked historical row and valid daily row resolve to the same canonical lot key. Haryana’s historical onion hold still covers **71 rows across 50 markets**, including **67 rows outside the two conflicting markets**. [Offline regressions](scripts/geo/tests/test_places.py) · [Backlog](docs/backlog.md#nationwide-release-candidate)

### Sources and rollback

The About manifest credits **LGD** for the roster and code system reviewed on 6 December, **Wikidata** structured data from 6 December under **CC0 1.0**, and **© OpenStreetMap contributors** for Nominatim results from 30 November under **ODbL 1.0**. The standalone LGD district extract and its licence remain unverified. [About source manifest](config/geo/national-sources.json)

To roll back, re-pin the previous registry and geography revisions independently. Retain the raw receipts, caches and allocated IDs, discard the derived nationwide output, then replay affected dates and rerun the Sunday golden. If the nationwide candidate has shipped, restore the last complete published release.