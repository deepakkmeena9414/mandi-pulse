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


## Full-day snapshot results (personal key)

**GO for data.gov.in as the primary source of reported prices in a monitored wholesale comparison MVP. NO-GO for automated “sell here today” or net-earnings advice.** The full national pull confirms Punjab's local radish and carrot gaps and shows more comparable wholesale quotes in Madhya Pradesh and Uttar Pradesh. Haryana and Rajasthan still have zero exact-label groups on this date.

### National coverage

The API reported **7,995 rows** for **29 November 2026** across **21 state and territory labels, 609 markets and 167 commodity labels**. The capture finished at **15:30:38 UTC (21:00:38 IST)** in eight calls at `limit=1000`, from offset 0 through 7,000. Each page reported the same total and resource update timestamp, and every record had the same arrival date. Market counts use the exact (state, district, market) tuple. The national top 15 is ordered by reporting markets, with alphabetical ties. [Snapshot JSON](../data/snapshots/2026-11-29.json) · [Snapshot CSV](../data/snapshots/2026-11-29.csv)

| State | Rows | Reporting markets |
|---|---:|---:|
| Tamil Nadu | 6,207 | 157 |
| Madhya Pradesh | 334 | 128 |
| Uttar Pradesh | 271 | 128 |
| Andhra Pradesh | 53 | 45 |
| Telangana | 212 | 27 |
| Odisha | 97 | 22 |
| Keralam | 98 | 20 |
| Maharashtra | 269 | 19 |
| Punjab | 63 | 12 |
| West Bengal | 78 | 9 |
| Bihar | 16 | 6 |
| Haryana | 49 | 6 |
| Uttarakhand | 29 | 6 |
| Gujarat | 55 | 5 |
| Chattisgarh | 8 | 4 |

### Data quality

| Check | Rows or label pairs |
|---|---:|
| Impossible range (min > modal or modal > max) | 0 rows |
| Any negative price | 0 rows |
| Zero modal | 0 rows |
| Near-zero modal (0 < modal ≤ ₹10) | 20 rows |
| Likely per-kg entry candidates (₹10 < modal < ₹100) | 8 rows |
| All modal prices below ₹100 | 28 rows |
| Equal min, modal and max | 2,145 rows |
| Exact duplicate rows beyond the first copy | 0 rows |
| Repeated market, date, commodity, variety and grade beyond the first occurrence | 0 rows |
| Blank or missing values across the ten fields | 0 values |
| Market labels identical after case and punctuation normalization within a reported district | 0 pairs |
| Similar market labels within a reported district (character similarity ≥0.85) | 16 candidate pairs |
| Commodity labels identical after normalization or similar at the same threshold | 0 pairs |

The price bands flag rows for unit or entry-error review. They do not establish a per-kg unit. Nine low-price rows came from Patti APMC. The raw snapshot retains all 28 and no conversion was applied. Label similarity is also a review signal. For example, `Betul APMC` and `Betul(F&V) APMC` can represent distinct venues or sections. The feed still uses `Raddish` and `Cucumbar(Kheera)`. The geography join uses 34 district aliases and one market-level correction for Ahmedgarh. Commodity and market labels stay exact in the comparisons. [District lookup](../data/snapshots/2026-11-29-district-adjacency.json)

### Same-day hypothesis test

A group matches the exact date, commodity, variety and grade within a state and contains at least two reporting markets. Group and spread calculations excluded inverted ranges, negative prices, modals below ₹100 and any market key with conflicting rows. Exact copies count once. **7,967 rows** survived the screen and **7,271 quotes** belonged to **329 groups** across all state and crop labels. A quote here is one market's modal in a group. Each group's spread is its highest minus its lowest modal. Relative spread divides by the lower modal. The median and linearly interpolated 90th percentile weight each group equally. A dash means zero groups. With one group, its spread is both the median and P90.

The six states below cover Punjab, Haryana and Rajasthan plus the three leaders by reporting markets. Top-15 crop rankings use raw distinct markets with alphabetical ties. The summary pools eligible groups within each state's top 15. A group can contain statewide markets, so the local-pair counts separately show how often two of its quotes came from the same or neighbouring districts.

