# ADR 0003 · Verified gates, district origins and editable distance

**Proposed · 29 Nov 2026**

**Context.** The feed has market names but no coordinates. Its geography includes old district assignments. The saved adjacency lookup narrows the search area. It cannot establish how far a loaded vehicle can travel. [District lookup](../../data/snapshots/2026-11-29-district-adjacency.json)

**Decision.** Maintain a district anchor and stable mandi IDs. Geocode the bounded pilot snapshot list once using Nominatim on one machine, one request at a time, at most one per second, with an identifying user agent, caching and attribution. Accept matched market-site points and record town and district approximations separately. Hand-check gates, wholesale channel, district aliases and market-level overrides before activating trip advice. The initial release uses great-circle distances × 1.3 from the origin district anchor. Store the method, origin, endpoint precision and date. A later release can batch one-way road distances from district anchors to reviewed gates using OpenRouteService within its limits. Refresh distances when gates or anchors change. [Nominatim policy](https://operations.osmfoundation.org/policies/nominatim/) · [ORS restrictions](https://openrouteservice.org/restrictions/)

**Alternatives.** Live routing would require connectivity and recurring requests. Exact farm origins raise privacy and data-transfer costs. With known coordinates but unavailable routing, use haversine × 1.3 and label “estimated road distance”. Missing coordinates give unknown distance. User edits take precedence.

**Consequence and revisit.** GPS chooses a district on-device. Even a road value describes travel from the named district anchor. Show this beside every estimate. Confirm actual farm distances before activating alerts. Recheck routes against local freight and arrival constraints.
