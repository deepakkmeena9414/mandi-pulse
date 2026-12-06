# Mandi Pulse · Codex evidence

The token column follows the ledger order **input / cached input / output / reasoning**. Preserve the four counters separately. Link each stage to the work a judge can inspect. Empty cells await a completed run. [Run ledger](evidence/ledger.csv)

| Stage | Codex surface/capability | Model | Effort | Why | Artifacts | Tokens |
|---|---|---|---|---|---|---|
| Understand · 29 Nov, 20:41 IST | Codex CLI exploration, API probes and local Python profiling | gpt-6.2-astra | high | Unfamiliar API, pagination and unit anomalies could invalidate the comparison. | [Run summary](evidence/sessions/20261129-204112-understand.md) · [Request log](data/samples/requests.csv) · [Findings](docs/01-understand.md) | 1,127,353 / 1,082,624 / 11,429 / 1,085 |
| Understand · 29 Nov, 20:54 IST | Codex CLI full-day collection and reuse of offline profiler | gpt-6.2-sol | medium | Existing method bounded the national pull and re-analysis. | [Run summary](evidence/sessions/20261129-205406-understand-full.md) · [Snapshot](data/snapshots/2026-11-29.json) · [Coverage decision](docs/01-understand.md#full-day-snapshot-results-personal-key) | 3,022,009 / 2,859,136 / 20,848 / 3,359 |
| Plan · 29 Nov, 21:10 IST | Codex CLI repository inspection, offline verification, openai-docs skill and custom role authoring | gpt-6.2-astra | high | Trip economics, data eligibility and release design need consistent decisions across web, pipeline and bot. | [Session prompt](evidence/sessions/20261129-211016-plan.prompt.md) · [Plan](docs/02-plan.md) · [ADRs](docs/adr/) · [Issue queue](docs/backlog.md) · [Guidance](AGENTS.md) · [Role TOMLs](docs/codex-agents/) | see ledger |
| Build | | | | | | |
| Test | | | | | | |
| Review · 29 Nov, 23:10 IST | Codex fix pass for the Automate deployment review | gpt-6.2-sol | high | The release and Pages workflows share data, and retry ordering affects clients with cached manifests. | [Automate fix evidence](evidence/sessions/20261129-231017-fix-automate-deploy.md) | see ledger |
| Review · 30 Nov, 22:40 IST | Codex CLI fix pass for PR #12 | gpt-6.2-sol | medium | Three scoped regressions with documented offline reproductions. | [Review findings](evidence/sessions/20261130-223625-review-crop-coverage.md) · [Fix and verification](evidence/sessions/20261130-224010-fix-review-coverage.md) | see ledger |
| Build and Review · 2 Dec, 16:53 IST | Codex implementation, public archive replay, offline tests and Chromium verification | GPT-6 family | unavailable | Verify daily quote provenance, runner restoration, freshness labels and the new visitor’s comparison. | [Carry-forward evidence and screenshots](web/evidence/carry-forward/README.md) | unavailable |
| Review · 2 Dec, 17:03 IST | Codex CLI fix pass for PR #15 | gpt-6.2-sol | high | Older PWA shells and bundle-only restores can affect the dates and prices used in farmer comparisons. | [Review findings](evidence/sessions/20261202-165905-review-carry-forward.md) · [Fix and verification](evidence/sessions/20261202-170334-fix-review-carry-forward.md) | see ledger |
| Document | | | | | | |
| Ship | | | | | | |
| Automate · 6 Dec 2026 | Codex implementation and offline verification of the Mumbai capture proxy | GPT-6 family | unavailable | Restore unattended capture after the Mac runner session expired. Verify the capture transport, IAM scope and preservation of the existing release behavior. | 77 pipeline, 28 operations and release, and 188 web tests passed. The workflow YAML and rendered Mumbai CloudFormation template passed lint. Deployment and live captures await operator verification. [ADR 0009](docs/adr/0009-aws-capture-proxy.md) · [Offline proxy tests](pipeline/tests/test_capture_proxy.py) · [Deployment runbook](infra/aws/README.md) | unavailable |

For each new run, record date, actual surface/model/effort, choice rationale and the ledger reference. Link a tangible outcome such as a PR and resolved finding, offline test report, release URL or redacted scheduled job. Review session exports for secrets and farmer identifiers before public release. Record subagent execution only when a named role actually runs.

The 30 November PR #12 ledger entry records the latest token counters available before the fix session closed.