| State | Markets | Groups | Quotes | Median ₹/q | P90 ₹/q | Median % | P90 % | Local pairs | Positive local pairs |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Tamil Nadu | 157 | 22 | 2,242 | 4,650.00 | 7,615.00 | 252.3% | 441.4% | 27532 | 25185 |
| Madhya Pradesh | 128 | 37 | 255 | 480.00 | 2,750.00 | 17.8% | 43.8% | 473 | 460 |
| Uttar Pradesh | 128 | 21 | 204 | 1,073.14 | 3,168.44 | 61.6% | 300.0% | 233 | 219 |
| Punjab | 12 | 5 | 10 | 335.00 | 460.00 | 16.7% | 65.1% | 3 | 3 |
| Haryana | 6 | 0 | 0 | — | — | — | — | 0 | 0 |
| Rajasthan | 3 | 0 | 0 | — | — | — | — | 0 | 0 |

#### Tamil Nadu

| Commodity | Markets | Groups | Quotes | Median ₹/q | P90 ₹/q | Median % | P90 % |
|---|---:|---:|---:|---:|---:|---:|---:|
| Tomato | 154 | 3 | 154 | 2,450.00 | 2,890.00 | 108.9% | 128.4% |
| Banana - Green | 153 | 1 | 153 | 5,000.00 | 5,000.00 | 285.7% | 285.7% |
| Coconut | 153 | 1 | 153 | 5,600.00 | 5,600.00 | 280.0% | 280.0% |
| Green Chilli | 153 | 1 | 153 | 5,250.00 | 5,250.00 | 150.0% | 150.0% |
| Amaranthus | 152 | 1 | 152 | 6,250.00 | 6,250.00 | 500.0% | 500.0% |
| Bottle gourd | 152 | 1 | 152 | 2,900.00 | 2,900.00 | 263.6% | 263.6% |
| Bitter gourd | 150 | 2 | 151 | 8,375.00 | 11,075.00 | 304.5% | 402.7% |
| Cluster beans | 149 | 1 | 149 | 4,400.00 | 4,400.00 | 325.9% | 325.9% |
| Snakeguard | 149 | 1 | 149 | 4,900.00 | 4,900.00 | 306.2% | 306.2% |
| Bhindi(Ladies Finger) | 148 | 1 | 148 | 5,350.00 | 5,350.00 | 428.0% | 428.0% |
| Coriander(Leaves) | 148 | 1 | 148 | 8,800.00 | 8,800.00 | 517.6% | 517.6% |
| Banana | 146 | 5 | 146 | 3,000.00 | 5,440.00 | 72.7% | 197.7% |
| Onion | 145 | 1 | 145 | 4,400.00 | 4,400.00 | 125.7% | 125.7% |
| Pumpkin | 145 | 1 | 145 | 2,650.00 | 2,650.00 | 240.9% | 240.9% |
| Mint(Pudina) | 144 | 1 | 144 | 7,750.00 | 7,750.00 | 442.9% | 442.9% |

#### Madhya Pradesh

