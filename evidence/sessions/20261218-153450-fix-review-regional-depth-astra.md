All four accepted findings are fixed on `feat/regional-depth`.

| Finding | Fix and regression |
|---|---|
| P1 · Withdrawals | Persist verified variant associations at publication. The truncated expired archive replay passes, including the next deployment and rollback. |
| P2 · Art-only regions | Independent photo fixtures and inventory-derived credit counts. Temporary `--remove mp` replay passes all 454 web and 15 regional tests. |
| P3 · Welcome | The active shell alone supplies the manifest. A predecessor-only manifest loads no RegionArt code. |
| P3 · Tablet | At 800 px and 1× density, the selection test chooses the 640 px JPEG. |

**All requested offline gates passed**, including both production builds, all three CI Python suites, lint, typecheck and both release-gate cases. Existing skips remain.

| Entry gzip | Pilot | National |
|---|---:|---:|
| JavaScript | 104,941 B | 108,020 B |
| CSS | 7,935 B | 8,461 B |

The local cold-path comparison decreased by **17 B in Hindi and 19 B in English**. I used Vite’s native preload fallback to offset the cache lookup code. Layout CSS is unchanged.

Both evidence rows are in `EVIDENCE.md`. Chrome was not launched, so the updated browser waterfall remains unmeasured. No Git, network or ledger operations were performed.