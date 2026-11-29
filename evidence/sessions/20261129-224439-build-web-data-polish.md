Implemented Track D in `web/`. Today opens on the published Grade A radish quotes with a **+₹9,200 per-trip estimate for Kalanaur versus Tanda Urmur**. The estimate uses clearly labeled example trip costs and loses its winner treatment when the quotes become stale. Lot confirmation is inline, freshness appears once, and amounts of ₹100 or more display as whole rupees.

Added `#/health`, exact-lot mandi history with a lazy 30-day chart and dated table, and an installable PWA that keeps validated bundles together for offline use. The direction band shows **Not enough history** for the current snapshot. The [offline data generation command](~/Desktop/mandi-pulse-worktrees/web/web/AGENTS.md) is documented.

**Verification:** All 72 Vitest tests passed, along with lint, typecheck, and the production build. A production jsdom and service-worker smoke test exercised the real snapshot, mixed-release rejection, saved health and history, and offline trip editing.

**Bundle sizes:** Main JS 96.15 kB gzip, CSS 6.59 kB gzip, and the lazy chart 0.82 kB gzip. Estimated first-route assets including data and active fonts total **119 KiB in English** and **148 KiB in Hindi**.

The `ux-polish` subagent ran, and I applied its findings on conditional wording and stale quotes. Browser access was unavailable, so the 320 px visual checks, Android install and reload, axe, TalkBack, and slow-3G measurements remain open. Field verification and direction evaluation also remain release gates. [Build evidence](~/Desktop/mandi-pulse-worktrees/web/web/evidence/track-d.md)