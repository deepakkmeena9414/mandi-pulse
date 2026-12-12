- **P1 · Cold comparison.** The audit now charges regional requests by when they start, including responses that arrive after useful paint. Cold Welcome shows the localized place name and in-shell artwork. Welcome reads photos from the active shell cache, and Today loads them after the comparison paints. Tests cover an empty cache, a cache hit, and a photo available only in the previous cache.
- **P2 · Photo withdrawals.** Deployment resolves companion hashes across verified archives before copying the shell. The regression deploys a full-size-only archive followed by a two-size archive, withdraws the compact hash, and verifies that both sizes stay removed on redeploy and rollback.

The largest national comparison projects to **144,917 B in Hindi** and **142,701 B in English**, each across **13 foreground requests**, including six data requests. The maintainer’s Chrome rerun will verify the waterfall.

| Gzipped entry | Pilot | National |
|---|---:|---:|
| JavaScript | 105,192 B | 108,242 B |
| CSS | 7,935 B | 8,461 B |

All requested offline gates passed with their existing skips, including 447 web tests, both production builds, and the release-gate test.