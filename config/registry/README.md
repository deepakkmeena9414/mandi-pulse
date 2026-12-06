# Stable registry · MP-38

These five UTF-8 JSON arrays form one registry revision. Store object keys in alphabetical order, entity rows in ID order, and alias events in append order. The loader hashes the five parsed arrays with the pipeline's canonical decimal-preserving JSON codec. Whitespace and object-key order do not affect the hash. Array order does. Duplicate object keys and unknown fields fail validation.

| File | One row represents | Seed |
|---|---|---|
| `states.json` | A state or union territory, its ISO and LGD codes, names and default farmer fee | Three pilot states |
| `commodities.json` | A commodity, its exact feed labels and their scoped unit decisions | Fifteen daily-feed pilot identities |
| `districts.json` | A district ID, its state, LGD code, display names and succession | Empty |
| `markets.json` | A market ID, its state, display district, channel and succession, with an optional fee override | Empty |
| `aliases.json` | A dated binding from an exact source tuple to a state, district or market, or an event closing an open binding | Three daily-feed state bindings |

The seed takes IDs, names, daily labels and all three fee fields from the pilot. Its first supported arrival day is 29 November 2026. The pilot's nominal unit convention and row-price screen do not substantiate commodity-specific unit decisions for nationwide publication. The seed records the review of that limitation on 6 December as `pending_review` for each pilot identity in the three pilot states. MP-39 supplies substantiated scoped decisions. The positive unit decisions and future renames under `fixtures/` are synthetic test inputs. No fixture loads during normal operation. [Pilot configuration](../coverage.json) · [Unit evidence](../../docs/01-understand.md) · [Fee review](../../docs/adr/0008-mandi-fees.md)

## Types and identity

Unless marked optional, every listed key is required. Only fields whose entries explicitly mention null accept JSON null. A string is nonblank. An ID is an opaque string matching `[a-z0-9]+(?:-[a-z0-9]+)*`, unique within its entity table. Persist allocated IDs, including pilot source-tuple hashes. A date is a valid calendar string in `YYYY-MM-DD` form. A feed is exactly `daily` or `historical`. Evidence is a nonblank reference to a review document, repository file or URL, read offline by the reviewer.

**Source normalization is the identity operation.** Match decoded Unicode strings code point for code point. Preserve case, punctuation, accents, whitespace and tuple component order. Only empty or all-whitespace components are invalid. Display names, locale tags, administrative codes and commodity codes never provide a fallback join. Keep the raw variety and grade, including `Other`, on the original observation.

| Shared entity field | Type and meaning |
|---|---|
| `id` | ID assigned once. Retain the entity across renames and retirement. |
| `names` | Object with exactly `en` and `hi`. |
| `names.en` | English display string. |
| `names.hi` | Hindi display string. Districts and markets may use null for a missing translation. An available Hindi name must differ from English after Unicode NFKC, case folding and whitespace normalization. |
| `locales` (optional) | Object keyed by syntactically well-formed BCP 47 tags, unique ignoring case. Omission or an empty object means no additional language evidence. For `hi` or `en`, the entry documents the matching base name. |
| `locales[tag].name` | Display string for the language tag. |
| `locales[tag].evidence` | String identifying the translation source or cached namedetails record. |
| `locales[tag].reviewed` | Boolean. False marks a name awaiting review, including transliterations. A reviewed Hindi variant must also differ from the English base name. |

| State or fee field | Type and meaning |
|---|---|
| `kind` | Enum string, `state` or `ut`. A roster entry can exist without a reporting alias. |
| `adminCode` | Unique ISO 3166-2 administrative code in `IN-XX` form. |
| `lgdCode` (optional) | Local Government Directory code for a state or UT. Use a positive JSON integer, unique among states and UTs. Omission or null means awaiting verification. |
| `fee` | State default fee object. On a market the whole field is optional. A supplied object always overrides the state, including an explicit unknown percentage. |
| `fee.feePct` | JSON number from 0 to 100 inclusive, or null for unknown. Percent of gross payable by the farmer. Zero is a verified zero deduction. |
| `fee.feeSource` | Dated rule's source string, or a note explaining an unknown. Null means no recorded source. Numeric percentages require a source. |
| `fee.feeAsOf` | Date of the fee source, or null for unknown date. Numeric percentages require a date. |

Registered wholesale markets inherit the state default when the fee object is absent. A source-only market has a null channel and an unknown percentage. Only reviewed wholesale channels can carry a numeric override. A fee dated after the requested day, or a market without a confirmed alias on that day, yields unknown. Pass explicit null through to publication. The seed preserves MP and UP's buyer-paid 0% and Punjab's unknown producer fee.

