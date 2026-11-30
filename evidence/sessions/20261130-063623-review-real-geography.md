All 42 pipeline tests and seven release tests passed offline. The seed still feeds an unknown mandi distance into freight calculations as zero, and the app does not use the published first-open selection or show the precision of estimated destinations.

Full review comments:

- [P1] Keep same-district fallbacks out of freight calculations — ~/Desktop/mandi-pulse-worktrees/geo/pipeline/geography.py:54-57
  In the 29 November seed, choosing Dhar and Soybean makes Kukshi APMC the nearest covered mandi at 0 km. Its location match was rejected, so the route measures the Dhar anchor against itself. Once the farmer enters a rate and fees, the app treats that zero as known, charges no freight to Kukshi, and uses it to calculate gains. Publish the distance as unknown for this case and require a manual distance before using it as the baseline ([AGENTS.md:41](AGENTS.md#L41), [plan:45–48](docs/02-plan.md#L45-L48)).

- [P2] Use the published region on first open — ~/Desktop/mandi-pulse-worktrees/geo/config/coverage.json:150-152
  With the 29 November seed and no saved settings, `App.tsx:60` still loads the hardcoded Hoshiarpur/radish selection, so a new visitor never sees the configured Ujjain/soybean view with six matching quotes. The golden test checks the catalogue fields but not the selection the app requests. Read and validate the published default on first open, while preserving saved selections and a fallback for older catalogues ([AGENTS.md:37](AGENTS.md#L37), [plan:102](docs/02-plan.md#L102)).

- [P2] Preserve field-confirmed gates when merging geocoded data — ~/Desktop/mandi-pulse-worktrees/geo/pipeline/coverage.py:97-100
  Set a surveyed `gate` and `verifiedOn` for `pb-ahmedgarh` in `coverage.json` and load `Coverage`: the generated town match overwrites the gate with `null` but leaves the verification date intact. The farmer loses directions to the surveyed entrance, and the release reports verification alongside an unrelated town-centre estimate. Keep the confirmed point authoritative for the gate and route endpoint, or invalidate verification explicitly when replacing that point ([distance ADR:7](docs/adr/0003-distances.md#L7)).

- [P2] Show where each estimated distance ends — ~/Desktop/mandi-pulse-worktrees/geo/pipeline/geography.py:58-59
  In the 29 November Ujjain/soybean view, Gautampura APMC's 88 km estimate ends at the Indore district centre, not at the mandi. `Today.tsx` renders only `route.method`, so the farmer sees the same generic estimate label used for a mapped market site. Use the published `destinationMethod` in the comparison and trip editor so farmers know which distances need checking before they use them for freight ([distance ADR:7](docs/adr/0003-distances.md#L7), [plan:105](docs/02-plan.md#L105)).

- [P2] Display OpenStreetMap attribution beside the map — ~/Desktop/mandi-pulse-worktrees/geo/pipeline/publish.py:95-97
  The seed release adds OpenStreetMap-derived anchors and market points to the schematic map, but `MarketMap.tsx:87–89` renders no credit or licence link. Publishing attribution in `catalogue.json` does not make it visible to people viewing the map. Render the supplied credit alongside maps that use these points ([AGENTS.md:38](AGENTS.md#L38), [distance ADR:7](docs/adr/0003-distances.md#L7)).

- [P3] Continue geocoding after rejecting a candidate — ~/Desktop/mandi-pulse-worktrees/geo/scripts/geo/geocode.py:318-321
  With an in-district market on the second mocked query and a result more than 60 km away on the first, `resolve_market` makes only one request and publishes a district fallback. The same branch can also discard an accepted town point or prevent a pinned override from running. Reject the individual result, retain any usable match, and fall back to the district only after the remaining queries fail.
