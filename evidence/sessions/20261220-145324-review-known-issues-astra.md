# Codex review · national refresh known-issues fix (gpt-6.3-astra, high)

All 170 existing NationalFlow and v2 reader tests passed, but additional offline fixture tests reproduced two regressions and an incomplete cancellation guard. Most importantly, returning from the crop picker during reconnect can leave superseded prices displayed without a saved-data warning.

Full review comments:

- [P2] Keep comparison refreshes active when returning to Today — web/src/components/NationalFlow.tsx:271-273
  Registering the comparison refresh in `areaRefresh.current` makes the Back to saved handler cancel it alongside area-only checks. With `refreshRace({ reconnect: true })`, open the Soybean picker, tap Back to saved, then release the delayed pointer. I reproduced Today retaining the predecessor capture without a cached-data warning even though the successor quotes downloaded successfully. Distinguish comparison refreshes from cancellable area checks so returning to Today still applies the verified successor ([AGENTS.md:44](AGENTS.md#L44)).

- [P2] Retain valid picker shards after transient request failures — web/src/components/NationalFlow.tsx:158-162
  Clearing the entire picker on every failed action discards successfully downloaded immutable shards, not just rejected release checks. I reproduced this by failing the Ujjain Soybean quote with 503, restoring it, and making the state shard unavailable while keeping the same release. Retry now fails fetching the previously validated state, whereas main successfully loads the quote. Invalidate only a picker whose session is unusable, retaining valid shards while still rechecking the pointer on Retry.

- [P3] Recheck selection cancellation immediately before cache writes — web/src/lib/v2-comparison.ts:361-363
  The new activity check runs before `commit()`, but `save()` can subsequently wait for a Web Lock and asynchronous cache reads. I reproduced a Dewas selection being saved after Change area cancelled it by holding the selection's Web Lock until the state picker opened. Pass the activity guard through to the write callback and check it immediately before `cache.put()` so cancellation also protects the saved snapshot, not just navigation and settings.

