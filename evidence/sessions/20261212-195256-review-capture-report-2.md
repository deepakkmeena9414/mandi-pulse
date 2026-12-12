# Codex review · capture report fix (delta)

`codex review --base b0dfdeb` · gpt-6.2-sol · high · 12 Dec 2026 · branch fix/capture-report at a2db1a5

The targeted alert tests and workflow check pass, but an offline replay confirms that a normal daily capture after rollback can open a false failure issue for a historical slot that saved partial health.

Review comment:

- [P2] Keep saved partial slots out of alerts after rollback — scripts/ci/alerts.py:1525-1527
  After an operator switches `CAPTURE_MODE` back to `daily`, replay the December 8 daily success after a December 7 slot that saved partial health and emitted both outcome markers. Preserving the old slot scope now opens a `capture-failed` issue: the daily success cannot match that scope, and the reporter's current mode disables the partial-slot check. The base branch makes no issue write in this replay. Use the historical run's successful slot and bundle steps to recognize saved partial health regardless of the current mode, and cover the rollback offline ([AGENTS.md:51–52](AGENTS.md#L51-L52); [runbook](docs/operations.md#L68)).



## Maintainer decision

Deferred. The finding needs a historical slot-mode run that emitted both outcome markers. None of the last 100 capture runs on main has a slot-scope outcome, `CAPTURE_MODE` is unset, and the guarded workflow conditions in this PR stop new contradictions. Merging now ends the daily false failure emails. Tracked as a follow-up before slot mode is enabled.
