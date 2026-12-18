# Codex review · regional depth takedown delta (Astra)

`codex review --base 442b9d4` · gpt-6.3-astra · high · 18 Dec 2026 · feat/regional-depth at eab7e18

The targeted Python and web suites pass in their default order, but an offline migration replay exposes a rollback that republishes a withdrawn photograph. The Welcome cache snapshot also permits predecessor artwork after worker activation, and the new cache regression test fails under shuffled execution.

Full review comments:

- [P1] Backfill legacy photo associations before retained pairs expire — scripts/ci/releases.py:1443-1445
  The `new_hashes` guard skips indexing retained manifests on ordinary deployments. I reproduced this with `BridgeTests`: publish a single-size pair followed by a dual-size pair, remove `photoVariants` to simulate a pre-upgrade record, deploy two replacement shells, advance beyond retention, then withdraw the compact hash and roll back to the single-size pair. The full JPEG is published again even though the dual-size archive was verified during both replacement deployments. Persist associations from already-required retained pairs during migration, even without a pending withdrawal, so subsequent rollbacks cannot restore withdrawn photography. See the [rollback and deployment-payload rule](AGENTS.md#L51).

- [P2] Recheck the active artwork cache after worker activation — web/src/components/Welcome.tsx:26-29
  Welcome now snapshots the cache name and manifest once for its entire mount. If another tab accepts a worker update, this tab remains open and its former cache becomes the retained predecessor. A subsequent connection change from 2G to 4G reruns `readCachedRegion()` against that predecessor, potentially displaying a photo removed from the new release. Previously the reader resolved the active cache on every read. Invalidate or refresh the snapshot on controller changes and ensure delayed artwork reads still target the active generation, consistent with the [worker update contract](web/AGENTS.md#L36).

- [P3] Isolate the Welcome cache cases from shared import mock state — web/src/components/WelcomeOffline.test.tsx:53-55
  The predecessor-only assertion depends on running before the active-hit case because the hoisted `loadArt` spy retains its call history. `npm --prefix web test -- WelcomeOffline --sequence.shuffle.tests --sequence.seed=3` reproduces the failure. Reset the spy and isolate the lazy import state between cases, or exercise both scenarios in one explicitly ordered test, so the [offline regression evidence](AGENTS.md#L52) remains reliable independently of test order.

