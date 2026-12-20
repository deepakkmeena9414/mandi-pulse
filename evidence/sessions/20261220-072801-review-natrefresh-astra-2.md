# Codex review · national refresh after rebase and budget trim (Astra)

`codex review --base origin/main` · gpt-6.3-astra · high · 20 Dec 2026 · fix/national-refresh at be0a210

All 161 existing NationalFlow and v2 reader tests passed, but additional offline fixture checks reproduced stale selection commits, inaccessible saved comparisons, navigation races and misleading offline availability. These issues affect release consistency and offline recovery beyond the five explicitly deferred findings.

Full review comments:

- [P2] Revalidate the release when retrying a failed crop selection — web/src/components/NationalFlow.tsx:201-205
  `retry.current` retains the original selection callback, so `confirm()` sees the pre-failure `saved` value even after `keepSaved()` marks the display as cached. I reproduced this by failing the Ujjain Soybean quote request with 503, publishing a successor without Soybean, restoring the predecessor shard and pressing Retry. Only the old quote was fetched, and Soybean was saved as live. Read the current display's saved status when deciding whether to reuse the pointer, or force revalidation on Retry. This preserves the last-good disclosure required by [AGENTS.md:44](AGENTS.md#L44).

- [P2] Recover saved selections when the cached picker has failed — web/src/lib/v2-comparison.ts:444-446
  If a retired district shard triggers `prepare()` and that pointer request fails, the cached picker retains a rejected `current` promise. The new `confirm()` awaits it before reaching `loadSelection()` and its saved-copy fallback. With Wheat and Soybean downloaded for Ujjain, I reproduced a Dewas 404 followed by a pointer 503, returned to Soybean, disconnected and selected Wheat. The app reported no saved prices despite both snapshots being present. Discard the failed picker or allow confirmation to reach the validated selection cache independently, as required by [web/AGENTS.md:32](web/AGENTS.md#L32).

- [P2] Cancel pending nearby selections when changing area — web/src/components/NationalFlow.tsx:332-335
  The nearby-district shortcut now leaves Today interactive while its selection is pending. Starting from Ujjain Wheat, delay `latest.json`, tap Dewas, then tap Change area. The state picker opens, but the `busy` early return leaves the Dewas request active. Once released, it saves Dewas and takes the farmer back to Today without another confirmation. Invalidate the pending foreground selection when entering the area picker, or disable conflicting navigation until it finishes.

- [P3] Show the empty saved-price directory when offline — web/src/components/GrossPrices.tsx:116-122
  With a downloaded Ujjain comparison but no saved gross-price pages, disconnect and open Change area → Reported prices. Because `current` contains the comparison entry, the empty saved directory falls through to the catalogue and advertises states whose prices cannot be opened offline. The previous implementation showed the no-saved-prices message here. Use the validated saved directory for the offline root even when it is empty, while retaining any necessary route-specific index fallback ([web/AGENTS.md:32](web/AGENTS.md#L32)).

