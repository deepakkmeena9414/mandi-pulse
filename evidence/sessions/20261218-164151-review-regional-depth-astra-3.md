# Codex review · legacy photo pair backfill delta (Astra)

`codex review --base eab7e18` · gpt-6.3-astra · high · 18 Dec 2026 · feat/regional-depth at b84d25a

The 48 release-bridge tests and 23 targeted shuffled web tests pass, but two additional offline reproductions expose remaining withdrawal failures. A frozen-pilot migration can republish a withdrawn photograph on rollback, and worker activation can leave predecessor artwork visible.

Full review comments:

- [P1] Backfill photo variants from the restored frozen pilot pair — scripts/ci/releases.py:1443-1445
  The backfill only visits `prefixes`, which excludes `frozenPilotPair` once bridge retirement clears its pins and its shell retention expires. I reproduced this with `BridgeTests`: publish single- then dual-size photography, freeze the dual-size pair, deploy two replacement shells, remove `photoVariants` to simulate a legacy record, and retire the bridge after 16 days. Assembly downloads and verifies the frozen pair but records no association. Withdrawing the compact hash and rolling back to the single-size pair then republishes the full JPEG. Include already-restored frozen pairs in the backfill without adding downloads, consistent with the [rollback review rule](AGENTS.md#L51).

- [P2] Wait for worker activation before refreshing cached artwork — web/src/components/RegionArt.tsx:114-118
  `controllerchange` can fire while the new controller is still activating, before `retainShells()` writes its activation marker in `service-worker.js:80`. The immediate `load()` can therefore select the retained predecessor and restore its withdrawn photograph, with no subsequent refresh when activation completes. I reproduced this offline by dispatching `controllerchange` before publishing the new marker and then dispatching the controller's `activated` state change; the old JPEG remained visible. Clear and invalidate pending artwork immediately, but defer the replacement lookup until the new controller finishes activation, as required by the [worker update contract](web/AGENTS.md#L36).

