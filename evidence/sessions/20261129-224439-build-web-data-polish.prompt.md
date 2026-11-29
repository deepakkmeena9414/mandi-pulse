BUILD stage, track D: **real data, data health, mandi history, offline PWA and a premium polish pass** for the Mandi Pulse web app. You are on branch `feat/web-data-polish` in a git worktree. A parallel track is building CI/deploy in `.github/`, so stay inside `web/`.

First read: root `AGENTS.md`, `web/AGENTS.md`, `docs/02-plan.md` (UX spec and the v1 publish contract), `docs/design-system.md`, `pipeline/README.md` (what the publisher actually outputs), and `docs/backlog.md` (MP-12, MP-13, MP-14, MP-15, MP-16, MP-23).

## Implement
1. **Real data (finish MP-12):** load the published v1 bundle at runtime from `data/` relative to the app base (`/mandi-pulse/data/…` on Pages; served from `web/public/data/` in dev). Generate a dev copy by running the pipeline offline on `data/snapshots/2026-11-29.json` into `web/public/data/` (document the command; don't hand-write data). Keep the typed fixture only for tests. Validate the bundle shape at runtime and show a clear error state if it's invalid. Mixed releases must never combine.
2. **MP-13 Data health page** at a shareable hash route (`#/health`) that opens before onboarding: attempt status separate from current data, IST times, last good release, coverage by state and crop, exclusion counts by reason, and stale/missing mandis.
3. **MP-14 Mandi detail** with a 30-day chart (lazy-loaded; uPlot or a tiny custom SVG chart, whichever is lighter): min–max ribbon, modal line, gaps breaking lines, single-day point, and a dated table. Exact lot only.
4. **MP-15 direction band**: implement per the plan with its gate (show "not enough history" until the gate passes, which is expected now).
5. **MP-16 offline PWA**: manifest + service worker under the repo base; cache the shell, fonts and the selected data shards; warm offline reload shows dated data; never mix releases. No new heavy dependencies (a small hand-written service worker is fine).
6. **Premium polish pass (MP-23)**. Use the `ux-polish` subagent defined in `.codex/agents/ux-polish.toml` for a visual and copy review if subagents are available to you, and apply its findings. Required changes:
   - **Answer first:** Today must open with the hero answer ("Sell at Kalanaur: +₹9,200 this trip") using the default lot; move lot confirmation into an inline, non-blocking "Your lot: Radish · Grade A · Change" row.
   - Show freshness once in the header ("Today's quotes · 29 Nov"), with per-card chips only when a quote is older than the header date.
   - Whole rupees for ₹ amounts ≥ ₹100 (₹1,640, not ₹1,640.00); keep exact decimals internally.
   - Clear hierarchy, generous spacing, tabular numerals, smooth 200–300 ms transitions (respect reduced motion), polished light and dark themes, 48 px targets, a 320 px layout, Hindi parity for all new strings.

## Tests (required)
Vitest (+ jsdom) for: bundle loading and validation, release mixing prevention, health view states (ok / failed / partial / stale / offline), chart data transforms (gaps, single day), direction gate boundaries, formatting rules, and the answer-first Today flow. Keep all existing tests passing.

## Rules
- No runtime LLM, analytics or paid APIs. Do not touch `pipeline/` source, `.github/` or `config/`. Do not run git commands (repo metadata is read-only in this sandbox).
- `npm test`, `npm run lint`, `npm run typecheck` and `npm run build` must pass. Keep `web/AGENTS.md` true.
- Finish with: what changed, test and build results, bundle sizes, whether the ux-polish subagent ran, and what remains.
