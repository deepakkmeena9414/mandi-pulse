# Mandi Pulse data pipeline

Run from the repo root with Python 3.10+ on macOS or Linux. The pipeline uses only the standard library.

```sh
python3 -m unittest discover -s pipeline/tests

python3 -m pipeline run --date 2026-11-29 \
  --offline data/snapshots/2026-11-29.json \
  --archive-dir /tmp/mandi-pulse-archive --output-dir /tmp/mandi-pulse-site

# Live collection for today's IST arrival date
python3 -m pipeline run
```

For live collection, set `DATA_GOV_IN_API_KEY` in the environment or in the repository's local `.env`. Scheduled jobs should use the environment. Live collection requests the national feed with an exact arrival-date filter. Add `--date YYYY-MM-DD` to override the target. Offline runs use the recorded fixture clock and accept either a snapshot or scripted pages. A failed, partial or empty attempt exits with code 1 and records public health when storage is writable.

## Coverage and an output tree

Edit [coverage.json](../config/coverage.json) to change enabled states or crops. Set `enabled` to `false` on a state or crop to retire it from publication while retaining its configured identity. Crops apply to all enabled states by default. An optional `stateIds` list narrows a crop. Preserve IDs when editing display names. Exact source labels govern matching. The catalogue exports the same coverage and owner defaults used by the pipeline.

- `data/archive/YYYY-MM-DD/` holds gzipped raw records by checksum, capture receipts under `captures/`, and screened revisions under `screened-v2/{configRevision}/`. Quarantine entries identify rows by zero-based index. Review lists include unknown source labels and spelling candidates. Exclusions reconcile as exact duplicates plus equivalent quotes plus quarantined rows. Individual quarantine reasons can overlap.
- `pipeline/dist/data/v1/latest.json` is the stable manifest. Its site-relative `basePath` and `cataloguePath` point to an immutable release. Within the catalogue, `rulesPath` and `boundaryPath` are relative to the release base. The release includes current state/crop quotes, 30 calendar days per market and exact lot, and a copy of complete-capture health. Null history prices mark missing observations.
- `pipeline/dist/data/v1/health.json` records the latest attempt and identifies the release its quality and coverage describe. Attempt order uses target date first and attempt time second. A failed attempt preserves the existing price pointer. Historical corrections can update the release while keeping a newer attempt's status and recalculating its gaps.

Read `latest.json` first, then use stable health when its `lastComplete.releaseId` matches the manifest. If stable health is missing or its release differs, use the manifest's `basePath/health.json` for release details. A separately recorded newer attempt still supplies the attempt fields. Compute its gaps over its 30-day window using the manifest release's gaps plus the dates after that release's arrival date. With no manifest, use stable health when `lastComplete` is null. The pipeline's `read_health()` implements this lookup.

Keep the archive outside the public output. Use the same archive and output paths for scheduled runs. The archive lock serializes collection and publication, and previous releases remain readable. GeoJSON boundaries are empty pending district boundary work. Reporting markets without a reviewed entry receive stable IDs from their exact source tuples and have no configured serving crops or route eligibility. The plan's market-gate, distance, fee, and route-validation work will populate those fields.
