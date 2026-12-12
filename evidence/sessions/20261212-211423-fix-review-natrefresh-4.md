Fixed all four findings. The offline test still records **exactly six data requests** for a cold manual Ujjain Soybean comparison. The zero-quote path uses five.

| Finding | Fix and regression test |
|---|---|
| Saved Tur page | The offline directory takes precedence over the loaded index. The test saves only page 2 and reopens it offline with zero fetches. |
| Failed reported index | The predecessor list, date, and Retry stay on the failed route. The test verifies that Retry remains visible after another failure and Back opens the successor’s state directory. |
| Cancelled Change area check | Offline state selection opens the saved district list immediately. The test reaches Ujjain while the cancelled pointer response is still held, with zero fetches. |
| One-shot Retry | A completed pointer check consumes Retry. The test verifies that selecting Tur afterward fetches only its price shard. |

Lint, typecheck, all **462 web tests**, both production builds, all three CI Python suites, and both release-gate cases passed.

| National entry | Gzip | Change | Limit |
|---|---:|---:|---:|
| JavaScript | 109,064 B | +7 B | 109,300 B |
| CSS | 8,255 B | 0 B | 8,355 B |

Both evidence rows were added. The Chrome rerun remains with the maintainer. [Review](evidence/sessions/20261212-211410-review-natrefresh-4.md) · [Fix session](evidence/sessions/20261212-211423-fix-review-natrefresh-4.md)