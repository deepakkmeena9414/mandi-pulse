# Codex review 6 · same-release refresh and district cache (gpt-6.3-astra, high)

All 186 existing flow and reader tests passed, but two additional offline regression tests reproduced inconsistent verification metadata. The same-release reconciliation can associate quotes with an incompatible manifest and does not preserve the newer check across an offline restart.

Full review comments:

- [P2] Validate manifest agreement before merging verification metadata — web/src/components/NationalFlow.tsx:284-287
  Matching `releaseId` alone does not establish that the two manifests agree. I reproduced this using the duplicate-delivery fixture with the second pointer's `fetchedAt` changed to 08:00 UTC while retaining its release ID. Back to saved then displayed an 08:00 capture for Soybean observations fetched at 09:45 UTC. The comparison was validated against the original pointer, not the replacement. Apply the existing `releaseManifest` agreement checks before merging, and retain the validated comparison with an appropriate warning on disagreement ([AGENTS.md:44](AGENTS.md#L44)).

- [P2] Persist the newer check when accepting a delayed comparison — web/src/components/NationalFlow.tsx:286-287
  The replacement entry is applied only in memory, after `loadSelection()` has committed the older health report and check time. Extending the new duplicate-delivery test to unmount and reopen offline reproduces the discrepancy: the displayed check regresses from 15:31 to 15:15 IST, and the cached-as-of time from 05:32 to 05:30. A newer failed-capture warning can likewise disappear on restart. Reconcile the metadata in the atomic saved snapshot as well as the displayed comparison, and cover a cold offline reopen ([web/AGENTS.md:32](web/AGENTS.md#L32)).

