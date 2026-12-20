# Codex review 3 · national refresh known-issues fix (gpt-6.3-astra, high)

All 176 existing NationalFlow and v2 reader tests passed, but additional offline fixture tests reproduced five remaining defects. The most consequential are unlabelled stale prices after cancelling navigation, inaccessible current gross quotes after pagination changes, and lost offline selection persistence.

Full review comments:

- [P2] Preserve comparison refreshes when cancelling a state selection — web/src/components/NationalFlow.tsx:338-343
  I reproduced a stale-price race with `refreshRace({ reconnect: true })`: open Change area, choose Madhya Pradesh, tap Back to saved before releasing the delayed pointer, then finish the refresh. Today retains the predecessor capture without a cached-data warning even though the successor downloaded successfully. `chooseState()` invalidates the comparison token, and cancelling its wait prevents `keepSaved()` from running. Keep the comparison refresh independent of picker navigation, applying its verified result or explicitly marking the retained snapshot as saved ([AGENTS.md:44](AGENTS.md#L44)).

- [P2] Handle removed gross pages separately from removed crops — web/src/components/GrossPrices.tsx:173-177
  When Tur has two pages in release A and only one in release B, reconnecting while viewing page 002 now displays “No matching quotes” and removes the page selector, despite B containing valid Tur prices on page 001. I reproduced this with `giveTurTwoPages()` followed by a successor using the original single-page fixture. Distinguish an obsolete part ID from a genuinely absent crop or state and offer the successor's available page instead of reporting no quotes.

- [P2] Retain the verified district across reconnect picker steps — web/src/components/NationalFlow.tsx:242-246
  The refreshed district is passed to `pickState()` but discarded when the farmer chooses a state without a district ID. I reproduced this by extending the second-review reconnect fixture: after the successor Soybean quote starts, make `districts/mp-ujjain.json` return 503, finish the quote and choose Ujjain district. The picker downloads that district a second time and shows an error instead of the crop list. Retain the matching validated district for the next picker step, avoiding both the additional network dependency and the 3G cost ([AGENTS.md:52](AGENTS.md#L52)).

- [P2] Persist verified offline choices during area navigation — web/src/components/NationalFlow.tsx:278-284
  The new persistence check only runs through `ready()` with the original refresh token. I reproduced this by saving both crops, choosing Wheat offline, reconnecting, choosing Madhya Pradesh through Change area before releasing the pointer, then returning to the saved comparison after the district list loads. Wheat has successfully validated, but settings still contain Soybean and Today incorrectly offers Retry. Preserve the successful validation of the parked comparison and persist its exact IDs when no replacement selection has been confirmed.

- [P3] Prefer the newest saved state label in the offline directory — web/src/lib/v2-details.ts:180-181
  `listSavedGross()` now returns multiple releases newest-first, but `GrossPrices` constructs its state map with last-write-wins semantics. I reproduced this by saving Tur page 002 on A and the default page on B with the successor's renamed Madhya Pradesh label. The offline state directory displays A's older name and aliases, even though B is the preferred release. Deduplicate states by retaining the first entry from the sorted directory so browsing and searching use the newest validated labels.

