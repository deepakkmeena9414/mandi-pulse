# Commodity and jurisdiction review · 6 December 2026

The four dated captures contain 50,712 feed rows, 2,301 exact label/feed/state scopes and 278 labels. Each observation remains attached to its source, including the two feeds' separate reports for 29 November. A label counts as admitted if any observed scope is comparable, otherwise pending if any is pending, otherwise excluded. Row totals count all original rows within each scope. A comparable scope still requires individual price screening.

## Dispositions

| Disposition | Labels, before → after | Scopes, before → after | Raw rows, before → after |
|---|---|---|---|
| Admitted | 119 → 110 | 1,211 → 1,760 | 39,471 → 41,817 |
| Excluded | 41 → 41 | 89 → 89 | 1,049 → 1,049 |
| Pending | 118 → 127 | 1,001 → 452 | 10,192 → 7,846 |
| Total | 278 → 278 | 2,301 → 2,301 | 50,712 → 50,712 |

[Labels](labels.csv) reconcile disposition counts and row totals. [Scopes](scopes.csv) identify the dates, raw and screened samples, evidence class, reference and final reason. [Owner review](owner-review.csv) includes 314 Hindi name tasks and a unit task for each pending scope. [Market conflicts](market-conflicts.csv) preserves exact dated source tuples, original triples and the comparison that triggered review.

## Reproduce

