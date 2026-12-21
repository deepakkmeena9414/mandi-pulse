Fixed both regressions. Same-release refreshes now preserve the latest verification metadata, and saved districts reopen offline without requests.

Both new regression tests failed before the fixes and passed afterward. All 23 earlier regressions remain green.

| Entry gzip | Before | After |
|---|---:|---:|
| National JS | 107,663 B | 107,683 B |
| Pilot JS | 104,964 B | 104,957 B |

Projected national cold peak is **144,585 B**, leaving 415 B below the gate. Chrome verification remains pending.

All requested gates passed, including 530 web tests normally and shuffled, both production builds, both release-gate cases, and 521 Python tests with six skips.

Added both evidence rows using timestamp `20261221-113131`. No additional summary file was written.

No network, Chrome or git commands were used.