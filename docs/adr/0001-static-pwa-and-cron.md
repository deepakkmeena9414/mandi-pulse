# ADR 0001 · Static PWA and scheduled ingestion

**Proposed · 29 Nov 2026**

**Context.** Two farmers can read the same dated quotes yet need different rankings because their loads and freight differ. A farmer may reopen the comparison without a signal.

**Decision.** Build a Vite/React/TypeScript PWA. Calculate net locally, with the same pure arithmetic used by the alert job. Run ingestion in GitHub Actions at 07:15 and 17:15 IST, initially. Serialise runs, validate envelopes and publish a complete release before evaluating sends. Keep credentials in job secrets. No runtime LLM, paid API or user-facing compute service.

**Alternatives.** A request-time server could respond to upstream corrections sooner. It also adds an online dependency to the farmer’s journey and repeats upstream work. Direct browser fetches would expose the API credential.

**Consequence and revisit.** A fresh quote can arrive between slots. Display quote date, capture time and job outcome. Move the slots if weekday observations show they miss pre-departure quotes. Revisit frequency only against quota and field evidence.