Run `python3 -m scripts.explore.roster_census --output DIRECTORY` from the repository root with the four original [audit captures](../../../docs/03-nationwide-plan.md#audit) present. The command verifies all four SHA-256 fingerprints and arrival dates, recalculates the decisions, resolves each observed state and commodity on every reported day and writes all four CSVs. A mismatch with the reviewed registry fails the build. The explicit `--apply-review` option writes reviewed decisions to the commodity registry. New dates, codes, labels and states require a new inventory review. No unobserved scope has a decision.

## Unit review

1. **Screens.** Keep raw row, day and market counts and raw modal extrema. Within each feed/date collapse equivalent triples for the exact seven-field business key. Withhold every version of a conflicting key, negative prices, inverted ranges and modals below 100. Only surviving lots contribute to any median, independent market count or agreement test. Markets are exact district/market tuples within a state. The historical Haryana onion raw median was 3,050 across 50 reporting markets. The screened median is 3,100. The two measures answer different questions.
2. **Vetoes.** Retain count, head, bundle, volume, mixed-pack and unidentified-form decisions, including mature coconut. The earlier review identified count reporting for ripe banana in Andhra Pradesh, Maharashtra, Tamil Nadu, Uttar Pradesh and West Bengal and for orange in Tamil Nadu, Uttar Pradesh and West Bengal. Only Tamil Nadu reported orange among those three in this audit. Apply these holds to both feeds where observed. A documented trade category, by itself, supplies no price denominator.
3. **National price policy.** The 2026–27 Cabinet MSP and sugarcane FRP announcements establish per-quintal trading evidence for the mapped raw commodity. The 26 exact mappings and their published benchmarks are in [unit-rules.json](unit-rules.json). The map covers common and Grade A paddy, whole notified pulses, oilseeds, cereals, raw cotton and jute, copra and cane. Sunflower seed and nigerseed (Gurellu) are themselves the notified oilseeds. Groundnut and raw groundnut pods map to in-shell groundnut. Varieties such as yellow soyabean and medium-staple cotton document the raw trade form. The benchmark supplies a scale check, with the first notified grade used where the table has several. It conveys no procurement entitlement or promised market price. The fine/superfine/Grade A label is raw paddy. Its 42 quotes come from 25 mandis across Andhra Pradesh and Telangana. Their screened medians are 2,461 and 2,500 against the Grade A notification of 2,461. Oil, flour, split dal, planting seed, cotton lint, milled rice and basmati receive no automatic mapping.
4. **Replicated breadth.** A state needs two screened markets on one feed to supply a vote. When both feeds replicate, take the one with more screened markets, then more screened lots, then historical on an exact tie. Remove a state's vote if its replicated feed medians conflict beyond the band. A category-vetoed state or a feed/state on a market hold supplies no witness. Compare each vote with the median of other states' votes. For sparse samples (one market or fewer than three screened lots), require both observed extrema inside the band. Find the largest group of supporting states with highest median ≤3 times lowest, inside the band around the all-vote median. Three distinct states are required. This prevents a single high-volume jurisdiction, overlapping feeds or two separated price clusters from establishing a label. `breadth_states` lists the witnesses. Tied groups are enumerated from the lower median.
5. **Apply the label to observed scopes.** Compare the local screened median to the median of the other replicated states' votes, including both feeds once per state. A sparse scope must pass with every screened price. Policy labels must also pass against the notification benchmark, which is the sole reference when no independent peer exists. A failing scope stays pending for `state_price_divergence`. An empty screened sample stays pending. After those checks, a greater-than-band difference from the other locally replicated feed is a cross-feed conflict. A peer state's volume or a different feed's pooled-row disagreement never vetoes a scope. The `peer_median` and `peer_state_median` columns describe screened same-feed peers for inspection. `reference` is the value used for the decision.
6. **Market evidence.** Scan the entire raw audit across dates, codes, states and feeds, requiring identical date, exact commodity, variety and grade to pair distinct markets. Flag any exact nontrivial power-of-ten scaling of the complete positive-modal triple, including flat triples. Separately flag a modal strictly beyond tenfold of its screened feed/state/label median when at least five raw markets reported. Rejected rows remain visible as negative evidence. A surviving tenfold outlier holds its scope. Other scaled matches require at least two *other* local market medians within the evidence band and agreement with the median of those other markets. This accounts for common round prices across distant mandis. If only a quarantined signal remains and fewer than two screened local markets report, hold the scope for corroboration. Punjab daily garlic has one Patti quote of 1 and two dates at Tanda Urmur at 16,000. Its sole screened market cannot resolve the conflicting market signal. No price is converted.

## Sensitivity

A factor of three permits substantial regional variation while leaving an order-of-magnitude discrepancy outside the band. Two markets make one local vote independent of repeated lots at one mandi. Three agreeing jurisdictions require corroboration beyond a pair, while five can lose support for seasonal crops in a three-day window. Each alternative below reruns the complete review with only the stated parameter changed, including local corroboration of scaled triples. Changes count actual disposition flips in either direction, weighted by all original rows in each scope. Reproduce the table with `python3 -m scripts.explore.roster_census --sensitivity`.

| Band | Breadth | Admitted scopes | Admitted rows | Changed scopes | Changed rows | New admissions, scopes / rows | New holds, scopes / rows |
|---|---|---|---|---|---|---|---|
| 3 | 3 | 1760 | 41817 | 0 | 0 | 0 / 0 | 0 / 0 |
| 2.5 | 3 | 1691 | 40346 | 69 | 1471 | 0 / 0 | 69 / 1471 |
| 4 | 3 | 1812 | 42983 | 52 | 1166 | 52 / 1166 | 0 / 0 |
| 3 | 2 | 1846 | 43113 | 86 | 1296 | 86 / 1296 | 0 / 0 |
| 3 | 5 | 1522 | 37511 | 238 | 4306 | 0 / 0 | 238 / 4306 |

## Pending reasons

The label column assigns each wholly pending label to its most frequent reason by raw row count, breaking ties alphabetically. Scope and row columns include pending scopes of partially admitted labels. Market names are retained on each scope and grouped here under one reason.

| Reason | Labels, before → after | Scopes, before → after | Rows, before → after |
|---|---|---|---|
| bunch_or_weight_unresolved | 8 → 8 | 66 → 77 | 1,661 → 2,000 |
| count_or_weight_unresolved | 1 → 1 | 21 → 22 | 1,546 → 1,559 |
| cross_feed_conflict | 0 → 0 | 31 → 0 | 1,421 → 0 |
| insufficient_local_markets | 49 → 0 | 673 → 0 | 958 → 0 |
| insufficient_peer_markets | 43 → 0 | 84 → 0 | 1,717 → 0 |
| insufficient_replicated_breadth | 0 → 101 | 0 → 250 | 0 → 2,022 |
| loose_flower_unit_unverified | 3 → 3 | 6 → 6 | 13 → 13 |
| market_unit_conflict | 0 → 0 | 0 → 12 | 0 → 323 |
| no_corroborated_peer | 0 → 0 | 1 → 0 | 13 → 0 |
| no_screened_quotes | 0 → 4 | 0 → 11 | 0 → 27 |
| revision_sensitive | 0 → 0 | 1 → 0 | 3 → 0 |
| state_price_divergence | 4 → 0 | 98 → 51 | 2,740 → 1,753 |
| trade_form_unidentified | 8 → 8 | 13 → 13 | 40 → 40 |
| trade_weight_unverified | 2 → 2 | 7 → 9 | 80 → 106 |
| unresolved_market_replication | 0 → 0 | 0 → 1 | 0 → 3 |

## Jurisdictions

All 36 English picker names were checked by character count. Delhi keeps the source alias `NCT of Delhi`. The two longest UT names retain their official wording and need wrapping at 320 px. The denominator is every observed row in the state. A dash indicates zero observations.

| State or UT | Name length | All rows | Admitted rows, before → after | Admitted share, before → after |
|---|---|---|---|---|
| Andaman and Nicobar Islands | 27 | 41 | 12 → 24 | 29.3% → 58.5% |
| Andhra Pradesh | 14 | 499 | 439 → 453 | 88.0% → 90.8% |
| Arunachal Pradesh | 17 | 0 | 0 → 0 | — |
| Assam | 5 | 293 | 226 → 281 | 77.1% → 95.9% |
| Bihar | 5 | 219 | 158 → 211 | 72.1% → 96.3% |
| Chandigarh | 10 | 28 | 0 → 28 | 0.0% → 100.0% |
| Chhattisgarh | 12 | 433 | 361 → 381 | 83.4% → 88.0% |
| Dadra and Nagar Haveli and Daman and Diu | 40 | 0 | 0 → 0 | — |
| Delhi | 5 | 242 | 97 → 120 | 40.1% → 49.6% |
| Goa | 3 | 15 | 0 → 12 | 0.0% → 80.0% |
| Gujarat | 7 | 1379 | 1,173 → 1,190 | 85.1% → 86.3% |
| Haryana | 7 | 1190 | 941 → 1,042 | 79.1% → 87.6% |
| Himachal Pradesh | 16 | 630 | 499 → 566 | 79.2% → 89.8% |
| Jammu and Kashmir | 17 | 134 | 104 → 121 | 77.6% → 90.3% |
| Jharkhand | 9 | 0 | 0 → 0 | — |
| Karnataka | 9 | 1044 | 893 → 914 | 85.5% → 87.5% |
| Keralam | 7 | 2742 | 2,443 → 2,414 | 89.1% → 88.0% |
| Ladakh | 6 | 0 | 0 → 0 | — |
| Lakshadweep | 11 | 0 | 0 → 0 | — |
| Madhya Pradesh | 14 | 4043 | 3,319 → 3,676 | 82.1% → 90.9% |
| Maharashtra | 11 | 2845 | 2,308 → 2,623 | 81.1% → 92.2% |
| Manipur | 7 | 74 | 65 → 66 | 87.8% → 89.2% |
| Meghalaya | 9 | 30 | 7 → 27 | 23.3% → 90.0% |
| Mizoram | 7 | 0 | 0 → 0 | — |
| Nagaland | 8 | 36 | 17 → 26 | 47.2% → 72.2% |
| Odisha | 6 | 1005 | 973 → 997 | 96.8% → 99.2% |
| Puducherry | 10 | 2 | 0 → 2 | 0.0% → 100.0% |
| Punjab | 6 | 1080 | 877 → 947 | 81.2% → 87.7% |
| Rajasthan | 9 | 1005 | 896 → 895 | 89.2% → 89.1% |
| Sikkim | 6 | 0 | 0 → 0 | — |
| Tamil Nadu | 10 | 26258 | 19,564 → 20,057 | 74.5% → 76.4% |
| Telangana | 9 | 1285 | 1,117 → 1,179 | 86.9% → 91.8% |
| Tripura | 7 | 386 | 255 → 315 | 66.1% → 81.6% |
| Uttar Pradesh | 13 | 2400 | 1,762 → 1,912 | 73.4% → 79.7% |
| Uttarakhand | 11 | 459 | 264 → 456 | 57.5% → 99.3% |
| West Bengal | 11 | 915 | 701 → 882 | 76.6% → 96.4% |

## Potato, tomato, onion, wheat and paddy by state

Each cell gives admitted rows before → after, followed by all rows across both feeds. The difference is pending for these crops. A dash means no observations. The three exact paddy labels remain separate.

| State or UT | Potato | Tomato | Onion | Wheat | Paddy(Common) | Paddy(Basmati) | Paddy(Fine/Superfine/Grade A) |
|---|---|---|---|---|---|---|---|
| Andaman and Nicobar Islands | — | — | — | — | — | — | — |
| Andhra Pradesh | 0 → 1 / 1 | 23 → 23 / 23 | 3 → 4 / 4 | — | 151 → 151 / 151 | — | 18 → 18 / 18 |
| Assam | 17 → 17 / 17 | 14 → 14 / 14 | 14 → 14 / 14 | — | — | — | — |
| Bihar | 0 → 42 / 42 | 10 → 11 / 11 | 48 → 48 / 48 | — | — | — | — |
| Chandigarh | 0 → 2 / 2 | 0 → 1 / 1 | 0 → 2 / 2 | — | — | — | — |
| Chhattisgarh | 9 → 9 / 9 | 6 → 6 / 6 | 7 → 7 / 7 | 0 → 4 / 4 | 150 → 151 / 151 | — | — |
| Delhi | 5 → 5 / 5 | 3 → 3 / 3 | 5 → 5 / 5 | 4 → 4 / 4 | 3 → 3 / 3 | — | — |
| Goa | 0 → 2 / 2 | — | 0 → 2 / 2 | — | — | — | — |
| Gujarat | 0 → 41 / 41 | 37 → 37 / 37 | 35 → 36 / 36 | 88 → 88 / 88 | 28 → 28 / 28 | — | — |
| Haryana | 0 → 98 / 98 | 68 → 68 / 68 | 82 → 11 / 82 | — | 5 → 5 / 5 | 31 → 31 / 31 | — |
| Himachal Pradesh | 30 → 30 / 30 | 19 → 19 / 19 | 27 → 27 / 27 | — | — | — | — |
| Jammu and Kashmir | 6 → 6 / 6 | 3 → 3 / 3 | 5 → 5 / 5 | — | — | — | — |
| Karnataka | 23 → 23 / 23 | 26 → 27 / 27 | 24 → 24 / 24 | 15 → 15 / 15 | 51 → 51 / 51 | — | — |
| Keralam | 0 → 69 / 69 | 62 → 62 / 62 | 107 → 107 / 107 | — | 2 → 2 / 2 | — | — |
| Madhya Pradesh | 80 → 80 / 80 | 0 → 77 / 77 | 123 → 123 / 123 | 568 → 568 / 568 | 374 → 374 / 374 | — | — |
| Maharashtra | 0 → 53 / 53 | 83 → 83 / 83 | 115 → 115 / 115 | 119 → 119 / 119 | 29 → 33 / 33 | — | — |
| Manipur | 5 → 5 / 5 | — | 5 → 5 / 5 | — | 6 → 6 / 6 | — | — |
| Meghalaya | 3 → 3 / 3 | 0 → 1 / 1 | 0 → 1 / 1 | — | — | — | — |
| Nagaland | 0 → 1 / 1 | 0 → 1 / 1 | — | — | — | — | — |
| Odisha | 45 → 45 / 45 | 122 → 122 / 122 | 47 → 47 / 47 | — | — | — | — |
| Puducherry | — | — | — | — | 0 → 2 / 2 | — | — |
| Punjab | 0 → 73 / 73 | 37 → 37 / 37 | 74 → 74 / 74 | 0 → 2 / 2 | 5 → 6 / 6 | 10 → 10 / 10 | — |
| Rajasthan | 37 → 37 / 37 | 33 → 33 / 33 | 32 → 33 / 33 | 73 → 75 / 75 | 5 → 5 / 5 | 2 → 2 / 2 | — |
| Tamil Nadu | 0 → 0 / 602 | 642 → 642 / 642 | 675 → 675 / 675 | — | 11 → 11 / 11 | — | — |
| Telangana | 50 → 50 / 50 | 62 → 62 / 62 | 39 → 39 / 39 | 0 → 1 / 1 | 53 → 53 / 53 | — | 24 → 24 / 24 |
| Tripura | 45 → 45 / 45 | 0 → 22 / 27 | 15 → 16 / 16 | — | — | — | — |
| Uttar Pradesh | 0 → 155 / 155 | 71 → 71 / 71 | 54 → 54 / 54 | 249 → 249 / 249 | 541 → 541 / 541 | 98 → 98 / 98 | — |
| Uttarakhand | 0 → 25 / 25 | 23 → 23 / 23 | 22 → 22 / 22 | 0 → 1 / 1 | 9 → 9 / 9 | 0 → 3 / 3 | — |
| West Bengal | 0 → 119 / 119 | 68 → 68 / 68 | 91 → 91 / 91 | 14 → 14 / 14 | 9 → 9 / 9 | — | — |

## Pilot coverage

The original roster admitted 59 of the 73 observed pilot scopes (3,907 rows). All 73 observed feed/state/crop scopes in the live pilot basket are comparable after review. They contain 4,254 original rows. The 17 empty combinations have no decision. Each entry gives admitted rows before → after / observed rows. The picker retains the exact pilot names in both languages.

| Pilot crop | MP daily | MP historical | Punjab daily | Punjab historical | UP daily | UP historical |
|---|---|---|---|---|---|---|
| Common paddy | 85 → 85 / 85 | 289 → 289 / 289 | 0 → 1 / 1 | 5 → 5 / 5 | 135 → 135 / 135 | 406 → 406 / 406 |
| Wheat | 87 → 87 / 87 | 481 → 481 / 481 | — | 0 → 2 / 2 | 38 → 38 / 38 | 211 → 211 / 211 |
| Maize | 102 → 102 / 102 | 385 → 385 / 385 | — | — | 5 → 5 / 5 | 28 → 28 / 28 |
| Cotton | 60 → 60 / 60 | 67 → 67 / 67 | — | 2 → 2 / 2 | — | 3 → 3 / 3 |
| Pearl millet | 13 → 13 / 13 | 37 → 37 / 37 | — | — | 15 → 15 / 15 | 70 → 70 / 70 |
| Potato | 4 → 4 / 4 | 76 → 76 / 76 | 0 → 6 / 6 | 0 → 67 / 67 | 0 → 36 / 36 | 0 → 119 / 119 |
| Soybean | 30 → 30 / 30 | 250 → 250 / 250 | — | — | 0 → 1 / 1 | 3 → 3 / 3 |
| Basmati paddy | — | — | 3 → 3 / 3 | 7 → 7 / 7 | 24 → 24 / 24 | 74 → 74 / 74 |
| Onion | 9 → 9 / 9 | 114 → 114 / 114 | 8 → 8 / 8 | 66 → 66 / 66 | 11 → 11 / 11 | 43 → 43 / 43 |
| Tomato | 0 → 7 / 7 | 0 → 70 / 70 | 5 → 5 / 5 | 32 → 32 / 32 | 19 → 19 / 19 | 52 → 52 / 52 |
| Whole Bengal gram | 12 → 12 / 12 | 170 → 170 / 170 | — | — | — | — |
| Mustard | 10 → 10 / 10 | 88 → 88 / 88 | — | — | 5 → 5 / 5 | 25 → 25 / 25 |
| Green ginger | 3 → 3 / 3 | 23 → 23 / 23 | 3 → 3 / 3 | 27 → 27 / 27 | 7 → 7 / 7 | 33 → 33 / 33 |
| Radish | 0 → 2 / 2 | 0 → 17 / 17 | 5 → 5 / 5 | 57 → 57 / 57 | 3 → 3 / 3 | 11 → 11 / 11 |
| Carrot | 0 → 1 / 1 | 16 → 16 / 16 | 5 → 5 / 5 | 50 → 50 / 50 | 0 → 3 / 3 | 0 → 15 / 15 |

## Market conflicts

The [complete list](market-conflicts.csv) contains one line per exact dated market/lot/feed/triple hit, with separate flags when both tests match. Each `scaled_partners` entry gives feed, state, district, market, minimum, modal and maximum for a matching quote. A single ordinary rounded quote may match several other mandis. All screened tenfold outliers and unresolved scaled quotes below require MP-41 to resolve the source identities, verify the units and narrow statewide holds to disjoint registered market decisions. Broader category vetoes continue to apply.

| Feed | State | Exact label | Local market(s) to resolve | Current decision |
|---|---|---|---|---|
| historical | Gujarat | Bhindi(Ladies Finger) | Talalagir APMC | market_unit_conflict |
| historical | Keralam | Bitter gourd | Omalloor Market | market_unit_conflict |
| historical | Uttar Pradesh | Brinjal | Khandhla APMC | market_unit_conflict |
| historical | Punjab | Capsicum | Patti APMC | market_unit_conflict |
| historical | Madhya Pradesh | Chili Red | Kailaras APMC | market_unit_conflict |
| historical | Uttar Pradesh | Cucumbar(Kheera) | Khandhla APMC | market_unit_conflict |
| historical | Punjab | Methi(Leaves) | Patti APMC | bunch_or_weight_unresolved |
| historical | Haryana | Onion | Rania APMC &#124; Rania(Jiwan nagar) APMC | market_unit_conflict |
| daily | Rajasthan | Onion Green | Jalore APMC | market_unit_conflict |
| historical | Rajasthan | Onion Green | Jalore APMC | market_unit_conflict |
| historical | Punjab | Pea Pod/Pea Cod/हरी मटर | Patti APMC | market_unit_conflict |
| historical | Karnataka | Tender Coconut | T. Narasipura APMC | per_count |
| historical | Uttar Pradesh | Turmeric | Ghaziabad APMC &#124; Puranpur APMC | market_unit_conflict |
| historical | Punjab | Turnip | Patti APMC | market_unit_conflict |

Punjab daily garlic also requires MP-41 review of Patti APMC and independent corroboration beyond Tanda Urmur APMC. The Patti signal itself fails the price floor.


| Hit disposition | Dated records |
|---|---|
| corroborated_locally | 74 |
| hold_scope | 18 |
| row_quarantined | 102 |


| Exact label | Power-of-ten hits | Tenfold state outliers | Distinct hit records |
|---|---|---|---|
| Ashgourd | 0 | 2 | 2 |
| Banana | 0 | 2 | 2 |
| Bhindi(Ladies Finger) | 0 | 4 | 4 |
| Bitter gourd | 0 | 2 | 2 |
| Brinjal | 2 | 2 | 4 |
| Cabbage | 5 | 1 | 6 |
| Capsicum | 0 | 1 | 1 |
| Carrot | 3 | 1 | 3 |
| Cauliflower | 0 | 3 | 3 |
| Chili Red | 0 | 3 | 3 |
| Coriander(Leaves) | 0 | 8 | 8 |
| Cucumbar(Kheera) | 4 | 2 | 5 |
| Garlic | 3 | 1 | 4 |
| Green Chilli | 0 | 3 | 3 |
| Methi(Leaves) | 3 | 13 | 14 |
| Onion | 2 | 7 | 7 |
| Onion Green | 15 | 3 | 18 |
| Pea Pod/Pea Cod/हरी मटर | 0 | 1 | 1 |
| Potato | 12 | 8 | 17 |
| Raddish | 28 | 16 | 41 |
| Ridgeguard(Tori) | 7 | 3 | 8 |
| Spinach | 0 | 15 | 15 |
| Tender Coconut | 3 | 1 | 4 |
| Tomato | 3 | 6 | 8 |
| Turmeric | 2 | 0 | 2 |
| Turnip | 0 | 2 | 2 |
| Wild Cucumber | 7 | 0 | 7 |

## Names

English names use familiar Indian trade terms. The pilot's fifteen English and Hindi names and all Hindi review flags are retained. The previous spelling review used NBO, the Ministry of Cooperation and DES for state or commodity terminology. The owner sheet distinguishes previously reviewed names from proposals. This pass verified the accessible sources below. It did not repeat the Hindi language review.

## Public source checks

Each retained reference returned readable content on 6 December 2026. Status is the final HTTP response. Prices in the official tables document the denominator and supply the benchmarks in the exact-label map.

| Checked | HTTP status | What was read |
|---|---|---|
| 2026-12-06 | HTTP 200 | Rupees per quintal in the wholesale potato tables. [NHB potato market report, tables 4.1–4.3](https://www.nhb.gov.in/statistics/Reports/Potato%20for%20November%2C%202019.pdf#page=6) |
| 2026-12-06 | HTTP 200 | With-husk coconut per 1,000 and without-husk coconut per quintal. [Keralam district coconut bulletin](https://www.ecostat.kerala.gov.in/data-subset/534) |
| 2026-12-06 | HTTP 200 | The 14 kharif crops and grade-specific per-quintal prices. [Cabinet MSP decision for kharif 2026–27](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2260618&lang=2&reg=3) |
| 2026-12-06 | HTTP 200 | Wheat, barley, gram, masur, rapeseed/mustard and safflower. [Cabinet MSP decision for rabi 2026–27](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2173567&lang=2&reg=3) |
| 2026-12-06 | HTTP 200 | Consolidated kharif, rabi and commercial-crop tables, including jute and both copra forms. [Government of India per-quintal MSP tables](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2269182&lang=2&reg=48) |
| 2026-12-06 | HTTP 200 | ₹365 per quintal at 10.25% basic recovery. [Cabinet sugarcane FRP decision for 2026–27](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2258113&lang=2&reg=3) |
| 2026-12-06 | HTTP 200 | Official state directory resource, redirected to the www host. [LGD states dataset](https://data.gov.in/resource/local-government-directory-lgd-states) |
| 2026-12-06 | HTTP 200 | State/UT and LGD code table for rural jurisdictions. [SBM-G dashboard](https://sbm.gov.in/sbmgdashboard_apr2026/statesdashboard.aspx) |
| 2026-12-06 | HTTP 200 | India subdivision codes. [Unicode CLDR chart](https://www.unicode.org/cldr/charts/46/supplemental/territory_subdivisions.html) |
| 2026-12-06 | HTTP 200 | The legal English name Keralam. [Ministry of Home Affairs, name-change Act](https://mha.gov.in/files/acts_rules_documets/KeralaAlterationnameAct2026.pdf) |
| 2026-12-06 | HTTP 200 | The Hindi spelling केरलम. [PIB Hindi release](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2232204&lang=1&reg=1) |
| 2026-12-06 | HTTP 200 | The marketing schedule pairs local and English crop names, including Bhindi. [Himachal Pradesh marketing Act, schedule](https://agriculture.hp.gov.in/wp-content/uploads/2022/03/Marketing-Act.pdf#page=61) |

Removed references from the preceding census after checking their original URLs:

| Previous document | Checked | Response and disposition |
|---|---|---|
| NIC Agmarknet data-entry manual | 2026-12-06 | HTTP 200 served the Agmarknet application shell. Removed the manual citation. |
| eNAM quality-control PDF | 2026-12-06 | HTTP 200 served the HTML portal. Removed the annex citation. |
| DILRMP state table | 2026-12-06 | Redirect ended at HTTP 200 on the login page. Removed the dashboard citation. |
| DES Agricultural Prices in India 2025 | 2026-12-06 | Request timed out before an HTTP response. Removed the citation and retained the earlier mixed-unit holds. |
| NBO Hindi state table | 2026-12-06 | Direct request timed out before an HTTP response. The indexed copy displayed the Hindi table. Removed the live citation. |
| Ministry of Cooperation Hindi annex | 2026-12-06 | TLS certificate verification failed before an HTTP response. Removed the citation. |

Both audited feeds omit row units. The source checks and frozen observations support roster decisions only for the stated scope. The rolling inventory and field verification remain release work.