| Commodity | Markets | Groups | Quotes | Median ₹/q | P90 ₹/q | Median % | P90 % |
|---|---:|---:|---:|---:|---:|---:|---:|
| Maize | 42 | 4 | 59 | 573.50 | 697.80 | 26.0% | 32.0% |
| Wheat | 38 | 6 | 53 | 270.00 | 913.00 | 10.9% | 36.9% |
| Paddy(Common) | 34 | 10 | 53 | 606.00 | 2,981.00 | 22.0% | 157.8% |
| Cotton | 23 | 4 | 31 | 1,587.50 | 3,005.00 | 18.8% | 35.3% |
| Soyabean | 16 | 3 | 19 | 1,670.00 | 1,889.20 | 25.7% | 31.1% |
| Bajra(Pearl Millet/Cumbu) | 9 | 2 | 10 | 125.00 | 185.00 | 5.0% | 7.4% |
| Bengal Gram(Gram)(Whole) | 8 | 2 | 8 | 1,017.00 | 1,434.60 | 17.3% | 25.0% |
| Gur(Jaggery) | 7 | 2 | 7 | 712.50 | 1,042.50 | 18.6% | 27.4% |
| Mustard | 7 | 1 | 5 | 1,900.00 | 1,900.00 | 23.7% | 23.7% |
| Onion | 6 | 0 | 0 | — | — | — | — |
| Groundnut | 5 | 1 | 4 | 1,000.00 | 1,000.00 | 15.4% | 15.4% |
| Brinjal | 4 | 0 | 0 | — | — | — | — |
| Kodo Millet(Varagu) | 4 | 1 | 4 | 190.00 | 190.00 | 9.5% | 9.5% |
| Cabbage | 3 | 1 | 2 | 0.00 | 0.00 | 0.0% | 0.0% |
| Cauliflower | 3 | 0 | 0 | — | — | — | — |

#### Uttar Pradesh

| Commodity | Markets | Groups | Quotes | Median ₹/q | P90 ₹/q | Median % | P90 % |
|---|---:|---:|---:|---:|---:|---:|---:|
| Paddy(Common) | 65 | 4 | 75 | 1,811.34 | 3,076.61 | 88.6% | 163.8% |
| Wheat | 19 | 2 | 16 | 300.00 | 420.00 | 12.3% | 17.5% |
| Potato | 18 | 1 | 17 | 1,428.08 | 1,428.08 | 407.6% | 407.6% |
| Wood | 14 | 2 | 14 | 675.57 | 993.63 | 206.7% | 327.5% |
| Paddy(Basmati) | 13 | 2 | 13 | 2,121.02 | 2,340.23 | 83.3% | 100.7% |
| Tomato | 12 | 1 | 12 | 2,200.00 | 2,200.00 | 275.0% | 275.0% |
| Onion | 10 | 1 | 10 | 1,300.00 | 1,300.00 | 52.0% | 52.0% |
| Bajra(Pearl Millet/Cumbu) | 9 | 1 | 9 | 600.00 | 600.00 | 27.3% | 27.3% |
| Firewood | 7 | 1 | 7 | 200.00 | 200.00 | 66.7% | 66.7% |
| Ginger(Green) | 7 | 1 | 7 | 6,000.00 | 6,000.00 | 300.0% | 300.0% |
| Green Chilli | 7 | 1 | 7 | 1,300.00 | 1,300.00 | 108.3% | 108.3% |
| Gur(Jaggery) | 7 | 1 | 7 | 900.00 | 900.00 | 25.7% | 25.7% |
| Garlic | 5 | 1 | 5 | 7,500.00 | 7,500.00 | 166.7% | 166.7% |
| Brinjal | 4 | 0 | 0 | — | — | — | — |
| Rice | 4 | 2 | 5 | 275.00 | 335.00 | 11.5% | 14.0% |

#### Punjab

| Commodity | Markets | Groups | Quotes | Median ₹/q | P90 ₹/q | Median % | P90 % |
|---|---:|---:|---:|---:|---:|---:|---:|
| Onion | 5 | 1 | 2 | 0.00 | 0.00 | 0.0% | 0.0% |
| Potato | 5 | 1 | 2 | 335.00 | 335.00 | 80.7% | 80.7% |
| Raddish | 4 | 1 | 2 | 500.00 | 500.00 | 41.7% | 41.7% |
| Tomato | 4 | 0 | 0 | — | — | — | — |
| Brinjal | 3 | 0 | 0 | — | — | — | — |
| Carrot | 3 | 1 | 2 | 400.00 | 400.00 | 16.7% | 16.7% |
| Cauliflower | 3 | 0 | 0 | — | — | — | — |
| Green Chilli | 3 | 0 | 0 | — | — | — | — |
| Paddy(Basmati) | 3 | 1 | 2 | 35.00 | 35.00 | 0.9% | 0.9% |
| Apple | 2 | 0 | 0 | — | — | — | — |
| Garlic | 2 | 0 | 0 | — | — | — | — |
| Ginger(Green) | 2 | 0 | 0 | — | — | — | — |
| Spinach | 2 | 0 | 0 | — | — | — | — |
| Turnip | 2 | 0 | 0 | — | — | — | — |
| Banana | 1 | 0 | 0 | — | — | — | — |

