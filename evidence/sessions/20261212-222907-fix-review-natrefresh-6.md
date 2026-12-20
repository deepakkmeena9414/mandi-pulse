Fixed all three findings and documented the Reported prices rules in [GrossPrices.tsx](web/src/components/GrossPrices.tsx).

- The directory uses the latest validated catalogue. Crop and page links inherit the displayed index’s release.
- Pointer checks run when needed on entry, reconnect, or Retry. Live and dated routes share one retired-shard recovery path.
- Saved pages are matched by release, state, crop, and page. Successful Retry consumes the check. A failed Retry permits one automatic follow-up, then waits for Retry or reconnect.

| Finding | Regression test |
|---|---|
| Retired fallback shard | Predecessor Tur returns 404. One pointer check recovers and opens successor Tur. |
| Offline page scope | With predecessor page 1 and successor page 2 saved, selecting successor page 1 shows an unavailable message and keeps the selector. Returning to page 2 makes zero fetches. |
| Retry budget | An ongoing outage triggers one automatic check on Back. Reopening the state makes zero pointer or health requests. An explicit Retry starts a new check. |

All round-3, round-4, and round-5 tests passed unchanged. The cold manual Ujjain Soybean comparison still uses **six data requests**, and the zero-quote path uses five. Lint, typecheck, all **469 web tests**, both production builds, all three CI Python suites, and both release-gate cases passed.

| National entry | Gzip | Limit |
|---|---:|---:|
| JavaScript | 109,057 B | 109,300 B |
| CSS | 8,255 B | 8,355 B |

Both evidence rows were added. Chrome verification for this change is pending. [Review](evidence/sessions/20261212-222851-review-natrefresh-6.md) · [Fix session](evidence/sessions/20261212-222907-fix-review-natrefresh-6.md)