| Commodity field | Type and meaning |
|---|---|
| `category` | Classification string for review and display. |
| `sources` | Array of exact feed-label bindings. Empty allows a registered identity without a reported label. |
| `sources[].feed`, `.label` | Feed enum and exact source string. Each (feed, label) has at most one binding on any date, even if codes differ. |
| `sources[].code` | Opaque string or null for no reviewed code. Preserve leading zeroes in textual codes. Supply a numeric feed code as its exact decimal string. A supplied unfamiliar code goes to review. An omitted code uses the exact label. |
| `sources[].effectiveFrom`, `.effectiveUntil` | Inclusive first arrival date and exclusive end date. Null end means open. |
| `sources[].decisions` | Nonempty array of unit dispositions for this exact label, feed and interval. |
| `decisions[].stateIds` | Nonempty array of distinct state IDs or null for explicitly nationwide scope. All IDs must exist. |
| `decisions[].marketId` | Market ID restricting the decision to this reporting market, or null for all markets within the stated scope. A market restriction requires exactly its own state in `stateIds`. |
| `decisions[].basis` | Exactly `INR_per_quintal_comparable`, `excluded` or `pending_review`. |
| `decisions[].reason` | Explanation or reason code. Required nonblank string for excluded. Null means no additional explanation recorded for other decisions. |
| `decisions[].evidence` | String identifying the evidence for this feed, label and reporting scope. |
| `decisions[].reviewDate` | Date the disposition was reviewed. Applicability to an arrival day is governed by the binding interval, so a documented retrospective review can support replay. |

A state-wide and a market-specific decision for the same label cannot both cover the same context. Partition the evidence into disjoint scopes or withhold the label. No priority or list order can resolve an overlap. Missing scope produces a pending result. The basis decision precedes price screening for both comparison and history.

| Place field | Type and meaning |
|---|---|
| `stateId` | State ID for this district or market. |
| `lgdCode` (optional, district only) | Local Government Directory district code. Use a positive JSON integer, unique among districts across all states. Omission or null means awaiting verification. |
| `displayDistrictId` (market only) | District ID in the same state, or null until the display district is identified. The verbatim district is component 2 of the bound source tuple. Keep it even when a reviewed display correction points elsewhere. |
| `channel` (market only) | `wholesale`, `other` or null for unreviewed/source-only. |
| `succession` | Object on the successor, or null for no predecessor event. Allocate separate IDs for split, merge and changed premises. A rename uses an alias to the existing ID. |
| `succession.kind` | `split`, `merge` or `changed_premises`. |
| `succession.predecessorIds` | Array of distinct existing IDs in the same entity table. One predecessor for a split child or changed premises, at least two for a merge. Keep old rows. |
| `succession.effectiveFrom` | Date when succession took effect, strictly after any predecessor's succession. Successor aliases can begin on or after this date. |
| `succession.evidence` | String identifying the succession decision. |

