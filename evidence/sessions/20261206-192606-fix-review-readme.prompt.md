REVIEW stage, fix pass for the **root README and licence** (branch `docs/readme-and-licence`).

Read first: root `AGENTS.md`, `web/AGENTS.md`, `docs/adr/0008-mandi-fees.md`, the review record `evidence/sessions/20261206-190244-review-readme.md`, `README.md`, `EVIDENCE.md`, `evidence/ledger.csv` (read only), `CONTRIBUTING.md`, `.github/workflows/ci.yml` and `.github/workflows/deploy.yml`.

Edit `README.md`, `EVIDENCE.md` and, for item 4 only, `evidence/sessions/20261206-185854-document-readme.md`. Touch no other file. Keep the README's section order, its plain voice and its length between 150 and 260 lines. Every statement must be checkable in this repository: open the file before you cite it, and where you cannot verify something, leave it out and say so at the end.

**If something blocks one numbered item, leave that item out, finish every other item, and report exactly what is missing. Do not stop the pass.**

## Findings from `codex review` (gpt-6.2-sol, high)

1. **[P2] The fee line is wrong.** "What it refuses to do" says the app does not assume a fee where none has been verified. `web/src/components/Today.tsx` falls back to a labelled example fee when a market's fee is unknown and the farmer has entered none. Say what really happens: an unverified fee stays unknown in the published data, the estimate uses a visibly labelled example fee (check its value in `web/src/lib/example-costs.ts`) until the farmer enters the real one, and the app never presents that example as a verified charge. Check the "Safety and privacy" and "Limits" sections for the same mistake.
2. **[P2] The run instructions cannot produce a comparison.** On a clean checkout the web commands build and start the shell without `web/public/data/v1/latest.json`. Put the offline data staging command from `web/AGENTS.md` (the `python3 -m pipeline run --date 2026-11-29 --offline …` block) as an explicit step before the build and dev commands, say in one line that it needs no API key, and separate the long-running `npm --prefix web run dev` from the checks so nobody pastes a block that never returns.
3. **[P3] Test totals.** Wherever this pass reports suite totals, give passed and skipped separately.
4. **[P3] Correct the earlier summary without rewriting it.** `evidence/sessions/20261206-185854-document-readme.md` reports 216 pipeline tests and 38 CI-script tests as passed; one test in each suite was skipped. Append one final line to that file, starting `Correction (fix pass):`, that gives the passed and skipped counts. Change nothing else in it.

## Additional items from the maintainer's review

5. **Open with the problem, from the project's own data.** After the first sentence add two or three plain sentences that show why a farmer needs this, using one example you verify yourself from the committed snapshot `data/snapshots/2026-11-29.json` (fields `state`, `district`, `market`, `commodity`, `variety`, `grade`, `modal_price`). The maintainer measured: on Sunday 29 November 2026, in Seoni district of Madhya Pradesh, five mandis reported maize of the same variety (`Local`) and grade (`FAQ`) at modal prices from ₹2,200 to ₹2,621 per quintal, a gap of ₹421 per quintal, which is ₹8,420 on a 20-quintal load before freight and fees. Recompute it. If your numbers differ, use yours and say so at the end. If you cannot reproduce it, leave the example out. Link the snapshot file, call the prices reported modal prices, and end the paragraph with the point of the app: the higher price is not always the better sale once the trip is paid for.
6. **Make the "Built with Codex" table carry evidence in every row.** Today the Test and Ship rows only say that no standalone row exists. Replace them with what is in the repository, each with a link:
   - Test: the offline suites and where they run (`pipeline/tests`, `scripts/ci`, `scripts/geo/tests`, the Vitest suite under `web/`), the CI workflow that runs them on every pull request, and the fact that tests were written inside the Build and Review runs. If `EVIDENCE.md` still has no standalone Test-stage run, say so in the same row in a few words.
   - Ship: the live site, `deploy.yml`, the Release archive that capture and deploy restore from, and the number of merged pull requests (26 on 6 December 2026).
   - Review: say that every pull request gets an independent `codex review` followed by a fix pass, and give the number of review records under `evidence/sessions/` (count the files whose names contain `-review-` and end in `.md`, excluding `fix-review` files and `.prompt.md` files) next to the example link.
   - Under the model table add one sentence with the ledger's own numbers on 6 December 2026: count the data rows of `evidence/ledger.csv` and the runs per model and per effort level yourself and write those. Do not copy numbers from this prompt.
7. **Update the package table.** MP-43 (Packed exact-lot history) is now in progress. Leave the other rows as they are.
8. **Say how session files are recorded.** In `EVIDENCE.md`, in the introduction above the first table, add one sentence: session summaries are the model's final messages as recorded; local checkout paths in them are rewritten to repository-relative links and the home directory to `~`; the wording is not edited.

## Evidence row

This run is `gpt-6.1-terra` at `low` effort, recorded by the session logger as stage `fix-review-readme`. Add one `EVIDENCE.md` Review row with exactly that model and effort, link the review record and this session's summary (`evidence/sessions/<timestamp>-fix-review-readme.md`; the logger has already written `<timestamp>-fix-review-readme.prompt.md` there, which gives you the timestamp), and write `see ledger` in the token column. The `codex review` run itself has no ledger row: say so in the row and invent no numbers. Never write "GPT-6 family" or "unavailable". Write links relative to the repository, never a local checkout path.

No git. No writes to `evidence/ledger.csv`. No logos, no badges, no secret, no personal contact detail, no absolute local path.

Finish with a table: item → what changed → where → status, then every number you wrote in the README with the command or file that produced it.
