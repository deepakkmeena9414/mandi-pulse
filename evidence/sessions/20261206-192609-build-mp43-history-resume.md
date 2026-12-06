MP-43 is complete. The packer produces deterministic v2 history parts, preserves exact-lot prices and receipt provenance, and replaces corrected points without adding carry-forward observations. The v1 goldens passed. The single Build row links the interrupted run and the completed continuation. [Packer](pipeline/v2/history.py) · [Completion summary](evidence/sessions/20261206-192609-build-mp43-history-resume.md) · [Evidence index](EVIDENCE.md)

### Part and index schemas

| Output | Wire shape |
|---|---|
| `history/{state}/{crop}/{part}.json` | `{schemaVersion: 2, releaseId, stateId, cropId, partId, receipts, lots}` |
| Receipt | `{id, date, fetchedAt, source}`. IDs are unique within the part. The receipt’s original arrival date must match the point’s offset date. |
| Lot and point | `{marketId, variety, grade, points}` with points `[offset, min, modal, max, receiptIndex]`. Offsets increase from 0 to 29, with 29 marking the promoted date. Receipt indices are zero-based and bounded by the part’s receipt array. Missing dates expand to null. |
| `history/{state}/{crop}/index.json` | `{schemaVersion: 2, releaseId, stateId, cropId, parts}`. Quote shards embed the same reference array in `history`. |
| Part reference | `[firstMarketId, lastMarketId, partId, splitLot]`. Ordinary references cover inclusive market ranges and use `null` for `splitLot`. Split references repeat the market ID and carry `[variety, grade]`. |

ADR 0011 permits release-scoped dictionary indices. The handset requires each part to carry its own receipt table and checks that table against the release manifest. The packer follows the handset’s offset convention and enforces its decoded limits of 1 MiB per part and 64 KiB per directory, alongside the gzip gates.

### MP-42 handoff

```python
pack_history(
    window: MergedWindow,
    *,
    release_id: str,
    fetched_at: str,
    project: Callable[[Decision], HistoryMarket | None],
) -> PackedHistory

PackedHistory.directory(state_id: str, crop_id: str) -> bytes
expand_part(raw: bytes, through: date) -> dict[ExactLot, dict[date, Prices | None]]
size_report(files: Mapping[str, bytes]) -> HistorySizeReport
```

`PackedHistory.parts` contains release-relative paths and bytes. `PackedHistory.indexes` maps `(state_id, crop_id)` to a `PairIndex`, a tuple of part references. MP-42 supplies the manifest capture time and projects eligible decisions to reviewed state, crop and market IDs from its roster. It embeds references in quote shards or emits `directory()` for history-only pairs.

The caller obtains the MP-36 window with `replay_window(archive, through, registry, *, execution_day, inventory, checkpoint=None)`. The packer calls `window.history()` and reads the selected decisions and merged-day provenance. The correction test also calls `window.current()` to verify that carry leaves the promoted-date history point null.

### Offline verification

| Fixture | Expected outcome verified | Test |
|---|---|---|
| Shared soybean and wheat fixtures | Canonical bytes match both parts and the directory. Inline references match the quote fixture. | `test_matches_shared_wire_fixtures` |
| Sparse and dense lots, last-day-only lot, several lots at one market, two MP crops and one UP observation | Exact triples and null dates round-trip. Each lot resolves once. Reversed input yields identical bytes. | `test_sparse_dense_last_day_and_reversed_order` |
| Historical correction and carry | Only the corrected date and receipt change. Carry adds no point. | `test_replayed_correction_replaces_only_its_date_and_carry_stays_null` |
| Oversized market with 140 lots | Split between exact lots, preserve every point, and reproduce bytes in reverse order. | `test_oversized_market_splits_only_between_lots` |
| Single lot at 65,536 and 65,537 gzip bytes | Accept the boundary and fail the build on the one-byte overrun. | `test_single_lot_at_limit_and_one_byte_overrun` |
| Compressible overrun and invalid input | Enforce the decoded part cap and reject invalid IDs, provenance, prices and ambiguous projections. | `test_rejects_raw_part_above_handset_cap`, `test_rejects_invalid_projection_and_receipt` |
| 30-day weekday-density fixture | Preserve 659,100 points across 254 commodities, 29 states and 1,479 pairs within the revision gates. | `test_weekday_density_stays_within_revision_gates` |
| Committed MP-36 audit slices | Reconcile three accepted points on 29 November and zero on 4 December. The pilot projection emits zero files. | `test_real_mp36_audit_slice` |

**Passed** — 241 pipeline tests, 37 CI Python tests, the Ruby capture workflow check, and an offline run of MP-45’s validator on seven generated parts, both directories and the inline references.

**Skipped** — one CI CloudFormation lint test because `cfn-lint` was absent.

### Measured size

| Output | Files | Raw bytes | Gzip bytes |
|---|---:|---:|---:|
| Synthetic 30-day parts | 1,502 | 31,115,886 | 10,464,249 |
| Synthetic parts plus a directory for every occupied pair | 2,981 | 31,405,561 | 10,649,929 |
| Largest synthetic part | 1 | 87,401 | 32,566 |
| Local audit replay, pilot projection | 38 | 319,822 | 70,296 |
| Local audit with a directory for every occupied pilot pair | 76 | 328,342 | 76,154 |
| ADR whole-revision limits | 12,000 | 157,286,400 | 41,943,040 |

The largest synthetic part came in below the 32 KiB target and the 64 KiB hard cap. With every directory included, synthetic history used 24.8% of the revision’s file cap, 20.0% of its raw byte cap and 25.4% of its gzip cap. MP-44 still needs to check the assembled revision and retained deployment.

The full local replay used saved rows with synthetic receipt clocks. MP-36 accepted 12,343 observations on 29 November, 18,643 on 4 December and 7,908 on 6 December before projection. The configured pilot projection emitted 3,044 points.

### Rollback

1. Disable history in shadow v2 assembly. Omit its parts and directories, emit empty quote `history` arrays, and clear `hasHistoryDirectory`.
2. On a failed gate, retain the last complete compatible revision. If a rollback is needed after deployment, use MP-44 to redeploy the known-good shell and data pair, keeping existing v1 history available.