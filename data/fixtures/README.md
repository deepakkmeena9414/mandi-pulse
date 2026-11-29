# Offline pipeline fixtures

`patti-low-prices.json` and `punjab-markets.json` extract the relevant quotes from the [saved 29 November snapshot](../snapshots/2026-11-29.json). The Punjab fixture includes Ahmedgarh's reported Sangrur label, the differing Ghanaur potato grade, and the matching Kalanaur and Tanda Urmur radish lot.

`screening-adversarial.json` adds synthetic exact copies, conflicting prices, invalid fields, an unknown exact label, flat bounds and a long decimal price. The remaining files script empty results, an empty page after a prefix, offset drift and an interrupted capture.
