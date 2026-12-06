# Commodity and jurisdiction review · 6 December 2026

The four captures contain **50,712 feed rows and 278 exact commodity labels**. The daily feed contributes 183 labels and the historical feed 257, with 162 in both. A label counts as admitted if at least one observed state and feed has a positive unit decision. Of the 119 admitted labels, 114 also have pending scopes. Admission permits the subsequent row-price screen.

| Unit disposition | Distinct labels | Exact label × feed × state scopes | Feed rows in those scopes |
|---|---:|---:|---:|
| Comparable in a reviewed scope | 119 | 1,211 | 39,471 |
| Excluded | 41 | 89 | 1,049 |
| Pending | 118 | 1,001 | 10,192 |
| Total | 278 | 2,301 | 50,712 |

[Labels in descending row count](labels.csv) gives each label's ID, category, overall disposition, row counts by disposition and most frequent reason. [Scoped evidence](scopes.csv) gives the exact label, code, feed, source state, arrival-day counts, raw price summaries, independent comparison and decision. Empty peer median means no qualifying reference. [Owner review](owner-review.csv) contains all 314 Hindi names and one unit task for every pending observed scope. Filter on `review_needed=True` for open work. Name tasks use all rows for the identity. Unit tasks use only that feed and state's rows. The same observation can contribute to both tasks.

## Reproduce

