# Codex review · regional depth final (Astra)

`codex review --base origin/main` · gpt-6.3-astra · high · 18 Dec 2026 · feat/regional-depth at 442b9d4

The targeted web and Python suites pass against the current inventory, but offline reproductions exposed deployment and regression-test failures during legitimate photo withdrawals. The responsive image selection and Welcome cache lookup also introduce avoidable transfers.

Full review comments:

- [P1] Keep new withdrawals independent of expired release archives — scripts/ci/releases.py:940-947
  Every newly withdrawn hash triggers a full download and validation of every historical Pages pair. In an offline `BridgeTests` replay, truncating an expired pair that never contained photography blocked a new withdrawal even when both JPEG hashes were supplied. This leaves the withdrawn images live and blocks subsequent deployments until the unrelated archive is repaired. Persist verified variant associations as pairs are published, or otherwise bound discovery so unrelated expired archives cannot block a takedown. See the [rollback and partial-fetch review rule](AGENTS.md#L51).

- [P2] Allow art-only regions in the compact-photo regression tests — web/src/components/RegionArt.test.ts:18-22
  Running the documented `publish_review --remove mp` workflow in a temporary copy produced 12 failures across the two regional Vitest files and a Python `KeyError` in `test_generates_a_compact_jpeg_from_reviewed_local_bytes`. This new assertion requires every region to have a compact photo even though removal intentionally preserves an art-only entry. Check compact variants only for photographed entries, derive credit counts from those entries, and use independent photo fixtures for rendering and encoding tests so legitimate withdrawals pass the [offline regression checks](AGENTS.md#L52).

- [P3] Check the active shell before loading Welcome artwork code — web/src/components/Welcome.tsx:24-26
  `caches.match()` without a cache name searches every cache, including the retained predecessor. After an update, a manifest available only in the previous shell therefore enables the lazy `RegionArt` import and its CSS even though `readCachedRegion()` subsequently rejects that generation. On a slow connection this downloads optional code before the first comparison for artwork that cannot be displayed. Scope the initial lookup to the active shell and cover a predecessor-only manifest in the Welcome test, consistent with the [cache-version and mobile-cost checks](AGENTS.md#L51-L52).

- [P3] Match responsive photo sizes to the tablet layout — web/src/components/RegionArt.tsx:81-82
  At an 800 CSS px viewport with a fine pointer and 1× density, `sizes` advertises a 768 px image even though the page remains capped at `34rem` until the 880 px breakpoint in `vivid.css`. The browser can consequently select the 1,280 px JPEG for a roughly 512 px band where the 640 px variant suffices. For Ujjain that costs approximately 63 KB extra. Account for the narrower layout in `sizes` and verify the selected URL at this breakpoint under the [mobile performance rule](AGENTS.md#L45).

