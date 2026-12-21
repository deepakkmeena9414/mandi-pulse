Fixed all three findings. Delayed refreshes now respect verification order, newer gross prices stay visible, and crop confirmation reuses verified picker documents.

All three new regressions failed before the fixes and passed afterward. All 20 earlier regressions remain unchanged and passing.

### Entry gzip

| Build | Before | After |
|---|---:|---:|
| National JS | 107,465 B | 107,663 B |
| Pilot JS | 104,953 B | 104,964 B |

Projected national cold peak is **144,570 B**, approximately 430 B below the gate. Chrome verification remains pending.

### Verification

- Lint, typecheck and both production builds passed.
- All 528 web tests passed normally and shuffled with two workers.
- Both release-gate cases passed.
- All four Python suites passed, with 521 tests passing and six skipped.

Added both requested rows to `EVIDENCE.md` using timestamp `20261221-110252`. No additional summary file was written.

No network, Chrome or git commands were used.