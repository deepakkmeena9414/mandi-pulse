# ADR 0006 · Opt-in Telegram alerts from the cron

**Proposed · 29 Nov 2026**

**Context.** The PWA can work offline. A useful trip notification must compare the farmer’s own confirmed load and costs to a fresh, comparable nearest-market quote. The public repo and site must never expose chat IDs.

**Decision.** The PWA prepares a short text command with the district, exact lot, language, cost assumptions, threshold and cutoff. The farmer reviews and sends it in a private bot chat. Explain that changes take effect at the next poll. Cron uses getUpdates and applies validated, idempotent subscribe/update/stop commands before evaluation, even if ingestion failed. Reply with the effective profile. A bot opt-in requires an explicit send by the farmer. Later web edits require resending the profile.

Use a private Cloudflare D1 database on Workers Free, accessed only from the cron. Store minimum subscription fields, cursor, and delivery records. Process updates in order and persist their effects before advancing the cursor. Delete subscription and linked delivery state on /stop. Keep no raw message log. Blocked chats are removed. Use scoped credentials in Actions secrets and no paid broadcasts or automatic plan upgrades. [Cloudflare D1 Free limits](https://developers.cloudflare.com/d1/platform/pricing/) · [Telegram Bot API](https://core.telegram.org/bots/api)

**Delivery.** For eligible routes, reserve a unique (chat, IST date, crop, variety, grade) key atomically before send. Include the named baseline, estimated gain per q and trip, dated quote and assumptions link. Cap at one opportunity per lot per day even after revision. Retry explicit throttling within quota and cutoff. An ambiguous send remains reserved and may miss one alert. Pause on storage failure or unprocessed updates. After a polling gap of 24h or more, suspend old subscriptions until renewed because stop commands may have expired. Surface delivery health in aggregate.

**Alternatives.** Webhooks require an always-available endpoint. SMS adds per-message charges. A public broadcast channel cannot apply private cost profiles or thresholds.

**Consequence and revisit.** The pilot promises checks twice daily. It depends on owner access to free private storage and confirmed routes. Test the handoff and suppression on fixtures, then validate delivery in a consenting pilot chat before enabling farmer alerts.
