Fixed all nine national refresh issues. Each new regression failed against the unchanged checkout and passed after the fixes. Updated the nationwide plan and added the requested evidence row.

### Entry gzip

| Build | Before | After | Change |
|---|---:|---:|---:|
| National JS | 107,180 B | 107,340 B | +160 B |
| Pilot JS | 104,900 B | 104,927 B | +27 B |
| National CSS | 8,461 B | 8,461 B | — |
| Pilot CSS | 7,935 B | 7,935 B | — |

**Projected national cold peak: 144,243 B**, leaving 757 B below the gate. Chrome verification remains pending, as requested.

### Verification

- Lint and typecheck passed.
- All 514 web tests passed normally and shuffled.
- Both production builds and both release-gate cases passed.
- Python suites passed with 521 tests and six skips.

The [evidence row](EVIDENCE.md) links to `20261220-140650-fix-natrefresh-known-issues.md`. No additional summary file was written.

No network, Chrome or git commands were used. Consequently, I could neither create nor verify the requested branch. Changes remain in the current checkout.