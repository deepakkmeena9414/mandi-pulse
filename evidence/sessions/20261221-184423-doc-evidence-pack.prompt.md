DOCUMENT stage · new branch `docs/evidence-pack`. The contest form needs ONE uploaded "Codex Evidence Pack" file (max 10 MB) covering "every chat, every response, time, model, effort, token, codex capability". The raw logs in `evidence/sessions/` are 58 MB, so build a compact, complete pack.

1. Write `scripts/evidence/build_pack.py` (stdlib only, deterministic, no network) that reads `evidence/ledger.csv`, `EVIDENCE.md` and the session files, and writes `evidence/EVIDENCE_PACK.md`. Add a small unittest `scripts/evidence/test_build_pack.py`.
2. The pack must contain, in plain English:
   - Header: project, repo URL https://github.com/deepakkmeena9414/mandi-pulse, live URL https://deepakkmeena9414.github.io/mandi-pulse/, build window (first and last ledger date), how evidence is recorded (logger wrapper, JSONL per run, ledger row per run, review notes).
   - Totals: runs, reviews (count `evidence/sessions/*review*.md`), input/cached/output/reasoning tokens, exit-code failures, merged PR count is NOT computable offline so omit it.
   - Lifecycle map: the eight stages (Understand, Plan, Build, Test, Review, Document, Ship, Automate) with what was done and key files, derived from EVIDENCE.md.
   - Model and effort table: runs and tokens per model × effort, with the typical "why" (rationale) for each.
   - Codex capabilities used, each with concrete evidence links: `codex exec` runs, session resume, `codex review`, AGENTS.md, sandboxed workspace-write, GitHub Actions automation, scheduled capture, skills/tools if any appear in EVIDENCE.md.
   - Full run log: one row per ledger entry, chronological: time (IST, readable), stage, model, effort, tokens (in/cached/out/reasoning), exit code, one-line rationale, and a GitHub link to its session files (`https://github.com/deepakkmeena9414/mandi-pulse/blob/main/evidence/sessions/<file>`), plus the first line of the run's final response (`<time>-<stage>.md`) when present, trimmed to ~160 chars.
   - Review log: one row per review note file: date, title line, count of [P1]/[P2]/[P3] findings, link.
3. The output must contain no absolute paths, home directory or user names (scrub anything matching `/Users/` or `~/`), no secrets, no email addresses. Keep it under 1.5 MB.
4. Add a one-line link to `evidence/EVIDENCE_PACK.md` near the top of `EVIDENCE.md` and in README's evidence section, and a line in `docs/operations.md` on regenerating it (`python3 scripts/evidence/build_pack.py`).

Gates: run the new unittest, run the generator, check size and scrub; the three CI Python suites. No network, no git, no absolute paths.

Evidence: `gpt-6.3-astra`, `medium`, stage `doc-evidence-pack`. Add a Document row keyed `Document · 21 Dec 2026 · single-file evidence pack` linking `evidence/sessions/<logger timestamp>-doc-evidence-pack.md` with `see ledger`. Write no other summary file.
