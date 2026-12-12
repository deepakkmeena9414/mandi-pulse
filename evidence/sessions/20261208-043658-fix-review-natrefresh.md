Fixed all seven findings from the national refresh review.

**Rule A — Committing.** A choice becomes the saved live selection only after a fresh `latest.json` check validates it. A choice made during reconnect shares the in-flight check. An already downloaded crop can still open as a saved comparison while offline, with the last live selection kept for the next launch.

**Rule B — Browsing.** When the pointer is unavailable, Reported prices, location, picker browsing and Data Health use the last validated release wherever its data is available, with the original capture date and a saved-data label.

| Finding | Fix and regression test |
|---|---|
| 1. Reconnect selection | Selecting Wheat while reconnect is pending waits for validation. The successor removes Wheat, so the saved selection and Wheat cache stay untouched. |
| 2. Change area | Opening Change area rechecks the catalogue when idle. The test picks up a renamed state without reconnecting. A second test checks that returning to the comparison mid-check keeps its crop picker consistent. |
| 3. Reported prices | With `latest.json` returning 503, the test browses through to predecessor price rows with the saved label and capture date. |
| 4. Location | After reconnect returns 503, the test resolves Ujjain from the predecessor’s geography. |
| 5. Shortlist focus | When refresh removes the focused Ujjain suggestion, focus moves to **Use my current location**. |
| 6. Excluded crops | The disclosure stays mounted and focused when activated and when its report arrives. |
| 7. Data Health Retry | Retry keeps focus through a release change and a failed successor health read. A separate coverage test checks that the predecessor count clears before the successor date is shown with coverage. |

Two `main`-parity cases reopen a saved comparison offline, then visit Reported prices, use location and browse the picker. The committing case checks that previewing another downloaded crop preserves the saved live selection. The browsing case also verifies cached Data Health.

Lint, typecheck, all **444 web tests**, both production builds, all three CI Python suites and both Pages release-gate cases passed.

| National entry | Gzip | Change from PR #48 | Allowed |
|---|---:|---:|---:|
| JavaScript | 108,828 B | +718 B | +900 B |
| CSS | 8,255 B | 0 B | +100 B |

Both evidence rows were added. [Review](evidence/sessions/20261208-043642-review-natrefresh.md) · [Fix session](evidence/sessions/20261208-043658-fix-review-natrefresh.md)