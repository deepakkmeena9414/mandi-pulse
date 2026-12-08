Fixed the capture workflow and reporter. The offline replay of run `47957118094` reached the conflicting 6 December run `47691868251` and completed. It made zero issue writes with no open issue. With a matching open issue, it posted the recovery comment and closed the issue.

### Corrected conditions

```yaml
success: >-
  steps.bundle.outcome == 'success' &&
  ((steps.collect.outcome == 'success' && steps.collect.outputs.status == '0') ||
   (steps.slot.outcome == 'success' && steps.slot.outputs.status == '0'))

failure: >-
  always() && !cancelled() &&
  (failure() || steps.aws_failure.outcome == 'success' ||
   (steps.collect.outcome == 'success' && steps.collect.outputs.status == '1') ||
   (steps.slot.outcome == 'success' && steps.slot.outputs.status == '1'))
```

The no-op condition also requires the step that supplied its output to have succeeded.

| Capture path | Success | Failure | Other marker |
|---|---|---|---|
| Daily status `0`, bundle saved | Yes | No | — |
| Daily empty or partial, status `1` | No | Yes | — |
| Slot status `0`, bundle saved | Yes | No | — |
| Slot status `1`, including AWS transport failure | No | Yes | — |
| Skip | No | No | No-op |
| Verified recovery, bundle saved | No | No | Verified recovery |
| Archive-only recovery | No | No | No-op |
| Daily AWS role assumption failure | No | Yes | — |
| Earlier step failed | No | Yes | — |

The reporter treats a historical contradiction as a failed attempt with unknown scope. A newer live success supersedes it, and normal issue recovery still runs. A contradiction in the triggering attempt raises `ConflictingCaptureOutcomes`. The CLI prints the exception class and a safe diagnostic and retains exit code `1`.

Added tests for the historical replay, an unscoped historical failure with no newer live success, a conflicting event attempt, and safe error output. The Ruby workflow check rejected all four status comparisons when their guards were removed individually.

**Offline gates passed.** CI ran 137 tests with 1 skip, pipeline ran 315 with 5 skips, and geography ran 47. The Ruby workflow check passed. `actionlint` was skipped because it was unavailable. The Fix row is in [EVIDENCE.md](EVIDENCE.md).