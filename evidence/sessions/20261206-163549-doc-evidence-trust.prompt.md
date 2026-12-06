DOCUMENT stage, small correction on `feat/trust-and-security` (PR #21). Edit `EVIDENCE.md` only.

The Build row dated 6 Dec 2026 for the About, CSP and repository security work says model "GPT-6 family", effort "unavailable" and tokens "unavailable". The recorder knows all three. Correct the index from `evidence/ledger.csv` and the session files, in the same style as the neighbouring rows:

| Stage | Session (under `evidence/sessions/`) | Model | Effort |
|---|---|---|---|
| Build | `20261206-154142-build.md` | gpt-6.2-sol | medium |
| Review | `20261206-155801-review-trust.md` (`codex review`, four findings) | gpt-6.2-sol | high |
| Review, fix pass | `20261206-160355-fix-review-trust.md` (nine items fixed) | gpt-6.2-sol | high |
| Review, follow-up | `20261206-162156-fix-reset-marker.md` (reset marker on older browsers) | gpt-6.2-sol | low |

Keep the existing Build row's artifact links, fix its model and effort, link its session summary and write `see ledger` in the token column. Add the three Review rows where the table keeps Review entries, each with a one-line reason for the model and effort taken from the ledger's rationale column, a link to the session file and `see ledger` for tokens. The `codex review` run has no ledger row (the review command is not recorded by the logger): say so in that row instead of inventing numbers.

Do not touch any other file. Do not run git. Do not write `evidence/ledger.csv`. Finish with the rows you changed or added.
