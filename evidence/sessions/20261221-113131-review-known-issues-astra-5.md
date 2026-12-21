# Codex review 5 · release-order guard (gpt-6.3-astra, high)

All 184 existing flow and reader tests passed, but two additional offline fixture tests failed on this patch and passed against the merge base. The changes can discard a valid refreshed comparison and prevent reopening a previously downloaded district offline.

Full review comments:

- [P2] Accept delayed comparisons matching the latest verified release — web/src/components/NationalFlow.tsx:280-280
  The guard discards a valid comparison when two successive checks verify the same release. I reproduced this with `refreshRace({ reconnect: true })`, delaying the successor Soybean quote shard and selecting the removed Wheat crop before releasing it. Both checks verify the successor, but Back to saved displays the predecessor capture (09:46 UTC) instead of the successfully refreshed successor (10:00 UTC). Track the release identity alongside verification order and accept matching refreshes without overwriting newer verification metadata. This also needs duplicate-delivery regression coverage per [AGENTS.md:51–52](AGENTS.md#L51-L52).

- [P2] Retain reused district documents in the picker session — web/src/lib/v2-comparison.ts:485-487
  Returning the supplied district directly bypasses `preparePicker`'s document cache, so the picker loses that verified shard after another district becomes current. I reproduced this with `saveBothCrops()`, selecting Dewas Soybean through the district picker, going offline, and returning to Ujjain through the crop picker. The app requests `districts/mp-ujjain.json` and fails instead of opening the previously downloaded Wheat comparison. Seed the release-scoped picker cache with reused documents so subsequent navigation retains offline access, as required by [web/AGENTS.md:32](web/AGENTS.md#L32).

