The offline suites, lint, typecheck, and build passed, but the previous PWA accepts carried quotes as current, and a bundle-only restore can silently drop a historical repair. Both affect the reliability of the published comparison.

Full review comments:

- [P1] Keep carried prices out of legacy v1 quote arrays — ~/Desktop/mandi-pulse/pipeline/publish.py:170-177
  A farmer with the previous PWA shell still open can fetch this release through the unchanged v1 pointer. I verified that the base validator accepts a November 30 Kalanaur quote in a December 2 shard; the old UI ignores the row date and uses the manifest date, so it can label that price as current and offer a same-day gain preview. Keep the legacy `quotes` array current-only and expose carried rows separately, or version the feed so older clients cannot misread it. [AGENTS.md:47–48](AGENTS.md#L47-L48)

- [P2] Publish historical repairs from a bundle-only restore — ~/Desktop/mandi-pulse/pipeline/publish.py:375-380
  Replaying a complete older capture on a runner that restored only the bundle succeeds without publishing the repair. I reproduced this by publishing November 30 wheat, switching to an empty raw archive, and replaying November 29 maize: the pointer stayed unchanged, the history gap remained, and maize never appeared as a carried quote. Preserve the November 30 capture and its quality counters, but rebuild the release with the repaired November 29 observations. [pipeline/README.md:32](pipeline/README.md#L32)

- [P2] Date the carried runner-up beside the hero’s gain — ~/Desktop/mandi-pulse/web/src/components/Today.tsx:429-432
  In the Hoshiarpur fixture where Tanda Urmur leads on December 2 and Kalanaur’s runner-up quote is carried from November 30, the hero correctly suppresses the winner badge but still shows an undated “more per trip than Kalanaur” beside “Today’s quotes.” A farmer can read that margin as a comparison of two current prices. Put Kalanaur’s quote date next to the margin and label it as a dated estimate. [AGENTS.md:41](AGENTS.md#L41)

- [P2] Filter retired pairs out of restored public observations — ~/Desktop/mandi-pulse/pipeline/publish.py:122-123
  If an operator disables radish and publishes from a bundle-only restore with a new capture, the catalogue drops radish but the new public `quote-observations.json` still republishes its old prices. I reproduced this with the Punjab fixture and `radish.enabled = false`. Filter restored prices and `olderLastQuotes` against current coverage before writing the public shard; keep retired data in the raw archive. [pipeline/README.md:28](pipeline/README.md#L28)

- [P3] Count farmer-entered distances when choosing the default lot — ~/Desktop/mandi-pulse/web/src/components/Today.tsx:95-97
  With no saved lot, one mandi with a published distance for lot A beats two mandis for lot B whose distances the farmer entered manually. The default selector ignores those overrides even though the ranking can use both routes. Count effective one-way distances in the default-lot calculation so it selects the lot with the most rankable mandis. [docs/02-plan.md:36](docs/02-plan.md#L36)

- [P3] Recompute mandi freshness when the IST date changes — ~/Desktop/mandi-pulse/web/src/components/Health.tsx:195-200
  If a farmer checks mandi coverage before IST midnight and resumes the Health page the next morning without a new release, the summary updates but the checked list still excludes yesterday’s current mandis from the stale count. The list stores the classification made at fetch time. Store each mandi’s latest quote date and derive the stale list from `currentDate` so it updates without another fetch. [web/AGENTS.md:26](web/AGENTS.md#L26)
