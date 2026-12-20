Fixed all three review findings without reopening the original nine issues.

- Back to saved preserves comparison refreshes.
- Retry retains validated picker files and rechecks the release.
- Cancelled selections cannot write to the cache after waiting for a Web Lock.

All three new regression tests failed before the fixes and passed afterward.

### Entry gzip

| Build | Before | After |
|---|---:|---:|
| National JS | 107,340 B | 107,412 B |
| Pilot JS | 104,927 B | 104,922 B |

Projected national cold peak is **144,316 B**, leaving 684 B below the gate. Chrome verification remains pending.

### Verification

- Lint, typecheck and both production builds passed.
- All 517 web tests passed normally and shuffled.
- Both release-gate cases passed.
- Python suites passed with 521 tests and six skips.

Added both requested rows to [EVIDENCE.md](EVIDENCE.md), using timestamp `20261220-145336`. No additional summary file was written.

No network, Chrome or git commands were used.