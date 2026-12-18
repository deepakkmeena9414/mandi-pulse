Fixed both findings and updated the rules in [GrossPrices.tsx](web/src/components/GrossPrices.tsx).

| Finding | Fix and regression test |
|---|---|
| Failed crop download | A crop selected from the list can reopen the last validated saved copy from any release. The test verifies that a successor Tur 503 restores the predecessor’s dates, saved label, and Retry. Once the shard recovers, Retry opens successor Tur. |
| Failed reconnect during pagination | The selector keeps its release until a replacement page loads. The test keeps the successor selector mounted through a failed reconnect and a second disconnect, then reopens saved page 2 with zero fetches. |

All existing tests passed unchanged. Cold manual Ujjain Soybean still uses **exactly six data requests**. Lint, typecheck, all **471 web tests**, both production builds, all three CI Python suites, and both release-gate cases passed.

| National entry | Gzip | Limit |
|---|---:|---:|
| JavaScript | 109,055 B | 109,300 B |
| CSS | 8,255 B | 8,355 B |

Both evidence rows were added. [Review](evidence/sessions/20261213-110613-review-natrefresh-7.md) · [Fix session](evidence/sessions/20261213-110613-fix-review-natrefresh-7.md)