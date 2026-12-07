# Fix · 8 Dec 2026 · national refresh hardening

Codex workspace session · `fix-national-refresh` · gpt-6.2-sol · high · see ledger

A refresh can finish during picker navigation, private location resolution or a separate health read. A mixed release can make a previously saved quote look live or show a pickup area that no longer matches the quoted release. The work closes the four findings in the [v10 delta review](20261208-034640-review-v10-ui-6.md).

## Displayed release

[NationalFlow](../../web/src/components/NationalFlow.tsx) publishes one immutable snapshot with the entry, its live or saved status, and the release-scoped picker and comparison data. The [reader](../../web/src/lib/v2-comparison.ts) returns the entry, state and district together, including after a retired-shard retry. A comparison parked while browsing another area is restored as one snapshot. Navigation, search and open panels have their own state. A refresh does not navigate. Data Health keys its dated coverage to the displayed entry and continues to fetch the mutable status separately.

1. A choice from a saved fallback rereads `latest.json`. The saved warning stays visible until a validated live selection replaces the cached one.
2. Location opens a picker from the displayed live entry. If the release changes during a geography read, the pending location request resolves against the successor. Coordinates stay on the device for the duration of the request.
3. The picker clears a category removed by the successor and keeps the search text.
4. Paging resets for the successor. If a release removes the focused option or Show more, focus returns to search.

## Offline race harness

The [integration harness](../../web/src/NationalFlow.test.tsx) controls when the next `latest.json` response completes. It keeps predecessor files readable and promotes a synthetic successor that removes Wheat, the vegetable category and enough crops to eliminate Show more. The saved-fallback variant removes the saved Soybean crop and keeps Wheat.

| Screen at release arrival | Assertion |
|---|---|
| Today | Capture and district label advance together. The trip editor, route and focus stay in place. |
| State picker | Hindi search and focus survive catalogue replacement in dark mode. |
| Crop picker | Search persists. The removed category resets. Removed Wheat and Show more return focus to search. Buckwheat loads from the successor. |
| Open exclusions panel | The panel, search and focus persist while the displayed report advances. |
| District picker | The route, search and focus persist while the district label and capture advance. Location works after the refresh. |
| GPS prompt and geography lookup | The picker stays in place until the farmer's request resolves against successor geography. |
| Data Health | The old market count disappears when the new capture appears. The route and focus remain in place as coverage finishes loading. |
| Reported-price directory | Catalogue, capture and options advance with search and focus intact. |
| Saved fallback | The predecessor stays marked as saved while the new choice awaits validation. Wheat opens from the successor after confirmation. |

## Gates

Lint, typecheck, all 434 web tests, both production builds and both Pages release-gate cases passed. The three CI Python suites passed with their existing skips.

| Python suite | Tests | Skipped |
|---|---:|---:|
| `pipeline/tests` | 315 | 5 |
| `scripts/ci` | 133 | 1 |
| `scripts/geo/tests` | 47 | 0 |

National entry assets were measured at gzip level 6 using the filenames in the built HTML.

| Asset | PR #48 gzip | This build gzip | Change |
|---|---:|---:|---:|
| JavaScript | 108,110 B | 108,410 B | +300 B |
| CSS | 8,255 B | 8,255 B | 0 B |
