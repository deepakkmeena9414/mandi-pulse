Fixed crop coverage on `fix/crop-coverage-from-reports`. Indore, Badnawar, Manawar and Gandhwani now rank for Ujjain soybean using their existing district routes and exact-lot quotes.

The offline rebuild used the saved 30 November snapshot. Its raw checksum differs from the India-runner capture, but the exact-lot wholesale markets and published distances match across all four comparisons. [Published release](https://deepakkmeena9414.github.io/mandi-pulse/data/v1/latest.json) · [Rebuilt manifest](/tmp/mandi-rebuild-2026-11-30.yUiY2p/site/data/v1/latest.json)

| District and crop | Exact lot | Before | After |
|---|---|---:|---:|
| Ujjain soybean | Soyabeen / FAQ | 6 | 13 |
| Dhar soybean | Soyabeen / FAQ | 6 | 14 |
| Gonda common paddy | Common / FAQ | 9 | 11 |
| Rewa wheat | Mill Quality / FAQ | 4 | 4 |

Dhar and Rewa still require manual distances to establish the nearest baseline and show gains.

| Item | Fix | Test | Status |
|---|---|---|---|
| Reporting coverage | Complete captures add dated `firstSeen` and `lastSeen` evidence to the restored bundle. | Day-two discovery, bundle restore and Ujjain golden | Passed |
| Expiry and overrides | Coverage expires after 30 days without a report. Config pins and exclusions take precedence. | Expiry boundary, renewal and override precedence | Passed |
| Route and app compatibility | Existing district routes serve all covered crops. | App validators accepted all 125 route shards. App ranking reproduced the four counts above. | Passed |
| Regression and docs | Updated the [pipeline README](~/Desktop/mandi-pulse/pipeline/README.md) and [plan](~/Desktop/mandi-pulse/docs/02-plan.md). | 51 pipeline, 7 release and 160 web tests | Passed |