MP-39 fills state and UT codes and MP-41 fills district codes from the Local Government Directory. State rows retain their separate ISO 3166-2 `adminCode`. [Local Government Directory](https://lgdirectory.gov.in/)

### Append-only aliases

| Binding field | Type and meaning |
|---|---|
| `id` | Unique binding ID, used when closing an open binding. |
| `kind`, `entityId` | Enum `state`, `district` or `market`, and an existing ID in the corresponding table. |
| `feed` | Feed enum. Record a binding for each feed where evidence supports the mapping. |
| `sourceTuple` | Array of exact strings. State has `[state]`, district has `[state, district]`, market has `[state, district, market]`. |
| `effectiveFrom`, `effectiveUntil` | Inclusive first arrival date and exclusive end date. Null end means open. |
| `decision` | `identity` for an established tuple, `rename` for a confirmed alias retaining the ID, or `pending` for a distinct allocated identity awaiting disambiguation. |
| `evidence` | String identifying the review decision or unresolved observation. |

A closing event has exactly three fields. `retires` is the ID of an earlier open binding, `effectiveUntil` is its exclusive end date, and `evidence` is the source string supporting closure. All three are required and non-null. Append the closing event and the replacement binding together. A rename must reference an ID established by an earlier event effective by the rename date. New spellings may coexist when evidence supports both. A feed/tuple cannot have overlapping intervals, even for the same ID. A state string cannot refer to different states on the same day across feeds. Every place binding must have continuous reviewed state coverage for its full interval. A pending identity cannot share a confirmed identity in an overlapping interval.

For a market split, merge or change of premises, close every predecessor alias in both feeds by the earliest succession date. The exclusive end may equal that date. Allocate separate IDs for distinct pending source tuples, including across feeds and nonoverlapping dates. The same exact tuple may share its pending ID across feeds. Close pending bindings before joining spellings under one ID through reviewed aliases.

Validate a candidate against the previously accepted registry before accepting a roster update. This checks the event prefix, retention of every allocated entity ID and the historical ownership of dated commodity bindings. A single snapshot cannot prove append-only history. Pin the accepted revision and keep it available for the next comparison.

## Python interface

Import from `pipeline.coverage`. Pass the observation's IST **arrival day** as a Python `datetime.date`. Feed is a required keyword on each resolver.

```python
load_coverage(root: Path, *, use_registry: bool = False) -> Coverage | Registry
Registry(directory: Path)
Registry.validate_successor(previous: Registry) -> None
Registry.resolve_state(label: str, *, feed: str, on: date) -> Resolution
Registry.resolve_district(source: tuple[str, str], *, feed: str, on: date) -> Resolution
Registry.resolve_market(source: tuple[str, str, str], *, feed: str, on: date) -> Resolution
Registry.resolve_commodity(label: str, *, feed: str, on: date, state_id: str | None,
                           market_id: str | None = None, code: str | None = None) -> Resolution
Registry.market_fee(market_id: str, *, on: date) -> dict
```

`Registry(directory)` reads the five named files from that directory. `load_coverage` takes the repository root. The default returns the v1 `Coverage` instance. Opting in returns a registry with ID-indexed `states`, `commodities`, `districts`, `markets` and a canonical `revision` digest. Treat these validated tables and returned review documents as read-only. The v1 runner continues to instantiate `Coverage` directly.

A `Resolution` contains `entity_id`, `basis`, `reason_code`, `review` (the matched decision dictionary or None) and `pending`. Reviewed places return their ID. An unresolved place returns a pending record and no resolved ID. A known commodity can retain its ID even when withheld. Only `result.comparable` authorizes a row to enter the subsequent ₹/q price screens.

`registry.pending` returns the run's distinct `PendingRecord` values as a frozenset. Each preserves `kind`, `feed`, arrival date `on`, raw `source_tuple`, `reason_code`, and the available `entity_id`, `state_id`, `market_id` and source `code`. A known pending place carries its allocated ID here. A new tuple has no allocated ID until an inventory update persists one. An unresolved district or market carries `state_id` only when its exact state label has a confirmed binding for the same feed and arrival day. Repeated calls deduplicate identical records. Count row occurrences from individual results and sort distinct records when writing coverage. Excluded decisions have their own reason and evidence and stay available for coverage counts.

| Rejection | Machine-readable result |
|---|---|
| Unrecognized or inactive state, district, market or commodity label | `unknown_state`, `unknown_district`, `unknown_market`, `unknown_commodity` |
| Explicit pending place | `ambiguous_state`, `ambiguous_district`, `ambiguous_market` |
| Known label with new code, missing review scope, pending unit, mismatched market context | `commodity_code_unreviewed`, `outside_reviewed_scope`, `unit_pending_review`, `invalid_market_context` |
| Reviewed exclusion | `commodity_excluded`, with the domain reason in `review["reason"]` |
| Predecessor market alias active on or after succession | `predecessor_alias_open` |
| Shared ID for distinct pending tuples or overlapping pending and confirmed bindings | `pending_identity_reused` |
| Unencodable decoded registry text | `unencodable_registry_text` with the affected filename in the error message |
| Invalid or duplicate LGD code | `invalid_lgd_code`, `duplicate_lgd_code` |
| Invalid registry, upgrade or API argument | `RegistryError.code`. For example, `duplicate_id`, `dangling_reference`, `overlapping_alias`, `conflicting_scopes`, `undated_fee`, `alias_history_rewritten`. Stop the candidate on these errors. |

### Downstream handoff

- **MP-39** edits the state and commodity arrays, supplies verified state LGD codes and dated per-feed unit decisions, and appends evidenced state aliases. Run `candidate.validate_successor(previous)` before accepting the revision. Reconcile observed labels and codes with resolver outcomes.
- **MP-41** reads the [market conflict inventory](census/market-conflicts.csv) and the [statewide holds](census/README.md#market-conflicts). Resolve both source tuples and review the denominator before partitioning an affected scope into disjoint market decisions.
- **MP-40/41** resolve exact inventory tuples against that revision. Read `states[id]["adminCode"]` for ISO checks and `row.get("lgdCode")` on state and district rows for LGD checks. Persist newly allocated place IDs, append bindings or closing events and record succession. Key geography and name evidence to those IDs. Retain reviewed display corrections and raw tuples independently.
- **MP-42** resolves state and market using the observation's feed and day, then calls `resolve_commodity` with the resolved state and optional resolved market. Pass None for an unresolved state so the row is withheld and the commodity can still enter the review queue. Missing market context can satisfy only a broader reviewed unit scope. Use `comparable` for both comparison and history, retain literal lots, apply existing screens, and use `market_fee` for a registered market. Publish an unknown fee for an unresolved market. Expose rejection counts and names from resolutions and the pending queue. Geography and channel eligibility still govern local ranking.