#### Haryana

| Commodity | Markets | Groups | Quotes | Median ₹/q | P90 ₹/q | Median % | P90 % |
|---|---:|---:|---:|---:|---:|---:|---:|
| Onion | 3 | 0 | 0 | — | — | — | — |
| Potato | 3 | 0 | 0 | — | — | — | — |
| Tomato | 3 | 0 | 0 | — | — | — | — |
| Apple | 2 | 0 | 0 | — | — | — | — |
| Paddy(Basmati) | 2 | 0 | 0 | — | — | — | — |
| Banana | 1 | 0 | 0 | — | — | — | — |
| Beetroot | 1 | 0 | 0 | — | — | — | — |
| Ber(Zizyphus/Borehannu) | 1 | 0 | 0 | — | — | — | — |
| Bhindi(Ladies Finger) | 1 | 0 | 0 | — | — | — | — |
| Bitter gourd | 1 | 0 | 0 | — | — | — | — |
| Bottle gourd | 1 | 0 | 0 | — | — | — | — |
| Brinjal | 1 | 0 | 0 | — | — | — | — |
| Cabbage | 1 | 0 | 0 | — | — | — | — |
| Capsicum | 1 | 0 | 0 | — | — | — | — |
| Carrot | 1 | 0 | 0 | — | — | — | — |

#### Rajasthan

| Commodity | Markets | Groups | Quotes | Median ₹/q | P90 ₹/q | Median % | P90 % |
|---|---:|---:|---:|---:|---:|---:|---:|
| Tomato | 2 | 0 | 0 | — | — | — | — |
| Bajra(Pearl Millet/Cumbu) | 1 | 0 | 0 | — | — | — | — |
| Bengal Gram(Gram)(Whole) | 1 | 0 | 0 | — | — | — | — |
| Bhindi(Ladies Finger) | 1 | 0 | 0 | — | — | — | — |
| Bitter gourd | 1 | 0 | 0 | — | — | — | — |
| Black Gram(Urd Beans)(Whole) | 1 | 0 | 0 | — | — | — | — |
| Cabbage | 1 | 0 | 0 | — | — | — | — |
| Capsicum | 1 | 0 | 0 | — | — | — | — |
| Cauliflower | 1 | 0 | 0 | — | — | — | — |
| Coriander(Leaves) | 1 | 0 | 0 | — | — | — | — |
| Garlic | 1 | 0 | 0 | — | — | — | — |
| Ginger(Green) | 1 | 0 | 0 | — | — | — | — |
| Green Chilli | 1 | 0 | 0 | — | — | — | — |
| Green Gram(Moong)(Whole) | 1 | 0 | 0 | — | — | — | — |
| Groundnut | 1 | 0 | 0 | — | — | — | — |

### Largest same- or neighbouring-district gaps

