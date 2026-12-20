Fixed all six findings. The offline harness confirms **exactly six data requests** for a cold manual Ujjain Soybean comparison.

**Refined Rule A.** A selection can reuse the displayed live pointer only if this page validated that exact pointer, connectivity stayed uninterrupted, and the check remains current. A saved fallback, connection transition, or failed check requires revalidation. A selection shares any check already in flight.

| Finding | Fix and regression test |
|---|---|
| Cold request count | The manual test asserts `latest.json` → `health.json` → `catalogue.json` → `states/mp.json` → `districts/mp-ujjain.json` → `quotes/mp/soybean.json`. The zero-quote test is back to five requests because it skips the quote shard. Separate tests require revalidation after reconnect and after a failed check. |
| Removed crop | The successor picker removes Wheat, offers Buckwheat, and keeps the last-good comparison available. The test verifies that Wheat stays unsaved and Buckwheat can be selected. |
| Data Health | When stable `health.json` returns 503, the previous slot is labelled saved with its original time. Coverage remains visible, and Retry restores the live status once the check succeeds. |
| Reported prices | A direct visit rechecks the pointer on reconnect. Tests cover both the successor catalogue and the dated fallback after a 503. |
| GPS retry focus | A successful keyboard retry moves focus to the shortlist heading. |
| Exclusions retry focus | A successful retry returns focus to the **Excluded crops** disclosure. |

Lint, typecheck, all **452 web tests**, both production builds, all three CI Python suites, and both Pages release-gate cases passed. The frozen-replay Chrome rerun remains with the maintainer.

| National entry | Gzip | Change from PR #48 | Allowed |
|---|---:|---:|---:|
| JavaScript | 108,984 B | +874 B | +900 B |
| CSS | 8,255 B | 0 B | +100 B |

Both evidence rows were added. [Review](evidence/sessions/20261208-045445-review-natrefresh-2.md) · [Fix session](evidence/sessions/20261208-045445-fix-review-natrefresh-2.md)