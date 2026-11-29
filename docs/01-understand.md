# Mandi Pulse · Understand

**Decision on 29 November 2026 — use the API for a Punjab price-comparison pilot. A farmer-facing “sell here today” recommendation needs more evidence.** On the same Sunday, two mandis in neighbouring districts reported Grade A radish at ₹1,200 and ₹1,700 per quintal. That leaves ₹500 per quintal to cover extra costs. The feed supplies neither a firm bid for the farmer’s lot nor the cost of taking it to either mandi.

## Problem statement

Can a farmer improve the proceeds from a sale by taking the same lot to another reachable mandi on the same day? The first test is whether two markets quote different modal prices for the same crop, variety and grade. The economic test is whether the difference survives transport, fees, losses and the time needed to reach a buyer. A single day can establish that a gap exists. How often it occurs, how farmers normally choose a market, and whether an app already calculates the net gain are **unverified**. eNAM already documents nearby mandi prices and directions within 100 km. [eNAM farmer app guide, p. 12](https://enam.gov.in/web/docs/eNAMMobileApp.pdf)

## Who the user is

The intended user is a farmer with a harvest ready, a known load size and a choice of destinations before departure. Their comparison starts at the farm. It needs an attainable price for their lot at each mandi, the additional round-trip cost and the time each market will accept arrivals. Willingness to change destination is **unverified**.

## Data source facts

The Directorate of Marketing and Inspection publishes *Current Daily Price of Various Commodities from Various Markets (Mandi)* on data.gov.in. We used the supplied public sample key against resource `9ef84268-d588-465a-a308-a864a43d0070` with `format=json`. The endpoint reported version `2.2.0`. [OGD catalogue](https://data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi) · [First successful response](../data/samples/02-national-retry.json)

- **Window and coverage.** The 28 serial resource requests ran from 15:11:30 to 15:14:15 UTC on 29 November (20:41:30–20:44:15 IST). All 25 successful resource responses carried the same `updated_date` of 11:00:42 UTC. The unfiltered total was **7,995**. An exact national date filter for 29 November also reported **7,995**. The previous day returned **0**. Both ends of a keyword date sort returned 29 November. The measured arrival-date range was **29–29 November 2026**. [Request log](../data/samples/requests.csv) · [Exact-date total](../data/samples/024-date-today-0.json) · [Previous-day probe](../data/samples/025-date-yesterday-0.json)
- **Paging.** The largest request was `limit=1000`. The largest response contained **10** rows and echoed `limit=10`. Offsets 0, 10, 20 and onward returned the three state totals in 15 pages. The state tails contained 3, 9 and 9 rows respectively. National offset 7,990 returned the last 5. A request for 3 exact Punjab potato records returned 3. This is the observed ceiling for this key and run. [Page log](../data/samples/requests.csv)
- **Filters.** Both `filters[state.keyword]=Punjab` and `filters[state]=Punjab` reported 63 and returned the same first 10 records. In Punjab, bare `filters[commodity]=Wheat` returned 0. Bare `Potato` matched six rows including one **Sweet Potato**. The exact `filters[commodity.keyword]=Potato` reported five. Use exact commodity labels when comparing prices. [Bare potato response](../data/samples/023-potato-0.json) · [Exact potato response](../data/samples/028-exact-potato-0.json)
- **Errors and retries.** The initial national request returned HTTP 429 with “Rate limit exceeded” and no Retry-After header. The identical request succeeded 31 seconds later. Two sorts on plain `arrival_date` returned HTTP 200 with body `status=error` and embedded status 400. Both sorts on `arrival_date.keyword` succeeded. The field’s strings are day-first, so a keyword sort alone would be unreliable across months. The exact-date totals above establish the range here. The run had one HTTP retry and no transport failures. [429 body](../data/samples/01-national.json) · [Sort error](../data/samples/020-oldest-0.json) · [Request log](../data/samples/requests.csv)

### What an observation contains

| Exact record fields | Declared type | Observed JSON representation and meaning |
|---|---|---|
| `state`, `district`, `market` | keyword | Strings identifying the reported location. No stable market ID or coordinates in the record. |
| `commodity`, `variety`, `grade` | keyword | Strings. Labels such as `Other` and `Local` can limit comparability. |
| `arrival_date` | date | String in DD/MM/YYYY format. No time of trade. |
| `min_price`, `max_price`, `modal_price` | double | JSON numbers, both integer and fractional. Reported minimum, maximum and modal wholesale quotes. |

We interpret the nominal price unit as **rupees per quintal (100 kg)** in line with official AGMARKNET wholesale reporting. The response has no unit field. The unit actually entered for an individual row is **unverified**. [National Horticulture Board AGMARKNET price report](https://www.nhb.gov.in/statistics/Reports/Potato%20for%20November%2C%202019.pdf)

The successful envelope returned numeric `created`, `updated`, `external_ws`, `total` and `count`. The `offset` was a string and `limit` appeared as a number or string. Arrays were `org`, `sector`, `field`, `field_exposed` and `records`. The `target_bucket` was an object. Remaining fields were strings — `created_date`, `updated_date`, `active`, `index_name`, `org_type`, `source`, `title`, `external_ws_url`, `visualizable`, `catalog_uuid`, `desc`, `message`, `version` and `status`. [Capped page](../data/samples/02-national-retry.json) · [Single-row page](../data/samples/024-date-today-0.json)

### Sample profile

The combined CSV uses only the 15 state pages, in offset order. Its 141 rows match the state totals. National, filter, retry and error bodies are preserved separately. A market is a distinct (state, district, market) tuple. Commodities and varieties are distinct source labels. Run `python3 scripts/explore/profile.py` from the repository root to rebuild the CSV and print the results offline. [Profiler](../scripts/explore/profile.py) · [Combined observations](../data/samples/combined.csv)

| Scope | Rows | Markets | Commodities | Varieties |
|---|---:|---:|---:|---:|
| Punjab | 63 | 12 | 33 | 22 |
| Haryana | 49 | 6 | 41 | 9 |
| Rajasthan | 29 | 3 | 28 | 11 |
| Three states | **141** | **21** | **62** | **30** |

**Top 15 commodities by distinct reporting markets across the three states.** A second variety in the same market adds no market to the count. Ties use the exact commodity label in ascending order, including at the cutoff.

| Markets | Commodities in the top 15 |
|---:|---|
| 9 | Onion, Potato, Tomato |
| 6 | Raddish |
| 5 | Cauliflower, Paddy(Basmati) |
| 4 | Apple, Brinjal, Carrot, Garlic, Green Chilli |
| 3 | Bhindi(Ladies Finger), Bitter gourd, Cabbage, Capsicum |

## Data-quality findings

- **Bounds, duplicates and blanks.** Of 141 rows, 0 had minimum above modal, 0 had modal above maximum and 29 had all three prices equal. There were 0 exact duplicates, 0 repeated (state, district, market, commodity, variety, grade, arrival date) keys and 0 missing, null or blank values across the ten record fields.
- **Unit or entry errors.** Nine of Patti APMC’s 14 rows had modal below ₹100/quintal. Potato, tomato, green chilli and onion each read **0.01**. Garlic and radish read **1**, carrot **1.8**, cauliflower **2.6** and spinach **5.9**. Some could be per-kg quotes or transcription errors. The explanation is **unverified**. We flag modal below 100 as a screening heuristic, retain every raw value and apply no conversion. A value above the threshold still needs checking.
- **Labels and geography.** A case- and punctuation-insensitive comparison and a character-similarity screen (ratio ≥0.85) found 0 pairs of distinct market labels and 0 pairs of distinct commodity labels to review. This narrow test cannot resolve aliases. The feed uses `Raddish` for radish and `Cucumbar(Kheera)` for cucumber. It also assigns Ahmedgarh to Sangrur, while the district administration places Ahmedgarh in Malerkotla, formed in 2021. Joining district names verbatim can misplace a mandi. [Malerkotla district administration](https://malerkotla.nic.in/)
- **Coverage is concentrated.** Hansi APMC supplied 38 of Haryana’s 49 rows. Tanda Urmur supplied 28 of Punjab’s 63. In Rajasthan, 27 of 28 commodities appeared in only one market. Row count alone overstates the number of choices a farmer has.

## Hypothesis result

**A local gross price gap exists. Its frequency and the farmer’s take-home gain are unverified.** All comparisons below use 29 November 2026. For each state’s five most widely reported crops, the spread is the greatest difference between modal quotes at **different markets** on the same date. Percentage is 100 × (high − low) / low. Rankings use reporting markets before screening and break ties alphabetically. The commodity-level spread can include different varieties or grades. The screened calculation drops inverted ranges and modals below 100.

| State | Commodity | Markets | Raw spread ₹/q (%) | Screened low–high ₹/q | Screened spread ₹/q (%) |
|---|---|---:|---:|---:|---:|
| Punjab | Onion | 5 | 5,199.99 (51,999,900%) | 3,900–5,200 | 1,300 (33.3%) |
| Punjab | Potato | 5 | 1,099.99 (10,999,900%) | 415–1,100 | 685 (165.1%) |
| Punjab | Raddish | 4 | 1,699 (169,900%) | 600–1,700 | 1,100 (183.3%) |
| Punjab | Tomato | 4 | 2,199.99 (21,999,900%) | 1,800–2,200 | 400 (22.2%) |
| Punjab | Brinjal | 3 | 2,000 (250.0%) | 800–2,800 | 2,000 (250.0%) |
| Haryana | Onion | 3 | 1,000 (33.3%) | 3,000–4,000 | 1,000 (33.3%) |
| Haryana | Potato | 3 | 600 (60.0%) | 1,000–1,600 | 600 (60.0%) |
| Haryana | Tomato | 3 | 850 (60.7%) | 1,400–2,250 | 850 (60.7%) |
| Haryana | Apple | 2 | 3,000 (25.0%) | 12,000–15,000 | 3,000 (25.0%) |
| Haryana | Paddy(Basmati) | 2 | 170 (3.2%) | 5,300–5,470 | 170 (3.2%) |
| Rajasthan | Tomato | 2 | 750 (46.9%) | 1,600–2,350 | 750 (46.9%) |
| Rajasthan | Bajra(Pearl Millet/Cumbu) | 1 | — | — | — |
| Rajasthan | Bengal Gram(Gram)(Whole) | 1 | — | — | — |
| Rajasthan | Bhindi(Ladies Finger) | 1 | — | — | — |
| Rajasthan | Bitter gourd | 1 | — | — | — |

A dash means that only one market reported. Requiring identical commodity, variety and grade after screening leaves **five** comparable multi-market groups in Punjab across all crops. Their spreads are ₹500/q for radish, ₹400/q for carrot, ₹335/q for potato, ₹35/q for basmati paddy and ₹0/q for onion. Haryana and Rajasthan each have **zero** groups under this test. Even two `Other` labels leave the exact variety **unverified**.

### Three pairs in neighbouring districts

Prices are reported modals in ₹/quintal, from the lower quote to the higher one. Hoshiarpur and Gurdaspur share a boundary. Malerkotla, which includes Ahmedgarh, borders Patiala. Gate-to-gate distances and reachability from a specific farm are **unverified**. [Hoshiarpur district boundaries](https://hoshiarpur.nic.in/about-district/) · [Malerkotla district boundaries](https://malerkotla.nic.in/) · [Patiala district and Ghanaur](https://patiala.nic.in/about-district/)

| Crop | Lower mandi (district) | Higher mandi (district) | Gross gap | What matches |
|---|---|---|---:|---|
| Radish | Tanda Urmur (Hoshiarpur), 1,200 | Kalanaur (Gurdaspur), 1,700 | **500 (41.7%)** | Both `Raddish`, Grade A |
| Potato | Ahmedgarh (Malerkotla), 415 | Ghanaur (Patiala), 900 | **485 (116.9%)** | Both `Other`. Grades differ, Medium and FAQ |
| Apple | Quadian (Gurdaspur), 3,900 | Tanda Urmur (Hoshiarpur), 7,500 | **3,600 (92.3%)** | Both Grade A. Varieties differ, `Other` and `Apple` |

For the radish lot, if both quotes are attainable, the gain per quintal is **₹500 − (extra trip cost ÷ load in quintals) − other extra costs per quintal**. At ₹500/q of additional costs the gain is zero. On that same route, Grade A carrot quotes ran in the **opposite direction**, from ₹2,400 at Kalanaur to ₹2,800 at Tanda Urmur. The right destination depends on the crop. The potato and apple pairs need lot-level checks before their price differences can be used as break-even estimates. [Underlying quotes](../data/samples/combined.csv)

## Risks and unknowns

- **History and backfill.** The exact date probe found zero for the previous day. Historical retrieval elsewhere, late corrections and the time a daily snapshot rolls over are **unverified**. Repeated dated captures would measure persistence and revision.
- **Mandi coordinates and cost.** No coordinates, road distances, freight rates, farmer origins, fees or load sizes appeared in the rows. District adjacency provides a way to select markets for interviews. Travel time, market access and transport-adjusted proceeds are **unverified**.
- **Sundays, holidays and timing.** These three states reported on this Sunday. Typical weekday coverage, holiday closures and the availability of a fresh quote before a farmer leaves are **unverified**. A publication timestamp applies to the resource as a whole. A missing row gives no reason for the absence.
- **Price at sale.** The modal is a reported observation. The record has no bid expiry, quantity, arrivals volume or lot-level assay. Check actual sale slips, grades and charges at both ends of a route.

## Recommended MVP scope

**Go for further validation in Punjab**, starting with Grade A radish and carrot at Kalanaur and Tanda Urmur. The same two markets provide matched labels, measurable gaps and opposite preferred destinations on the observed day. Use potato as a secondary coverage check and verify its variety and grade locally. Defer Haryana and Rajasthan until repeated observations yield comparable lots in reachable markets. **No-go for automated net-earnings advice using this API alone.** Before a build decision, repeat the comparisons across trading days and check whether routes with a gross gap still pay more after actual freight and charges.

## Open questions

1. When do these two mandis publish relative to departure, and how often do comparable fresh quotes coexist on weekdays, Sundays and holidays?
2. For a farmer’s real load, what do the two routes cost in freight, loading, commissions, waiting and spoilage? How closely do sale slips match the day’s modal?
3. Can the market committees confirm mandi IDs, gate coordinates, grade definitions and the units entered at Patti? Can historical corrections be recovered?
4. Do farmers usually choose the nearest mandi? Which credit, buyer and payment arrangements affect that choice? Which tools already estimate earnings after freight?
