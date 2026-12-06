# Mandi Pulse

Help a farmer compare the estimated net proceeds for the same lot at nearby mandis. Show transport, fee, load, distance origin, nearest covered mandi and quote date. Field verification governs trip advice.

## Stage and layout

The three-state comparison PWA is live on GitHub Pages. The pipeline, archive, capture workflow, deployment, watchdog and offline tests are implemented. The nationwide expansion is in Plan. The Telegram delivery service, field-verified trip advice and automated mobile release gates are pending.

| Path | Responsibility |
|---|---|
| docs/01-understand.md, data/samples/, data/snapshots/ | Source findings, request samples and dated exploratory captures |
| scripts/explore/ | Python standard-library fetcher and offline profiler |
| docs/02-plan.md, docs/03-nationwide-plan.md, docs/adr/, docs/design-system.md, docs/backlog.md | Pilot and nationwide contracts, decisions, visual rules and issues |
| pipeline/ | Dated daily-resource collection, screening, immutable archive, v1 publication and offline tests |
| web/ | Vite, React, TypeScript and Tailwind PWA, on-device trip maths, lazy detail/history chart, validated offline bundles and Vitest suite |
| config/, scripts/geo/, data/geo/cache/ | Exact coverage, bilingual names, fees, vehicles, geography registry and cached geocoding evidence |
| .github/workflows/, scripts/ci/, infra/aws/ | Hosted CI, GitHub Releases, Pages deployment, capture and freshness issues, IAM-authenticated Mumbai proxy |
| docs/operations.md, EVIDENCE.md, evidence/ | Operator runbook, lifecycle index, run ledger and session artifacts |
| .codex/agents/ | Configured Codex subagent roles (test-writer, reviewer, data-quality, ux-polish) |

## Commands from the repo root

| Status | Command | Effect |
|---|---|---|
| Offline, read-only | `python3 scripts/explore/profile.py data/snapshots/2026-11-29.json --geography data/snapshots/2026-11-29-district-adjacency.json` | Prints the full saved profile. |
| Offline | `python3 scripts/explore/profile.py` | Rebuilds data/samples/combined.csv and prints its profile. |
| Live exploratory collection | `python3 scripts/explore/fetch_snapshot.py` | Uses the local key and writes dated JSON/CSV. Re-running overwrites that day’s exploratory files. |
| Live production collection | `python3 -m pipeline run` | Collects today in IST, archives and publishes locally. Hosted capture supplies the key and temporary AWS proxy credentials. See docs/operations.md. |
| Offline replay | `python3 -m pipeline run --date 2026-11-29 --offline data/snapshots/2026-11-29.json --seed --archive-dir pipeline/.tmp/seed/archive --output-dir pipeline/.tmp/seed/site` | Builds a labelled seed bundle outside the production archive. |
| Offline checks | `python3 -m unittest discover -s pipeline/tests`, `python3 -m unittest discover -s scripts/ci`, `ruby scripts/ci/check_capture_workflow.rb` | Tests the pipeline, release handling, operations and workflow contract. |
| Offline template render | `bash infra/aws/deploy.sh --render` | Prints the Mumbai proxy template. |
| Web setup | `npm --prefix web ci` | Installs locked dependencies for local development and the checks below. |
| Web development and build | `npm --prefix web run dev`, `npm --prefix web run build` | Serves the app or writes the Pages shell to web/dist. See web/AGENTS.md to stage local price data. |
| Offline web checks after setup | `npm --prefix web run lint`, `npm --prefix web run typecheck`, `npm --prefix web test` | ESLint, strict TypeScript and Vitest. Browser and handset evidence is in web/evidence/. Package scripts for e2e and audit:mobile are pending. |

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
