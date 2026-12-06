The fix pass is complete for the verifiable items. The README is 197 lines, and the earlier session summary has a correction appended without changing its original wording.

| Item | What changed | Where | Status |
|---|---|---|---|
| 1 | Explained the unknown published fee and labelled 0% estimate; updated Limits. Safety and privacy already calls for confirming actual charges. | [README](README.md) | Done |
| 2 | Added offline data staging before build and dev, and separated the dev server command. | [README](README.md) | Done |
| 3 | The correction reports passed and skipped separately; this pass reports no new suite totals. | [Session summary](evidence/sessions/20261206-185854-document-readme.md) | Done |
| 4 | Appended the requested correction line. | [Session summary](evidence/sessions/20261206-185854-document-readme.md) | Done |
| 5 | Added the reproduced Seoni maize example. | [README](README.md) | Done |
| 6 | Added suite, CI, review-record, deployment, archive and ledger evidence. | [README](README.md) | Partial: see below |
| 7 | Marked MP-43 in progress. | [README](README.md) | Done |
| 8 | Described how session summaries and paths are recorded. | [EVIDENCE](EVIDENCE.md) | Done |
| Evidence row | Added the fix-pass row and noted that the review command has no ledger row. | [EVIDENCE](EVIDENCE.md) | Done; the session-summary link targets the logger’s expected output. |

I could not verify from repository evidence that **every** pull request received an independent `codex review` and fix pass, or that exactly **26** pull requests had merged by 6 December. Those two claims are omitted; verifying them needs a complete pull-request and review history.

Numbers in the README and their sources:

| Numbers | Source or calculation |
|---|---|
| 29 November 2026; five mandis; ₹2,200–₹2,621/q; ₹421/q; ₹8,420 for 20 q | Filtered [snapshot](data/snapshots/2026-11-29.json) by Seoni, maize, Local and FAQ; `2621 - 2200 = 421`, `421 × 20 = 8420`. |
| 6 December 2026 and the six-day-old screenshot quote | Existing README; the earlier [session summary](evidence/sessions/20261206-185854-document-readme.md) attributes these to the supplied task details. |
| 15 crops, 125 districts, 268 markets | [Nationwide plan audit](docs/03-nationwide-plan.md#audit). |
| MP-34 through MP-50 | [Nationwide work packages](docs/03-nationwide-plan.md#work-packages); the MP-43 status was supplied for this pass. |
| 100 kg per quintal | [English app strings](web/src/i18n/en.ts), as recorded in the earlier session summary. |
| 0% example fee | [Example costs](web/src/lib/example-costs.ts) and [fee decision](docs/adr/0008-mandi-fees.md). |
| 22 review records | Counted `evidence/sessions/*-review-*.md`, excluding `fix-review` and `.prompt.md` files. |
| 65 ledger rows; models 57, 6, 2; efforts 30, 28, 7 | Counted data rows and grouped the `model` and `effort` columns in [ledger.csv](evidence/ledger.csv) with Python’s `csv.DictReader`. |
| Model versions and effort levels | [AGENTS.md](AGENTS.md). |
| Python 3.12 and Node 24 | [CI workflow](.github/workflows/ci.yml). |

No test suites were rerun for this documentation-only pass.