From the repository root, run `python3 -m scripts.explore.roster_census`. Pass `--output DIRECTORY` to compare a rebuild with these sheets. The tool reads the four frozen files, checks the SHA-256 of the original bytes before decoding, checks each arrival date, computes decimal medians, then resolves each observed scope through the registry on every observed date. The input paths, fingerprints and capture times are in the [nationwide audit](../../../docs/03-nationwide-plan.md#audit). The 15:15 IST time for 6 December is from the owner's capture note.

Counts describe the two feeds separately even when they report the same lot on 29 November. The tool counts every original row and preserves observations below 100 in the statistics. The market count uses distinct exact district–market pairs within the state. It does not treat repeat dates, varieties or grades at one mandi as independent locations. Daily and historical evidence never pool for a positive decision. For example, the daily binding preserves the final space in `Sweet Corn `. The two case variants `Kutki` and `kutki` retain separate identities.

## Unit review

All external sources below were consulted on **6 December 2026**.

1. **Reporting convention.** DMI's variety-level standard permits rupees per quintal or per number. NHB tables 4.1–4.3 show the quintal convention in actual Agmarknet wholesale reports. Neither audited feed carries the selected unit. [NIC Agmarknet data-entry manual, §4.2.1.1.2](https://www.agmarknet.gov.in/DailyDataEntry/UserManual.pdf#page=11) · [NHB potato report](https://www.nhb.gov.in/statistics/Reports/Potato%20for%20November%2C%202019.pdf#page=6)
2. **Trade category.** The review identifies bulk cereals, pulses, oilseeds, spices, fruit, vegetables and other weight-traded produce by commodity form. The eNAM annex distinguishes oilseeds, food grains, vegetables, fibres, forest produce and flowers. It distinguishes raw banana from ripe banana, lotus stem from flowers and tender coconut from mature coconut. This supports classification. The quoted unit still requires the census. [eNAM quality-control guidelines, Annex I](https://enam.gov.in/web/assest/download/sul/Guidelines_for_QC_labs_at_mandis_under_e-NAM.pdf#page=11)
3. **Independent reporting markets.** Within the same exact label and feed, require at least **two distinct markets in the state** and **two in a peer state**, with **five rows across that pair**. Two markets remove single-mandi repetition. The fifth observation gives at least one side more than the average of two quotes. This admits small, replicated crops without a popularity threshold.
4. **Median agreement.** Give each raw row equal weight. For each state calculate its median modal and the pooled median of rows in all *other* states that each have two markets. Compute a second reference as the median of those other state medians, so a high-volume state gets one vote. Record the same-feed national median including all states for inspection. Require the local median and both peer references to be at least 100. The local median must fall within **⅓ to 3 times** each reference, inclusive. Require at least one individual peer state inside the same band, meeting the five-row threshold, that can itself pass the unit review. This prevents two unrelated price clusters from authorizing an intermediate median. The factor of three allows substantial geographic variation while catching the 3.51-fold Coconut split. It is a review threshold, with no estimated conversion factor. The 100 floor is only a veto, consistent with the [saved price anomalies](../../../docs/01-understand.md#data-quality-findings).
5. **Conflicting evidence.** A repeated state-level split or a median below 100 with replicated peers keeps that scope pending. A scope also stays pending if another replicated feed for the state shows a conflicting peer comparison or the two local medians differ by more than threefold. Replication, agreement and the row threshold apply to the per-feed evidence. A high price or agreement between two unverified packs cannot override a category veto. Every positive decision is restricted to its listed states. New state scopes, labels and historical codes require fresh review.

As a sensitivity check, repeat the replication and median gates with one observation per uncontested lot and arrival day in each feed. Collapse exact copies and withhold every version of a conflicting seven-field business key. The `lot_` columns show this second calculation. A qualifying peer pair must survive both calculations. Historical Indian Beans(Seam) in Jammu and Kashmir falls exactly on the lower bound with three raw rows (2,250 versus 6,750). The two uncontested lots give 2,125 against 6,750. The scope stays pending for revision sensitivity.

The 41 exclusions cover ten live animal or poultry labels priced by head, eleven stem or bunch flower labels, six flower labels with unresolved stem/bunch/pack basis, three counted egg or nut labels, three wood labels with piece, stack or volume risk, four oils or liquid products with volume or pack risk, two fodders with bundle or load risk, one counted/bundled leaf and one broom bundle. The exclusion reason describes the trade-basis risk. The feeds cannot identify a particular row's actual denominator. Loose flowers with an unresolved weight basis, leafy greens that may be bunched, seafood with an unresolved trade weight and ambiguous commodity forms have separate pending reasons.

The two-published-unit cases merit particular care. Keralam's district coconut bulletin reports with-husk coconut per thousand and without-husk coconut per quintal. DES table 2.29 also uses a count basis. The audited label does not distinguish those forms reliably. Table 2.28 documents counted ripe bananas for five states, and table 2.27 uses a count basis for oranges with starred market exceptions for weight. Those affected state scopes stay pending. The DES series is separate from the audited feeds. Its units establish that the alternative is a real reporting practice. [Keralam Directorate of Economics and Statistics, district coconut prices](https://www.ecostat.kerala.gov.in/data-subset/534) · [Agricultural Prices in India 2025, tables 2.27–2.29](https://www.desagri.gov.in/wp-content/uploads/2026/07/Agricultural-Prices-in-India-2025-PDF.pdf)

## Historical cross-check

Both historical days together give the following unrounded-median comparisons. Ratios below are rounded for display. The displayed denominator pools the rows in the other replicated states. The state-balanced reference for each decision appears in the scoped sheet. These ranges describe the observed data before category and cross-feed decisions.

| Exact label | States with a replicated comparison | Lowest to highest state/peer ratio |
|---|---:|---:|
| Wheat | 8 | 0.95–1.15 |
| Paddy(Common) | 17 | 0.73–1.97 |
| Potato | 23 | 0.40–3.80 |
| Onion | 23 | 0.54–1.64 |
| Tomato | 22 | 0.38–1.80 |
| Banana | 17 | 0.32–1.38 |
| Garlic | 14 | 0.42–2.05 |
| Green Chilli | 22 | 0.42–2.44 |
| Lemon | 13 | 0.30–2.38 |

Karnataka Coconut has 13 rows across 10 mandis and a median of 20,000. Its peer median is 5,700. Tamil Nadu's local median is 5,700 and Keralam's is 5,600. Historical Onion Green gives 600 in Maharashtra, 1,800 in Rajasthan and 1,900 in Gujarat against 13,500 in other replicated states. Tamil Nadu gives 14,000 against a peer median of 1,650. The national median is dominated by Tamil Nadu. Tamil Nadu Potato also warrants review at 3,800 against 1,000. These checks supply no evidence for which unit a clerk entered.

At ranks 160 and 161 in the four-file census, historical Ajwan qualifies in Gujarat and Madhya Pradesh (5 and 3 rows, medians 17,000 and 16,795). Historical horse gram qualifies in Gujarat and Karnataka (2 and 6 rows, medians 7,462.5 and 4,650). Both meet the same rule as wheat.

For the **118 wholly pending labels**, the reason attached to the most rows gives a mutually exclusive tally. Ties use ascending reason text. All secondary reasons remain in the scoped sheet.

| Most frequent pending reason | Labels |
|---|---:|
| Fewer than two local markets | 49 |
| No independently sampled peer state | 43 |
| Bunch or weight unresolved | 8 |
| Commodity form unidentified or mixed | 8 |
| State price divergence | 4 |
| Loose flower unit unverified | 3 |
| Seafood trade weight unverified | 2 |
| Count or weight unresolved | 1 |

## Jurisdictions

The official LGD state roster and Department of Land Resources list distinguish 28 states and eight UTs. LGD 38 is the combined Dadra and Nagar Haveli and Daman and Diu. Retired codes 25 and 26 have no current roster rows. The DILRMP indexed public table supplied the 36 code/kind pairs. Its direct page redirected to sign-in on review. The SBM-G dashboard independently displays LGD codes for the rural jurisdictions. ISO subdivisions were cross-checked against the India rows of the Unicode CLDR chart. [Ministry of Panchayati Raj LGD dataset](https://data.gov.in/resource/local-government-directory-lgd-states) · [DILRMP state table](https://dilrmp.gov.in/dilrmpold/dashboard/state-list-dashboard) · [SBM-G state dashboard](https://sbm.gov.in/sbmgdashboard_apr2026/statesdashboard.aspx) · [Unicode CLDR subdivision codes](https://www.unicode.org/cldr/charts/46/supplemental/territory_subdivisions.html)

Exact bindings begin on the first observed arrival date for that feed and spelling. Keralam is the current English display name under the Act effective 25 August 2026. Its LGD identity is 32. Source spellings Chattisgarh, NCT of Delhi, Pondicherry and Andaman and Nicobar retain their exact forms. Of the 29 reporting jurisdictions, 22 appear in daily and 29 in historical. Arunachal Pradesh, Dadra and Nagar Haveli and Daman and Diu, Jharkhand, Ladakh, Lakshadweep, Mizoram and Sikkim have zero observed bindings. New state fees are unknown. [Ministry of Home Affairs, Kerala (Alteration of Name) Act](https://mha.gov.in/files/acts_rules_documets/KeralaAlterationnameAct2026.pdf)

## Names

The `locales.hi` field records spelling evidence and review status for every jurisdiction and commodity. NBO supplies Hindi state names keyed by code. Cooperation supplies Uttarakhand and the two newer UT names. DES supplies Telangana and the Press Information Bureau supplies Keralam. The older NBO list is used only for spellings that remain current. [National Buildings Organisation state names](https://nbo.gov.in/hindi/State.html) · [Ministry of Cooperation, Hindi annex](https://www.cooperation.gov.in/sites/default/files/2025-11/USQ%201432%20Hindi.pdf) · [PIB Hindi name](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2232204&lang=1&reg=1)

DES refers to the bilingual commodity headings in *Agricultural Prices in India 2025*, tables 1.1 and 2.1–2.92. Reviewed commodity names have an attested Hindi equivalent, including split/whole pulse qualifiers. For a qualified label with only its base crop attested, the full name remains flagged. The HP marketing schedule pairs English with romanized Hindi for additional foods. It supplies vocabulary clues for the owner. All draft names, including transliterations and uncertain local names, have `reviewed: false`. The owner sheet contains 217 such commodity names. [DES bilingual prices and names](https://www.desagri.gov.in/wp-content/uploads/2026/07/Agricultural-Prices-in-India-2025-PDF.pdf) · [Himachal Pradesh marketing legislation, schedule](https://agriculture.hp.gov.in/wp-content/uploads/2022/03/Marketing-Act.pdf#page=61)
