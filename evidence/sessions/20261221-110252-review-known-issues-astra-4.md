# Codex review 4 · merged known-issues fix #64 (gpt-6.3-astra, high)

All 181 existing NationalFlow and v2 reader tests passed, but three additional offline fixture tests reproduced regressions that passed against the base implementation. Two can present superseded prices without a saved-data warning, and one prevents crop confirmation when an already-verified district becomes unavailable.

Full review comments:

- [P2] Reject superseded refreshes for parked comparisons — web/src/components/NationalFlow.tsx:274-278
  A delayed comparison refresh can overwrite a newer picker decision and restore obsolete prices without a saved-data warning. I reproduced this by holding the Ujjain Soybean reconnect cache lock, publishing a successor without Wheat, selecting Wheat, and releasing the lock after the successor picker appeared. Back to saved then displayed the predecessor as live. The task identity check does not account for a newer release verified by `confirm()`. Preserve the saved status or revalidate the parked comparison when a newer release has already been observed, as required by [AGENTS.md:44](AGENTS.md#L44).

- [P2] Prevent older parent refreshes from replacing newer gross prices — web/src/components/GrossPrices.tsx:140-143
  The new catalogue precedence assumes that a changed parent entry is newer than the gross screen's independently verified entry. I reproduced this by delaying the predecessor comparison's reconnect cache write, publishing a successor, reconnecting on Reported prices and opening successor Tur, then releasing the delayed write. Tur reverted from the successor capture to the predecessor without a cached-data warning. Compare verification order before replacing a live crop's release, so an older parent check cannot supersede a newer gross check ([AGENTS.md:44](AGENTS.md#L44)).

- [P2] Retain verified picker shards through crop confirmation — web/src/components/NationalFlow.tsx:347-353
  Waiting for reconnect and reopening the picker with the refreshed pointer discards its immutable document cache even when the release is unchanged. I reproduced this by manually selecting Ujjain Soybean, choosing Madhya Pradesh during a same-release reconnect, then making the Ujjain district shard return 503. The district and crop lists open, but selecting Wheat downloads the catalogue, state and district again and fails; the base implementation succeeds. Carry the verified documents into confirmation or reuse the compatible picker session so selecting another crop does not depend on redundant downloads ([AGENTS.md:52](AGENTS.md#L52)).

