# Codex review · national refresh final (Astra)

`codex review --base origin/main` · gpt-6.3-astra · high · 18 Dec 2026 · fix/national-refresh at f16a0cb

All 108 existing NationalFlow tests passed, but additional offline fixture tests reproduced five gaps in refresh handling, saved-page availability, selection persistence and error feedback. In particular, a predecessor release can remain displayed without a saved-data warning after a successful refresh.

Full review comments:

- [P2] Await an in-flight reconnect when changing area — web/src/components/NationalFlow.tsx:329-334
  With `refreshRace({ reconnect: true })`, open Change area and choose Madhya Pradesh before releasing the delayed pointer. `changeArea()` returns because `refreshing` is true, but `chooseState()` only awaits `areaRefresh.current`. Its new request token then invalidates the reconnect, leaving the farmer on the predecessor's Ujjain district list even after the successor has loaded. Share the reconnect check with area navigation so the new district list appears on success and the dated fallback remains labelled on failure, as required by [AGENTS.md:44](AGENTS.md#L44).

- [P2] Mark superseded reported-price crops as saved — web/src/components/GrossPrices.tsx:113-115
  During a delayed reconnect, open the MP reported-price index and select Tur before the successor arrives. When the parent publishes the successor, `scope.entry` still overrides the new catalogue entry, and `scope.saved` remains false. The predecessor's prices therefore remain on screen without a cached-data warning even when the successor has a valid Tur shard. Refresh the crop against the new entry or explicitly mark the retained release as saved until its replacement succeeds ([AGENTS.md:44](AGENTS.md#L44)).

- [P2] Keep newer saved gross pages reachable from the directory — web/src/lib/v2-details.ts:120-126
  Save Tur's default page on release A and page 002 on release B, then go offline, return to the crop directory and choose Tur. `listSavedGross()` prefers the default alias from A, while the new release-scoped selector correctly refuses to open B's page 002. The farmer consequently sees “This page wasn’t saved” despite having downloaded it. Make the directory prefer the most recently validated release or expose separate dated selections, without weakening the selector's release matching. This preserves the offline reopening contract in [web/AGENTS.md:32](web/AGENTS.md#L32).

- [P2] Persist an offline crop choice after live validation — web/src/components/NationalFlow.tsx:260-262
  With both Wheat and Soybean downloaded for Ujjain and Soybean saved in settings, select Wheat offline and reconnect. The successful refresh removes the saved-data warning and displays live Wheat, but `start()` only requests a settings update when the state ID differs. Reloading therefore returns to Soybean. Deferring persistence while the selection is cached is appropriate, but retain the pending choice and save its IDs once that exact selection passes live validation.

- [P3] Explain unavailable nearby districts while offline — web/src/components/NationalFlow.tsx:427-429
  From the Ujjain Wheat no-quotes fixture, disconnect without having saved Dewas and tap the Dewas shortcut. The new `select()` path stays on Today, where the failed request produces only the generic saved-quotes notice and Retry is hidden offline. The farmer receives no indication that Dewas could not be opened. Show a selection-specific offline error while retaining the previous comparison, or restore the picker error path for this shortcut ([AGENTS.md:45](AGENTS.md#L45)).

