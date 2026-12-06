# Mandi Pulse · Codex evidence

The token column follows the ledger order **input / cached input / output / reasoning**. Preserve the four counters separately. Link each stage to the work a judge can inspect. Empty cells await a completed run. [Run ledger](evidence/ledger.csv)

| Stage | Codex surface/capability | Model | Effort | Why | Artifacts | Tokens |
|---|---|---|---|---|---|---|
| Understand · 29 Nov, 20:41 IST | Codex CLI exploration, API probes and local Python profiling | gpt-6.2-astra | high | Unfamiliar API, pagination and unit anomalies could invalidate the comparison. | [Run summary](evidence/sessions/20261129-204112-understand.md) · [Request log](data/samples/requests.csv) · [Findings](docs/01-understand.md) | 1,127,353 / 1,082,624 / 11,429 / 1,085 |
| Understand · 29 Nov, 20:54 IST | Codex CLI full-day collection and reuse of offline profiler | gpt-6.2-sol | medium | Existing method bounded the national pull and re-analysis. | [Run summary](evidence/sessions/20261129-205406-understand-full.md) · [Snapshot](data/snapshots/2026-11-29.json) · [Coverage decision](docs/01-understand.md#full-day-snapshot-results-personal-key) | 3,022,009 / 2,859,136 / 20,848 / 3,359 |
| Plan · 29 Nov, 21:10 IST | Codex CLI repository inspection, offline verification, openai-docs skill and custom role authoring | gpt-6.2-astra | high | Trip economics, data eligibility and release design need consistent decisions across web, pipeline and bot. | [Session prompt](evidence/sessions/20261129-211016-plan.prompt.md) · [Plan](docs/02-plan.md) · [ADRs](docs/adr/) · [Issue queue](docs/backlog.md) · [Guidance](AGENTS.md) · [Role TOMLs](docs/codex-agents/) | see ledger |
| Build · 6 Dec 2026 | Codex implementation, offline fixtures and Chromium production rehearsal | GPT-6 family | unavailable | Check provenance and privacy against actual requests and storage while preserving the first route budget. | [About screen](web/src/components/About.tsx) · [App tests](web/src/App.test.tsx) · [Storage tests](web/src/lib/reset-local-data.test.ts) · [Build tests](web/build/csp.test.ts) · [Operations checks](docs/operations.md#public-trust-checks-after-deploy) | unavailable |
| Test | | | | | | |
| Review · 29 Nov, 23:10 IST | Codex fix pass for the Automate deployment review | gpt-6.2-sol | high | The release and Pages workflows share data, and retry ordering affects clients with cached manifests. | [Automate fix evidence](evidence/sessions/20261129-231017-fix-automate-deploy.md) | see ledger |
| Review · 30 Nov, 22:40 IST | Codex CLI fix pass for PR #12 | gpt-6.2-sol | medium | Three scoped regressions with documented offline reproductions. | [Review findings](evidence/sessions/20261130-223625-review-crop-coverage.md) · [Fix and verification](evidence/sessions/20261130-224010-fix-review-coverage.md) | see ledger |
| Build and Review · 2 Dec, 16:53 IST | Codex implementation, public archive replay, offline tests and Chromium verification | GPT-6 family | unavailable | Verify daily quote provenance, runner restoration, freshness labels and the new visitor’s comparison. | [Carry-forward evidence and screenshots](web/evidence/carry-forward/README.md) | unavailable |
| Review · 2 Dec, 17:03 IST | Codex CLI fix pass for PR #15 | gpt-6.2-sol | high | Older PWA shells and bundle-only restores can affect the dates and prices used in farmer comparisons. | [Review findings](evidence/sessions/20261202-165905-review-carry-forward.md) · [Fix and verification](evidence/sessions/20261202-170334-fix-review-carry-forward.md) | see ledger |
| Document | | | | | | |
| Ship | | | | | | |
| Automate | | | | | | |

For each new run, record date, actual surface/model/effort, choice rationale and the ledger reference. Link a tangible outcome such as a PR and resolved finding, offline test report, release URL or redacted scheduled job. Review session exports for secrets and farmer identifiers before public release. Record subagent execution only when a named role actually runs.

The 30 November PR #12 ledger entry records the latest token counters available before the fix session closed.


### Build trust and security · 6 Dec 2026

- Web lint, typecheck, 198 offline tests and production build passed. The CSP test builds the real Pages output and verifies the startup script hash, build version and About precache. The dev HTML has no CSP meta.
- Chromium 159.0.8154.6 opened About directly in a fresh profile. At 320 CSS px it verified heading focus, 48 px targets and no horizontal overflow. Offline reload opened About in Hindi and dark mode, served the font licence from the shell, and showed saved release dates after a comparison was cached. A confirmed reset removed the seeded app settings and old cache entries while preserving the separate project's storage and worker. Cancelling preserved the app settings. The app reloaded and reinstalled its worker. The exercised routes emitted no CSP violations.
- Cold Today transfer for the same offline 29 November seed at 430 CSS px measured 134,725 → 135,258 bytes in English and 143,839 → 144,547 bytes in Hindi. Totals include foreground data and assets through network idle and font readiness. Text uses gzip level 6 and WOFF2 uses its encoded size. Background precache is outside the totals. The foreground request list had no About assets.
- Seven GitHub YAML files parsed locally. CodeQL and dependency review pins matched their upstream tags. Hosted Actions, GitHub private reporting and issue-form rendering, the WhatsApp preview and handset TalkBack still need release verification.
