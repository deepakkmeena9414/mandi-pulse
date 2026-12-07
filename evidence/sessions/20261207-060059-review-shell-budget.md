Lint, type checking, all 338 existing web tests, and the publisher's Hindi byte check passed. A targeted test passed on the base and reproduced the extra language prompt on the patch; the new browser audit also omits two production startup conditions required by the national performance contract.

Full review comments:

- [P2] Time cold comparisons with the service worker enabled — ~/Desktop/mandi-pulse-worktrees/shell/web/scripts/measure-national-shell.mjs:142-144
  The throttled audit blocks service workers, but a fresh production visit registers the worker at page load and can start roughly 278 KB of precache downloads before the farmer picks a crop. If installation is still running at selection time, it competes with the quote request on slow 3G; the reported five-second check cannot catch that delay. Keep worker bytes separate from foreground bytes, but add a worker-enabled timing run and verify that optional precache waits until useful paint, as required by [ADR 0011](docs/adr/0011-nationwide-registry-and-bundle.md#L60).

- [P2] Add a cold saved-selection case to the shell audit — ~/Desktop/mandi-pulse-worktrees/shell/web/scripts/measure-national-shell.mjs:161-164
  Every throttled case goes through `pickComparison`, so the budget check never exercises the separate `loadSelection` startup path used by a farmer with saved IDs. The installed offline reload uses a warm cache and cannot cover that case. Seed the saved language and Ujjain soybean IDs in a fresh context without a cached release, then measure navigation to the restored comparison in both languages, as required by [ADR 0011](docs/adr/0011-nationwide-registry-and-bundle.md#L60).

- [P3] Honor the language chosen in Settings on first entry — ~/Desktop/mandi-pulse-worktrees/shell/web/src/App.tsx:118-120
  With empty storage, open the national build at `#/settings`, choose Hindi, and select Continue. The base goes directly to the Hindi state picker, but the patch shows the language chooser again because `choosingLanguage` still holds its initial English-session value. Mark the welcome step complete when the farmer continues from Settings, while keeping the welcome screen's own language tiles as a preview until Continue.
