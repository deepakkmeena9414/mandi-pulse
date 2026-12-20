Both accepted findings are fixed.

- **P1** — Backfill now covers every verified pair in the assembly cache, including the frozen pilot, without additional downloads.
- **P2** — Controller changes immediately clear artwork and invalidate pending reads. Replacement lookups wait for activation.

**All requested offline gates passed.** Both web runs passed 457 tests, including shuffle seed `20261218`. Python passed 521 tests with six optional skips. Lint, typecheck, both production builds and both release-gate cases passed.

| Entry gzip | Pilot | National |
|---|---:|---:|
| JavaScript | 104,892 B | 107,978 B |
| CSS | 7,935 B | 8,461 B |
| JavaScript change | −22 B | −23 B |

No cold-path bytes were added. I removed the redundant idle-loading option while preserving existing production behaviour.

Both requested evidence rows are in `EVIDENCE.md`, using timestamp `20261218-221658`.

No Chrome, network or Git operations were performed. Browser transfer measurements remain unverified.