The table gives up to five distinct market pairs per state from the top 15 commodities, ranked by absolute modal gap. It uses shared district boundary segments in the Survey of India geometry, supplemented for newer districts using official maps and district sources. District adjacency is a geographic screen. Road distance, access and selling costs require verification. Generic labels such as `Other` and `I Sort` need lot-level checks. [District geometry](https://nwdp.nwic.gov.in/dataset/district-boundary/resource/8d9aa2e9-9806-4f26-a4ac-48ba21e9b96d) · [Madhya Pradesh district map](https://surveyofindia.gov.in/UserFiles/files/Madhya%20Pradesh.pdf) · [Tamil Nadu district map](https://surveyofindia.gov.in/UserFiles/files/TAMILNADU.pdf) · [Malerkotla district boundaries](https://malerkotla.nic.in/about-district/)

| State | Commodity | Variety / grade | Lower market (district), ₹/q | Higher market (district), ₹/q | Gap ₹/q | Gap % |
|---|---|---|---|---|---:|---:|
| Tamil Nadu | Coriander(Leaves) | I Sort / Local | Ammapet(Uzhavar Sandhai ) (Salem), 1,700 | Paramathivelur(Uzhavar Sandhai ) (Namakkal), 10,500 | 8,800.00 | 517.6% |
| Tamil Nadu | Coriander(Leaves) | I Sort / Local | Elampillai(Uzhavar Sandhai ) (Salem), 1,700 | Paramathivelur(Uzhavar Sandhai ) (Namakkal), 10,500 | 8,800.00 | 517.6% |
| Tamil Nadu | Coriander(Leaves) | I Sort / Local | Hasthampatti(Uzhavar Sandhai ) (Salem), 1,700 | Paramathivelur(Uzhavar Sandhai ) (Namakkal), 10,500 | 8,800.00 | 517.6% |
| Tamil Nadu | Coriander(Leaves) | I Sort / Local | Jalagandapuram(Uzhavar Sandhai ) (Salem), 1,700 | Paramathivelur(Uzhavar Sandhai ) (Namakkal), 10,500 | 8,800.00 | 517.6% |
| Tamil Nadu | Coriander(Leaves) | I Sort / Local | Mecheri(Uzhavar Sandhai) (Salem), 1,750 | Paramathivelur(Uzhavar Sandhai ) (Namakkal), 10,500 | 8,750.00 | 500.0% |
| Madhya Pradesh | Cotton | Without Ginned Cotton / FAQ | Petlawad APMC (Jhabua), 8,400 | Thandla APMC (Jhabua), 11,300 | 2,900.00 | 34.5% |
| Madhya Pradesh | Cotton | Without Ginned Cotton / FAQ | Alirajpur APMC (Alirajpur), 8,600 | Thandla APMC (Jhabua), 11,300 | 2,700.00 | 31.4% |
| Madhya Pradesh | Cotton | Without Ginned Cotton / FAQ | Dhamnod APMC (Dhar), 8,700 | Thandla APMC (Jhabua), 11,300 | 2,600.00 | 29.9% |
| Madhya Pradesh | Cotton | Without Ginned Cotton / FAQ | Petlawad APMC (Jhabua), 8,400 | Sailana APMC (Ratlam), 11,000 | 2,600.00 | 31.0% |
| Madhya Pradesh | Cotton | Without Ginned Cotton / Non-FAQ | Dhamnod APMC (Dhar), 9,001 | Sailana APMC (Ratlam), 11,600 | 2,599.00 | 28.9% |
| Uttar Pradesh | Garlic | Other / FAQ | Agra APMC (Agra), 8,500 | Mathura APMC (Mathura), 12,000 | 3,500.00 | 41.2% |
| Uttar Pradesh | Paddy(Common) | Other / FAQ | Shahabad(New Mandi) APMC (Hardoi), 2,009.62 | Chhibramau APMC (Kannauj), 4,500 | 2,490.38 | 123.9% |
| Uttar Pradesh | Paddy(Common) | Other / FAQ | Auraiya APMC (Auraiya), 2,134.79 | Jalaun APMC (Jalaun), 4,600 | 2,465.21 | 115.5% |
| Uttar Pradesh | Paddy(Common) | Other / FAQ | Auraiya APMC (Auraiya), 2,134.79 | Chhibramau APMC (Kannauj), 4,500 | 2,365.21 | 110.8% |
| Uttar Pradesh | Paddy(Common) | Common / FAQ | Prayagraj APMC (Prayagraj), 2,278.58 | Karvi APMC (Chitrakoot), 4,610.55 | 2,331.97 | 102.3% |
| Punjab | Raddish | Raddish / Grade A | Tanda Urmur APMC (Hoshiarpur), 1,200 | Kalanaur APMC (Gurdaspur), 1,700 | 500.00 | 41.7% |
| Punjab | Carrot | Carrot / Grade A | Kalanaur APMC (Gurdaspur), 2,400 | Tanda Urmur APMC (Hoshiarpur), 2,800 | 400.00 | 16.7% |
| Punjab | Paddy(Basmati) | 1121 / FAQ | Rayya(Sathiala) APMC (Amritsar), 4,015 | Rayya APMC (Amritsar), 4,050 | 35.00 | 0.9% |

Punjab had three eligible local pairs. Haryana and Rajasthan had none. The Tamil Nadu leaders are direct-sale farmers' markets. Their large gaps warrant checks on units, lot comparability and local price setting. [Tamil Nadu Department of Agricultural Marketing](https://www.agrimark.tn.gov.in/index.php/Infra/us_details) · [Tamil Nadu Agriculture Budget 2026–27, item 68](https://tnhorticulture.tn.gov.in/tnhorticulture/site_assets/site-pdfs/budget_speech/Agri-BS-English-2026.pdf)

### MVP coverage and source decision

**Pilot in Punjab, Madhya Pradesh and Uttar Pradesh.** Keep all five crops that matched in Punjab on this date. Choose the other ten by the number of screened matching quotes across the three states, with alphabetical ties and raw crop commodities only. Compare quotes within each state's local market network. This 15-commodity basket contains **415 comparable quotes across 53 groups**. It supports 3 positive local pairs in Punjab, 450 in Madhya Pradesh and 197 in Uttar Pradesh on the observed day.

| Commodity | Punjab quotes | Madhya Pradesh quotes | Uttar Pradesh quotes |
|---|---:|---:|---:|
| Paddy(Common) | 0 | 53 | 75 |
| Wheat | 0 | 53 | 16 |
| Maize | 0 | 59 | 3 |
| Cotton | 0 | 31 | 0 |
| Bajra(Pearl Millet/Cumbu) | 0 | 10 | 9 |
| Potato | 2 | 0 | 17 |
| Soyabean | 0 | 19 | 0 |
| Paddy(Basmati) | 2 | 0 | 13 |
| Onion | 2 | 0 | 10 |
| Tomato | 0 | 0 | 12 |
| Bengal Gram(Gram)(Whole) | 0 | 8 | 0 |
| Mustard | 0 | 5 | 3 |
| Ginger(Green) | 0 | 0 | 7 |
| Raddish | 2 | 0 | 2 |
| Carrot | 2 | 0 | 0 |
| **Total** | **10** | **238** | **167** |

Tamil Nadu leads in raw coverage, but **5,827 of 6,207 rows** come from **148 Uzhavar Sandhai markets**, which the state operates for farmers selling directly to consumers. The nine Tamil Nadu markets labelled `RM` contributed 380 rows and 369 matched quotes when profiled on their own. Their quotes were spread across many labels, with at most nine per commodity. With Punjab's five matched crops reserved and the same 15-crop rule, Punjab plus Madhya Pradesh and the Tamil Nadu `RM` markets yielded **303** quotes. Punjab plus Madhya Pradesh and Maharashtra yielded **308**. Madhya Pradesh and Uttar Pradesh supplied **405** of the recommended basket's 415 quotes. Punjab supplies the field-validation routes for the user's region, starting with radish and carrot at Kalanaur and Tanda Urmur. [Tamil Nadu Department of Agricultural Marketing](https://www.agrimark.tn.gov.in/index.php/Infra/us_details)

**GO conditions.** Capture dated snapshots across weekdays and market closures, check that quotes arrive before typical departure and measure how often the same local pairs recur. Keep the last complete snapshot with its timestamp and treat a failed or partial fetch as a gap in freshness. Audit unusual units, market identity, sale channel and variety or grade with committees and sale slips. Automated destination or net-earnings advice remains **NO-GO** until those checks confirm attainable prices and the product has route costs, fees, load size and arrival constraints.

To reproduce the profile offline:

```sh
python3 scripts/explore/profile.py data/snapshots/2026-11-29.json \
  --geography data/snapshots/2026-11-29-district-adjacency.json
```
