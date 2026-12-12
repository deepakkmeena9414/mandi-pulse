FIX stage · branch `fix/capture-report` (cut from `main` at 69fcfb0). Read root `AGENTS.md`, `.github/workflows/capture.yml`, `.github/workflows/capture-alert.yml` (or whichever workflow is named "Report capture result"), `scripts/ci/alerts.py`, `scripts/ci/test_alerts.py` and `scripts/ci/check_capture_workflow.rb`.

## Incident (diagnosed by the maintainer on 8 December)

Every "Report capture result" run since 6 Dec 19:31Z has failed with only `Ops alert check failed. Check the manifest, configuration and GitHub API availability.` The captures themselves succeed. The owner gets a failure email after every capture.

A read-only replay of `capture_result` against run 47957118094 raises `ValueError("Conflicting capture outcomes")` from `_reported_outcome`. It is raised while walking back to scheduled capture 47691868251 (6 Dec 19:30Z, head 42137bd). That run's collect step logged `2026-12-07: empty (no_rows)` and wrote `status=1`. Both outcome steps then ran: `Capture outcome success daily 2026-12-07` (success) and `Capture outcome failure daily 2026-12-07` (failure).

**Root cause 1, workflow.** The success condition is `steps.bundle.outcome == 'success' && (steps.collect.outputs.status == '0' || steps.slot.outputs.status == '0')`. In GitHub Actions expressions, values of different types are coerced to numbers, so a skipped step's missing output (null → 0) equals `'0'`. In daily mode the skipped slot step makes the success clause true even when collect reported `1`, and in slot mode the skipped collect step does the same. The failure condition is not affected the same way, so both outcomes can run.

**Root cause 2, reporter.** `capture_result` walks back through the last 100 capture runs. One malformed historical run raises and aborts every later report, so the reporter cannot recover until that run leaves the window, which is about 25 days. The catch-all also hides the cause.

## Fix

1. **Workflow.** Make each outcome condition test the step that actually ran, e.g. `(steps.collect.outcome == 'success' && steps.collect.outputs.status == '0') || (steps.slot.outcome == 'success' && steps.slot.outputs.status == '0')`. Apply the same guard anywhere else a possibly-skipped step's output is compared with `'0'` or `'1'`. The success and failure outcomes must be mutually exclusive for every mode (daily success, daily empty/partial status 1, slot success, slot status 1, skip, recover, AWS failure, a failed earlier step). Extend `check_capture_workflow.rb` so it fails if an outcome condition compares a step output without also requiring that step's `outcome == 'success'`.
2. **Reporter.** A historical run (not the event run) whose outcome steps conflict must not abort the report. Treat it conservatively as a failed attempt with unknown scope: it can be superseded by a newer success, and it never opens an issue on its own when a newer success exists. Keep raising for the event run itself, so a fresh contradiction is still reported loudly.
3. **Diagnosable failure.** When `main()` catches an error, print the exception class and message too, without tokens, URLs with credentials or response bodies. Keep the exit code.
4. **Tests.** Add tests in `scripts/ci/test_alerts.py`:
   - replay the observed sequence (newest successes, then the conflicting 6 Dec run) and assert the report succeeds and makes no issue writes beyond the normal recovery reconciliation;
   - a conflicting event run still raises;
   - the error line names the exception.
   Add a capture-workflow check covering the null-coercion guard.

No behaviour change for normal runs. No network, no git, no ledger writes, no secrets, no absolute paths. Gates: `python3 -m unittest discover -s scripts/ci`, `-s pipeline/tests`, `-s scripts/geo/tests`, `ruby scripts/ci/check_capture_workflow.rb`, and `actionlint` if it is installed (skip with a note if not).

## Evidence

This run is `gpt-6.2-sol` at `high` effort, stage `fix-capture-report`. Take the session timestamp from the logger's `.prompt.md` filename, not the clock. Add one `EVIDENCE.md` Fix row keyed `Fix · 8 Dec 2026 · capture report outcome conflict` linking `evidence/sessions/<that timestamp>-fix-capture-report.md` with `see ledger`. Write no other summary file.

Finish with: the corrected conditions, a truth table of outcomes per mode, the reporter change, and the tests added.
