Fixed all four findings. All round-3 and round-4 regression cases passed again.

| Finding | Fix and regression test |
|---|---|
| Fallback crop links | Tur loads from the dated predecessor index. The test records only the predecessor price-shard request and verifies that Back still reaches the successor catalogue. |
| Offline first page | An explicit `/001` reopens the cache entry stored as `first` when its validated page ID matches. The offline selector test switches from page 2 to page 1 with zero fetches. |
| Failed Retry | A failed pointer check leaves Retry pending. The rollback test verifies exactly one new pointer check on Back. The successful Retry test still fetches only the price shard when Tur is selected afterward. |
| Offline directory dates | The saved directory omits the comparison release’s header. The test verifies that opening saved Tur still shows its own successor capture date. |

The cold manual Ujjain Soybean comparison still uses **exactly six data requests**. The zero-quote path uses five. Lint, typecheck, all **466 web tests**, both production builds, all three CI Python suites, and both release-gate cases passed.

| National entry | Gzip | Change | Limit |
|---|---:|---:|---:|
| JavaScript | 109,059 B | −5 B | 109,300 B |
| CSS | 8,255 B | 0 B | 8,355 B |

Both evidence rows were added. The Chrome result for this change is pending. [Review](evidence/sessions/20261212-214719-review-natrefresh-5.md) · [Fix session](evidence/sessions/20261212-214737-fix-review-natrefresh-5.md)