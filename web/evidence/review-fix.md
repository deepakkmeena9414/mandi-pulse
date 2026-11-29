# Web shell review fix

The supplied branch review used `gpt-6.2-sol` at high effort. The fix pass used Codex CLI with `gpt-6.2-sol` at medium effort for a defined set of implementation changes with offline reproductions. The fix pass ran without subagents.

The red run reported 10 expected failures and 28 passes. Its cases reproduced the exact ₹1,000 Hoshiarpur threshold and ₹950/q tie, the two GPS outcomes, the 12 km Kalanaur origin, the missing crop heading focus, the collapsed 101% fee, the exact capture lookup, and the offline message in both languages. The green run passed all 38 tests in 3 files. Lint, strict typecheck and the production build passed. [App regressions](../src/App.test.tsx) · [Trip regressions](../src/lib/trip.test.ts) · [Capture lookup](../src/lib/market-data.test.ts)

The build reported approximately 148 KiB for the initial HTML, CSS, JS, fixture and both emitted fonts combined, using gzip sizes for text and file sizes for fonts. Chrome could not start in the shell sandbox, and desktop Chrome access was unavailable. Keyboard focus was verified in the DOM regression suite. TalkBack and slow 3G remain unmeasured.

## Run ledger

Token counters are the latest available snapshot when this entry was written.

| Start (IST) | Stage | Model | Effort | Input | Cached input | Output | Reasoning |
|---|---|---|---|---:|---:|---:|---:|
| 2026-11-29 22:22:49 | Review fix | gpt-6.2-sol | medium | 1,977,135 | 1,906,688 | 15,203 | 4,553 |

## Web data polish review fix

The supplied review ran with `gpt-6.2-sol` at high effort. The fix pass used Codex CLI with `gpt-6.2-sol` at medium effort because the nine findings had bounded reproductions and a written product contract. No subagent ran.

The first run reproduced all nine findings and reported 12 failures and 69 passes. The final run passed 83 web tests in 9 files and all 33 offline pipeline tests. Web ESLint, strict TypeScript, and the production build passed. This checkout had no separate CI workflow. [Today and area regressions](../src/App.test.tsx) · [Cache and health regressions](../src/lib/published.test.ts) · [Currency regression](../src/lib/format.test.ts) · [Outlook regression](../src/lib/history.test.ts) · [Chart scale regression](../src/components/HistoryChart.test.tsx) · [Chart failure regression](../src/components/MandiDetail.test.tsx)

A jsdom smoke check loaded the production build with the 29 November publisher files and the chart chunk omitted. The pilot distances retained their example labels, and Kalanaur's current quote and dated table remained usable after the chunk failed. The estimated first-route assets were 120 KiB in English and 148 KiB in Hindi, before background shell caching. Chrome exited during startup in this sandbox. Layout, TalkBack, and throttled mobile performance remain unverified.

Token counters reflect the latest available snapshot for this entry.

| Start (IST) | Stage | Model | Effort | Input | Cached input | Output | Reasoning |
|---|---|---|---|---:|---:|---:|---:|
| 2026-11-29 23:10:20 | Web data polish review fix | gpt-6.2-sol | medium | 2,329,865 | 2,233,088 | 18,001 | 4,393 |
