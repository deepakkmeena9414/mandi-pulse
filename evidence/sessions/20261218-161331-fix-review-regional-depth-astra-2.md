All three accepted findings are fixed.

- **P1** — Backfilled verified photo associations on every deployment without additional archive downloads. The legacy migration and rollback replay passes.
- **P2** — Welcome invalidates artwork on worker activation, rechecks the active cache on delayed reads and discards stale in-flight responses.
- **P3** — Isolated lazy imports and spies. Shuffle seeds 1, 2 and 3 pass.

**All requested offline gates passed**, including 456 web tests in both normal and shuffled order, both production builds, all Python suites and both release-gate cases.

| Entry gzip | Pilot | National |
|---|---:|---:|
| JavaScript | 104,914 B | 108,001 B |
| CSS | 7,935 B | 8,461 B |

The national cold-path bundle comparison decreased by **30 B in Hindi and 29 B in English**. Browser measurements remain unverified because Chrome was not launched.

Both requested evidence rows are in `EVIDENCE.md`. No network, Git or ledger operations were performed.