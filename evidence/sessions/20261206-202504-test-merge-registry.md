Added the two independent test files and a synthetic fixture README. No production code was changed, and no defect was found.

| Property | Test | Result |
|---|---|---|
| Receipt order, duplicate receipt, and equivalent decimal triples | `test_receipt_order_duplicate_and_decimal_equivalence` | Pass |
| Historical refresh timing and execution-day row | `test_historical_finalization_requires_next_midnight_and_not_execution_day` | Pass |
| Checkpoint replay, invalid checkpoint rebuild, missing receipt, carry/history boundaries, and 29/30-day window | `test_replay_checkpoint_missing_receipt_and_carry_history` | Pass |
| 29 November union and raw-row reconciliation | `test_saved_november_29_union_when_both_audit_receipts_exist` | Skipped: the saved audit inputs lack the daily 29 November slice |
| Pilot catalogue counts, names, channels, and stable registry load | `test_pilot_ids_names_channels_and_stable_load` | Pass |
| Dated district and market bindings on both feeds | `test_every_committed_place_resolves_once_for_each_feed_audit_day` | Pass |

The new tests ran in **1.97 seconds**: five passed and one skipped. The full pipeline suite passed (246 tests, one skip); scripts CI passed (38 tests, one skip); geo tests passed (47 tests); and the capture workflow check passed.

The evidence row and session summary are in [EVIDENCE.md](../../EVIDENCE.md) and [the run summary](../../evidence/sessions/20261206-202504-test-merge-registry.md). The 12,408-key union could not be independently verified without both raw slices.