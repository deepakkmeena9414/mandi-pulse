Fixed all five findings. The offline request-count test still records **exactly six data requests** for a cold manual Ujjain Soybean comparison. The zero-quote path uses five.

| Finding | Fix and regression test |
|---|---|
| Removed origin district | The picker retains the attempted crop. The test starts with saved Ujjain Soybean, tries Wheat during reconnect, and saves Dewas Wheat after Ujjain disappears. |
| Nearby-district shortcut | The shortcut revalidates through the shared pointer check. The test removes Dewas while the check is pending and verifies that the successor district picker opens with the saved Ujjain selection intact. |
| Change area state choice | The state choice waits for the pending check. The success case shows renamed Ujjain, and the 503 case keeps the predecessor districts with their original date and saved label. |
| Reported index fallback | When the successor index returns 503, the last validated crop list stays visible with its original date, a saved label, and Retry. The test verifies that Retry loads the successor once its index is readable. |
| Reported picker focus | When refresh removes the crop list while search is focused, focus moves to the **Reported prices** heading. |

Lint, typecheck, all **458 web tests**, both production builds, all three CI Python suites, and both release-gate cases passed.

| National entry | Gzip | Change from previous | Limit |
|---|---:|---:|---:|
| JavaScript | 109,057 B | +73 B | 109,300 B |
| CSS | 8,255 B | 0 B | 8,355 B |

Both evidence rows were added. The Chrome rerun remains with the maintainer. [Review](evidence/sessions/20261208-052558-review-natrefresh-3.md) · [Fix session](evidence/sessions/20261208-052603-fix-review-natrefresh-3.md)