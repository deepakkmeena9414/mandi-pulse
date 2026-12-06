REVIEW stage, fix pass for PR #18 (`feat/aws-capture-proxy`). `codex review` (gpt-6.2-sol, high) found two issues in `evidence/sessions/20261206-145845-review-aws-proxy.md`; read it (each has a reproduction). Fix both with offline regression tests:
1. [P2] If the AWS OIDC role assumption fails after the prior bundle is restored, the workflow must still publish a failed-attempt health record (latest.json unchanged) and still report a failed run.
2. [P2] The proxy must preserve an upstream 429 status and validated Retry-After header even when the error body is truncated.
Do not call AWS, do not run git, do not write evidence/ledger.csv. All pipeline, release/ops and infra tests must pass. Finish with a table: finding | fix | test | status.
