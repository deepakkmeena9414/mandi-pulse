TEST stage · independent test pass on **MP-36 (daily merge and replay)** and **MP-41 (national place registry)** as merged on `main` (branch `test/merge-registry-independent`).

You did not build these modules. Test them from their contracts, not from their code: read root `AGENTS.md`, `pipeline/AGENTS.md`, `docs/adr/0010-two-feed-capture-and-schedule.md` (section "Resolve a calendar day before making history"), `docs/adr/0011-nationwide-registry-and-bundle.md` (registry, names, District/market rows), `pipeline/README.md` (shadow daily merge API), `config/registry/README.md` and `config/geo/national-coverage.md`. Then read the public functions you test (`pipeline/observations.py`, `pipeline/archive.py`, `pipeline/coverage.py`), but derive every expected value from the documents or by hand, never by calling the code under test to produce it.

## Scope

You own new test files only: `pipeline/tests/test_independent_merge.py` and `pipeline/tests/test_independent_registry.py`, with small synthetic fixtures under `pipeline/tests/fixtures/independent/`. Do not change any production module, registry data, workflow or the web app.

Write tests a careful reviewer would add, in particular:

1. **Merge properties** on small synthetic receipts built through the archive API: the output does not depend on receipt enumeration order (try every permutation for three receipts); adding an exact duplicate receipt changes nothing; a key blocked on the historical feed never reappears from any daily receipt or alias; equal triples written as `1234.50` and `1234.5` coalesce; the day becomes `final` only from a complete historical refresh updated on or after the following midnight IST, never from a row for the execution day; carry at age 7 is shown with both dates and age 8 is not; day 29 is inside the window and day 30 is outside; a carried price never appears in `history()`.
2. **Replay**: replay from raw and replay from a checkpoint give identical output; a checkpoint with another version or algorithm revision is discarded and rebuilt; a request for a missing receipt fails instead of returning a partial day.
3. **Registry**: every committed district and market resolves to exactly one entity on both feeds for every audit date in the coverage report; the 125 pilot district ids and 268 pilot market ids are unchanged; no `names.hi` equals its `names.en`; no Hindi name contains Latin letters; channels take only the documented values; ids are unique and stable under a second load.
4. **Real slices** (skip cleanly if `pipeline/.tmp/audit/` is absent): the 29 November union holds 12,408 keys before screening as the ADR states, and per-source counts reconcile to the raw rows.

Commit only tests that pass. **If a test exposes a real defect, do not fix production code and do not commit a failing or expected-failure test**: put a minimal reproduction (inputs, expected, actual, the document sentence it breaks) in your final report instead.

## Constraints

Python standard library only. No live network, no git, no writes to `evidence/ledger.csv`, no secret or absolute local path. All suites (`pipeline/tests`, `scripts/ci`, `scripts/geo/tests`) and `ruby scripts/ci/check_capture_workflow.rb` must pass. Keep the new tests under 60 seconds in total.

## Evidence row

This run is `gpt-6-luna` at `medium` effort, recorded by the session logger as stage `test-merge-registry`. Add one `EVIDENCE.md` Test row with exactly that model and effort, link this session's summary (`evidence/sessions/<timestamp>-test-merge-registry.md`; the logger has already written `<timestamp>-test-merge-registry.prompt.md`, which gives you the timestamp), and write `see ledger` in the token column.

Finish with: a table of property → test name → result, any defect found with its reproduction, the suite results and the run time of the new tests.
