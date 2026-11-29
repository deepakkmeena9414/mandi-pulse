# Review fixes for Automate deployment

29 November 2026, 23:10 IST. The supplied review and this fix pass used `gpt-6.2-sol` at high effort. The fix pass used the configured effort to trace recovery from the archive through Pages and check release ordering across the two workflows. Usage is recorded through the local verification checkpoint. [Run ledger](../ledger.csv)

The four initial regressions failed before the fixes. The recovery fixture reproduced a bundle-only upload failure and an upstream `no_rows` response. The deployment fixture verified that stored bundle C had already dropped A before the Pages build. The workflow definition selected `main`, and the missing-key fixture could reach its simulated HTTP transport when a key was loaded. [Regression tests](../../scripts/ci/test_releases.py)

Archive recovery rebuilt the exact manifest and capture timestamp from the receipt. The Pages fixture retained A after B failed and C deployed, kept A on a repeat deployment of C, and kept C on rollback. The revision check skipped A after the simulated head advanced to B. The test transport guard intercepted an injected key while the existing missing-key test exercised the real loader. [Capture workflow](../../.github/workflows/capture.yml) · [Deploy workflow](../../.github/workflows/deploy.yml) · [Recovery runbook](../../docs/operations.md#manual-capture-and-recovery)

The full offline run passed 33 pipeline tests, seven CI tests and 38 web tests. Web lint, type checking and the production build passed. Both workflow files parsed as YAML. Release storage, upstream responses and the Pages origin were simulated. Test scratch space was under the ignored `pipeline/.tmp/`.
