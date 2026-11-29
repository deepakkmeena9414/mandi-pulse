# ADR 0002 · Preserve dated revisions and publish small history files

**Proposed · 29 Nov 2026**

**Context.** The previous-day query in Understand returned zero. The 29 Nov archive is a starting point for history. Daily overwrites would lose corrections and make health counts hard to reproduce. [Understand](../01-understand.md)

**Decision.** Keep complete raw snapshots as compressed, append-only GitHub Release assets outside the Pages payload. Key them by IST arrival date and content hash. Store an index with fetch time, upstream update, count and checksum. Identical input reuses the raw asset. Changed content creates a revision. Keep the collected pilot archive through submission and review size monthly thereafter. Preserve the original Understand files in place.

Build the screened day from its latest complete revision. Derive a 30-calendar-day history per state/crop/mandi, split by exact lot. Publish immutable shards and a latest pointer in a single deployment. Retain the preceding release for older clients. Missing days stay missing. Raw assets allow a deterministic rebuild of old releases.

**Alternatives.** A query database adds a service to each chart request. Full national JSON on the handset transfers thousands of irrelevant rows. Actions artifacts alone depend on temporary retention.

**Consequence and revisit.** Derived files can be regenerated. Check storage, correction handling and sample replay monthly. Move archives if growth exceeds free limits while retaining hashes and provenance.
