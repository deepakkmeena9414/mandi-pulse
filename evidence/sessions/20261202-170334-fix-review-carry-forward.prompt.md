REVIEW stage, fix pass for PR #15 (`fix/carry-forward-quotes`). `codex review` (gpt-6.2-sol, high) found six issues in `evidence/sessions/20261202-165905-review-carry-forward.md`; read it (each has a reproduction). Fix all six with regression tests that follow the reproductions:
1. [P1] Keep the legacy v1 `quotes` array current-only; expose carried-forward rows in a separate field (or a versioned shard) so an older PWA shell can never present a carried price as current. Update the new web client to read both, and add a compatibility test with the previous validator/shape.
2. [P2] A historical repair replayed on a bundle-only restore must still republish with the repaired observations while preserving the latest capture and its quality counters.
3. [P2] Date the carried runner-up next to the hero's margin and label it as a dated estimate.
4. [P2] Filter retired state/crop pairs out of restored public observations and older last quotes.
5. [P3] Count farmer-entered distances when choosing the default lot.
6. [P3] Health: store each mandi's latest quote date and derive the stale list from the current IST date.
Do not write to `evidence/ledger.csv` yourself (the logger does). All pipeline, release and web tests, lint, typecheck, build must pass; first route ≤150 KB gzip in both languages. Do not run git commands. Finish with a table: finding | fix | test | status.
