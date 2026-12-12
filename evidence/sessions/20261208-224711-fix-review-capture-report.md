The reporter now keeps a historical contradiction’s scope when both markers agree on a valid date or slot. It uses the GitHub run’s conclusion to resolve success or failure, then follows the normal archive, watchdog, and issue recovery paths. Disagreeing, missing, or invalid scopes fall back to unknown scope. A contradiction in the triggering run still raises.

Three offline tests cover the review findings:

1. A historical daily conflict opens a scoped issue. A later verified daily capture posts the recovery comment and closes it.
2. An archive recovery with both `verified-recovery` and spurious `success` markers creates no `capture-failed` issue.
3. A partial slot that saved health and emitted both markers is handed off to the watchdog with zero issue writes.

The 6–8 December replay still makes zero issue writes when no issue is open. All requested gates passed. CI ran 140 tests with 1 skip, pipeline ran 315 with 5 skips, and geography ran 47. The Ruby workflow check passed. Both evidence rows are in [EVIDENCE.md](EVIDENCE.md).