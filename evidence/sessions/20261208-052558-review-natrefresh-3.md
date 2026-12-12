# Codex review · national refresh round 3

`codex review --base origin/main` · gpt-6.2-sol · high · 8 Dec 2026 · branch fix/national-refresh at d817971

All 452 existing web tests passed, but additional offline fixtures reproduced incorrect saved selections, stale district choices, and loss of usable reported-price data and keyboard focus during refresh.

Full review comments:

- [P2] Retain the chosen crop when a district disappears — web/src/components/NationalFlow.tsx:202-206
  With Ujjain Soybean saved, choose Wheat during a reconnect that removes Ujjain but keeps Wheat. The picker correctly asks for a replacement district, but choosing Dewas silently opens and saves Soybean: the recovery branch drops the attempted selection, so `chooseDistrict()` uses `initial.current.cropId`. Retain the attempted crop and ask only for the missing district, as required by the [national picker contract](docs/adr/0011-nationwide-registry-and-bundle.md#L78).

- [P2] Recheck the active release before saving a nearby district — web/src/components/NationalFlow.tsx:348-350
  Restore the saved Ujjain Wheat comparison, publish a successor that removes Dewas while leaving predecessor files readable, then tap Dewas under nearby districts. The shortcut now seeds the picker from the old comparison instead of reopening from `latest.json`; confirmation reuses the startup pointer and saves the removed district as live. Revalidate this warm shortcut without adding a request to the cold manual flow ([ADR 0011](docs/adr/0011-nationwide-registry-and-bundle.md#L49)).

- [P2] Apply the pending Change area refresh to the chosen state — web/src/components/NationalFlow.tsx:315-320
  From a restored Ujjain comparison, open Change area and tap Madhya Pradesh before the delayed `latest.json` check resolves. The state click supersedes the refresh and loads districts from the predecessor, so the successor's renamed Ujjain district never appears even after the check succeeds. Let the state choice await the in-flight check, then load that state from the validated release ([AGENTS.md:51](AGENTS.md#L51)).

- [P2] Keep the last good reported-price index on partial refresh — web/src/components/GrossPrices.tsx:95-96
  Open Madhya Pradesh's reported crop list, then reconnect after publishing a valid successor whose `gross/mp/index.json` returns 503. The refresh replaces the usable list with an error: `fromCache()` only handles crop URLs, so it cannot recover the predecessor index. Keep the validated list and its original date, mark it as saved, and offer Retry ([AGENTS.md:44](AGENTS.md#L44)).

- [P3] Restore focus when a refreshed reported crop list disappears — web/src/components/GrossPrices.tsx:138-142
  With focus in the search field on `#/reported/mp`, reconnect to a valid successor that no longer has gross reports for Madhya Pradesh. The empty state unmounts the entire picker, so its option-level focus recovery cannot run and focus falls to the document body. Move focus to the screen heading or Back button when the focused picker disappears ([AGENTS.md:45](AGENTS.md#L45)).






