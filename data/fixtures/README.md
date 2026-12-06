# Offline pipeline fixtures

`patti-low-prices.json` and `punjab-markets.json` extract the relevant quotes from the [saved 29 November snapshot](../snapshots/2026-11-29.json). The Punjab fixture includes Ahmedgarh's reported Sangrur label, the differing Ghanaur potato grade, and the matching Kalanaur and Tanda Urmur radish lot.

`screening-adversarial.json` adds synthetic exact copies, conflicting prices, invalid fields, an unknown exact label, flat bounds and a long decimal price. The other capture fixtures script empty results, an empty page after a prefix, offset drift and an interrupted capture.

The MP-34 transport fixtures contain raw rows in source order. Their tests supply synthetic HTTP metadata, page boundaries and timing. The capture fingerprints below match the [nationwide audit](../../docs/03-nationwide-plan.md#audit).

| Fixture | Audit input and SHA-256 | Rows |
|---|---|---|
| `transport-historical-2026-12-04.json` | `hist-2026-12-04.json` · `f0d6d06badbe8deba86a580ebc6d48003148e1ccaeb8fbbe9612f33eeb2f202b` | 14 rows, including decimal prices and all three Raghogarh wheat FAQ rows |
| `transport-daily-2026-12-06.json` | `daily-2026-12-06-1515ist.json.gz` · `5506611c18ebaa6f88b40614f3a1d858c0623117bd5d24a333d6a53ffe8794cd` | 10 lower-case rows, including the 8498.6700000000001 Anchal banana modal |
