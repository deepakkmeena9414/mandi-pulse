# ADR 0003 · Verified gates, district origins and editable distance

**Proposed · 29 Nov 2026**

**Context.** The feed has market names but no coordinates. Its geography includes old district assignments. The saved adjacency lookup narrows the search area. It cannot establish how far a loaded vehicle can travel. [District lookup](../../data/snapshots/2026-11-29-district-adjacency.json)

**Decision.** Maintain a reviewed district anchor and stable mandi IDs. Geocode a bounded pilot list once using Nominatim, one request at a time, at most one per second, with identifying user agent, caching and attribution. Hand-check gates, wholesale channel, district aliases and market-level overrides. Ambiguous matches stay unresolved. Batch one-way road distances from each district anchor to its reviewed local gates using OpenRouteService once within free limits. Store method, origin and date. Refresh only when gates or anchors change. [Nominatim policy](https://operations.osmfoundation.org/policies/nominatim/) · [ORS restrictions](https://openrouteservice.org/restrictions/)

**Alternatives.** Live routing would require connectivity and recurring requests. Exact farm origins raise privacy and data-transfer costs. With known coordinates but unavailable routing, use haversine × 1.3 and label “estimated road distance”. Missing coordinates give unknown distance. User edits take precedence.

**Consequence and revisit.** GPS chooses a district on-device. Even a road value describes travel from the named district anchor. Show this beside every estimate. Confirm actual farm distances before activating alerts. Recheck routes against local freight and arrival constraints.
