# Mandi Pulse

Help a farmer compare the estimated net proceeds for the same lot at nearby mandis. Show transport, fee, load, distance origin, nearest covered mandi and quote date. Field verification governs trip advice.

## Stage and layout

Plan-stage repository. The exploration scripts and saved observations run today. Implementation directories contain scoped guidance. The PWA, scheduled publisher, bot, tests and deployment are planned.

| Path | Responsibility |
|---|---|
| docs/01-understand.md, data/samples/, data/snapshots/ | Source findings, request samples, raw captures and geography |
| scripts/explore/ | Python standard-library fetcher and offline profiler |
| docs/02-plan.md, docs/adr/, docs/design-system.md, docs/backlog.md | Product contract, choices, visual rules and issues |
| pipeline/ | Planned Python ingest, cleaning, archive and publishing |
| web/ | Planned Vite, React, TypeScript, Tailwind and lazy uPlot PWA |
| config/ (planned) | Coverage, exact source labels, verified geography, vehicle and fee data |
| EVIDENCE.md, evidence/ | Lifecycle index, run ledger and session artifacts |
| .codex/agents/ | Custom Codex subagent roles (test-writer, reviewer, data-quality, ux-polish) |

## Commands from the repo root

| Status | Command | Effect |
|---|---|---|
| Available, offline | `python3 scripts/explore/profile.py data/snapshots/2026-11-29.json --geography data/snapshots/2026-11-29-district-adjacency.json` | Prints full profile. Read-only. |
| Available, offline | `python3 scripts/explore/profile.py` | Rebuilds data/samples/combined.csv from sample pages and prints sample profile. |
| Available, live collection only | `python3 scripts/explore/fetch_snapshot.py` | Reads DATA_GOV_IN_API_KEY from local .env, requests the current IST date and writes dated JSON/CSV. Re-running overwrites that day’s exploratory files. |
| Available, offline | `python3 -m unittest discover -s pipeline/tests`, `python3 -m unittest discover -s scripts/ci` | Pipeline unit, golden and publication tests |
| Available, offline | `python3 -m pipeline run --date 2026-11-29 --offline data/snapshots/2026-11-29.json --seed --archive-dir pipeline/.tmp/seed/archive --output-dir pipeline/.tmp/seed/site` | Builds a labelled seed bundle from the saved snapshot. |
| Available, after `npm ci` in `web/` | `npm --prefix web run dev`, `npm --prefix web run build` | Local PWA and production bundle |
| Available, after `npm ci` in `web/` | `npm --prefix web run lint`, `npm --prefix web run typecheck`, `npm --prefix web test` | Lint, type and offline unit checks |
| Planned, unavailable | `npm --prefix web run e2e`, `npm --prefix web run audit:mobile` | Playwright/axe and Lighthouse gates |

## Engineering and data rules

- Read the nearest AGENTS.md and the plan contract before edits. Honour the current lifecycle stage. Keep changes small and reviewable.
- Use typed contracts, explicit units and descriptive identifiers. Keep calculation and screening functions deterministic. The bot and phone must agree on the same inputs.
- Configure state, crop, vehicle and geography data outside application logic. Preserve raw labels and raw price precision. Read day-first dates strictly, compare arrival dates in Asia/Kolkata.
- Never commit .env, keys, tokens, chat IDs, raw GPS or unredacted logs containing private data. Use only original or appropriately licensed material, never employer code.
- Tests never call the live API. Block external network in tests and use dated fixtures or explicitly synthetic failures. Keep collection/scheduled jobs separate from PR test jobs.
- Archive original rows. Deduplicate exact copies, quarantine conflicting business keys, impossible ranges, negative prices and modal below ₹100/q. Never infer a unit conversion or fuzzy-merge markets.
- Promote only complete captures. Keep last good on failure and show the gap. Attach quote and capture dates to all estimates. Missing data stays missing.
- For UI changes, cover both themes, Hindi and English, offline and error states, focus order, 48 px targets and the mobile performance budget.

## Code Review Rules

1. Lead with the most consequential finding. Cite the file/line, affected user, reproducible fixture and expected behaviour.
2. Check units, round trip, fee base, load, exact lot, IST date, nearest baseline and tie-breaking. Look for stale data labelled today and inferred earnings stated as fact.
3. Exercise duplicate delivery, partial fetch, rollback, correction and cache-version mismatch on relevant changes. Check public logs, deployment payload and secret boundaries.
4. Require offline regression evidence for changed behaviour. Check keyboard/TalkBack access and 3G cost for screens. Record remaining gaps and close review findings in the PR.
5. Update stage evidence with actual model, effort, rationale, artifacts and ledger entry. Treat a configured role separately from an executed role.

## Model & reasoning-effort policy

| Work | Model | Effort | Rationale |
|---|---|---|---|
| Architecture, ambiguous data decisions, tricky bugs | gpt-6.2-astra | high | Cross-system mistakes affect farmer decisions. |
| Feature implementation | gpt-6.2-sol | medium | Scoped change with a defined contract. |
| Tests, refactors, boilerplate | gpt-6-luna | medium | Deterministic fixtures and bounded edits. |
| Docs, copy, translation | gpt-6.1-terra | low | Clear source material and language review. |
| Reviews | gpt-6.2-sol | high | Independent scrutiny of behaviour and risk. |

Use xhigh rarely for architecture or tricky bugs and record the specific reason. Max or ultra requires written justification before the run. Record actual settings and tokens in the evidence ledger, including why a lighter setting was insufficient when escalating.
