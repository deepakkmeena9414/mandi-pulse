Fixed all three accepted findings. Reconnect reuses validated district data, removed gross coverage shows the successor’s no-reports message, and matching saved-release labels now distinguish copies and pages in Hindi and English.

All three new regressions failed before the fixes and passed afterward. All twelve earlier regression tests remain green.

### Entry gzip

| Build | Before | After |
|---|---:|---:|
| National JS | 107,412 B | 107,411 B |
| Pilot JS | 104,922 B | 104,958 B |

Projected national cold peak is **144,315 B**, leaving 685 B below the gate. Chrome verification remains pending.

### Verification

- Lint and typecheck passed.
- All 520 web tests passed normally and shuffled.
- Both production builds and release-gate cases passed.
- Python suites passed with 521 tests and six skips.

Added both requested rows to `EVIDENCE.md` using timestamp `20261220-152123`. Existing session evidence was untouched. No additional summary file was written.

No network, Chrome or git commands were used.