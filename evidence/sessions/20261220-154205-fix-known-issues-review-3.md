Fixed all five findings. Comparison refreshes now run independently of picker navigation, preserve verified offline choices, and reuse validated district data. Reported prices handle removed pages and retain the newest saved state labels.

All five new regressions failed before the fixes and passed afterward. All fifteen earlier regressions remain green.

### Entry gzip

| Build | Before | After |
|---|---:|---:|
| National JS | 107,411 B | 107,465 B |
| Pilot JS | 104,958 B | 104,953 B |

Projected national cold peak is **144,368 B**, leaving 632 B below the gate. Chrome verification remains pending.

### Verification

- Lint, typecheck and both production builds passed.
- All 525 web tests passed normally and shuffled.
- Both release-gate cases passed.
- Python suites passed with 521 tests and six skips.

Added both requested rows to `EVIDENCE.md` using timestamp `20261220-154205`. No additional summary file was written.

No network, Chrome or git commands were used.