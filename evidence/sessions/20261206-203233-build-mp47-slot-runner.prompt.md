BUILD stage · work package **MP-47 · Two-feed slot runner** (branch `feat/mp47-slot-runner`, cut from `main`, which now holds MP-34 to MP-41, MP-43 and MP-45).

Read first: root `AGENTS.md`, `pipeline/AGENTS.md`, `docs/adr/0010-two-feed-capture-and-schedule.md` (all of "Which date and which clock" and "Dispatcher, failure and cost boundaries"), `docs/adr/0009-aws-capture-proxy.md`, the MP-47, MP-48 and MP-44 rows of `docs/03-nationwide-plan.md`, `infra/aws/dispatcher/README.md` (what the dispatcher sends and what it expects this package to add), then `pipeline/__main__.py`, `pipeline/collect.py`, `pipeline/archive.py`, `pipeline/observations.py`, `scripts/ci/releases.py`, `.github/workflows/capture.yml`, `scripts/ci/check_capture_workflow.rb`, `config/` schedule files and their tests. Those documents are the contract. This prompt only scopes the PR.


**Facts checked by the maintainer on 6 December:** MP-36's merged API is `merge_day(archive, day, registry, *, execution_day, receipt_ids=None)` and `replay_window(archive, through, registry, *, execution_day, inventory, checkpoint=None)` with `CHECKPOINT_VERSION = 2`; `Archive.iter_complete_receipts(day, *, receipt_ids=None)` fails on a missing requested receipt instead of returning a partial day. The live archive's 29 November day is a legacy seed capture. MP-42 (the v2 publisher) is not built yet: produce the merged day and checkpoint in shadow and leave the v2 publish call as a clearly named hook that MP-42 fills. The dispatcher schedules stay disabled until the owner stores the scheduler token.

**Do not stop before every numbered item is built and every suite has run. If something outside your scope blocks one item, leave it out, finish all the others and report exactly what is missing.**

## Scope

You own `pipeline/__main__.py`, a new slot coordinator module, `.github/workflows/capture.yml`, the schedule configuration and `scripts/ci/check_capture_workflow.rb`. Do not change the dispatcher, the proxy, `collect.py` page rules, the receipt schema, the merge rules, `deploy.yml`, the watchdog workflow (MP-48) or the web app. **The existing daily mode, its inputs and its GitHub cron keep working unchanged and remain the default: an operator can return to it with one input.** The v1 pilot keeps publishing its pilot projection.

Deliver, exactly as ADR 0010 states:

1. **Slot identity in the run title.** Add the optional string input `scheduled_slot_ist` under `workflow_dispatch.inputs` and a top-level `run-name` that contains it, so the key is visible while the run is queued, with distinct titles for cron and manual runs. Validate the key against the reviewed schedule (known slot, not in the future beyond tolerance) before any work. Put the same key in slot health.
2. **Pin the date at job start** (`D` = now in Asia/Kolkata), re-evaluate before the daily fetch, and discard and restart a daily attempt that crosses midnight. A queued job that crosses midnight repairs the missed date through the historical feed and probes only the actual current date.
3. **Work order per slot**: first D−1 historical (final only with an exact past date, nonzero complete rows and a resource update on or after midnight IST following that date; a historical row for D never finalizes D), then daily D (advance only on a complete, admissible, nonempty capture; if empty keep the last dated observation and publish target date, reason and next attempt), then D−2 and D−3 metadata reconciliation (re-fetch on a changed total or a changed token) with one rotating forced full verification per day across D−1 to D−3. A successful yesterday final can advance the site to yesterday when today fails. Commit eligible results together and report outcomes independently.
4. **Initial 30-day history**: after due work establishes the newest promoted arrival date P, queue missing dates in P−29 to P inclusive, prefer existing verified receipts, fetch at most two older dates per job within the remaining time, call and byte limits, checkpoint by date and never advance the active date from this queue. With no promoted date yet, wait.
5. **Budgets and journal**: 32 full pages and 80 attempts per source and date with an explicit oversize incident instead of truncation; 160 proxy calls and 24 minutes of fetching per job; a 480-call daily ceiling shared across scheduled, fallback and retry jobs through a serialized slot and usage journal in Releases, with conservative reservations persisted before work so an interrupted job cannot reset the allowance. Fail closed when the allowance cannot be read.
6. **Duplicates and fallback**: coalesce duplicate triggers for one slot but retry incomplete work; the GitHub cron fallback one hour after each primary skips work already satisfied for that slot before taking the capture role; empty or replayed work never advances the active date and never closes a live failure.
7. **Independent attempt health** per source and date, and latest slot by clock, so a successful repair cannot hide a newer failed live attempt. Serialized restore and save, single writer and file lock kept.
8. **`check_capture_workflow.rb`** extended for the new input, the `run-name`, the unchanged triggers, runner and OIDC settings, and the fallback schedule.

## Fixtures and tests (offline)

An early job; an accepted-but-queued job (the title carries the key and there is no job health yet); a duplicate dispatch; a job that crosses midnight; a cold start on 11 December with an empty daily feed and a successful 10 December final (promote 10 December and include 11 November in the 30-day queue); historical late with a good daily; a changed total; a changed token with an equal total; a same-token forced check; 429; the per-job cap; the daily ceiling with an interrupted reservation; an OIDC failure; an unreadable allowance; the fallback finding the slot satisfied. Empty or replayed work never advances the active date or closes a live failure. The legacy daily mode output and the Sunday golden are byte-identical.

## Constraints

Python standard library only. No live network, no git, no writes to `evidence/ledger.csv`, no secret or absolute local path. All Python suites, `ruby scripts/ci/check_capture_workflow.rb` and both template renders must pass. Do not enable any schedule in AWS and do not change the dispatcher parameters: activation is a separate owner step. Update `docs/operations.md` only for facts this PR changes.

## Evidence row

This run is `gpt-6.2-sol` at `medium` effort, recorded by the session logger as stage `build-mp47-slot-runner`. Add one `EVIDENCE.md` Build row with exactly that model and effort, link this session's summary (`evidence/sessions/<timestamp>-build-mp47-slot-runner.md`; the logger has already written `<timestamp>-build-mp47-slot-runner.prompt.md` there, which gives you the timestamp), and write `see ledger` in the token column. Never write "GPT-6 family" or "unavailable".

Finish with: the slot state machine as one table, the journal schema, the exact workflow inputs and run titles, a table of fixture → expected outcome → test name, the proof that daily mode is unchanged, and the rollback steps.
