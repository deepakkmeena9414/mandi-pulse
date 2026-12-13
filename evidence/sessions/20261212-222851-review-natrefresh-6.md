# Codex review · national refresh round 6

`codex review --base c5a32a6` · gpt-6.2-sol · high · 12 Dec 2026 · fix/national-refresh at 71de889

All 466 existing web tests passed. Three additional offline-fixture cases passed on the base and failed on the patch, reproducing the retired-shard error, cross-release pagination, and repeated pointer checks.

Full review comments:

- [P2] Retry the current release when a fallback crop shard is retired — web/src/components/GrossPrices.tsx:100-102
  If the successor’s Madhya Pradesh index briefly returns 503, the picker shows Tur from the predecessor. If that Tur shard then returns 404 after the successor recovers, selecting Tur shows an error even though the successor can serve it. The fallback branch bypasses the retired-shard handler; let the dated fallback load first, but retry against the latest release on 404 as required by [ADR 0011](docs/adr/0011-nationwide-registry-and-bundle.md#L51).

- [P2] Keep offline page changes within the displayed release — web/src/lib/v2-details.ts:108-109
  Save Tur’s single-page predecessor under `first` and only page 2 of the two-page successor. Offline, selecting page 1 from the successor silently opens the predecessor because both use `001`; the page selector then disappears. Match the saved `first` entry to the release whose selector the farmer used, and report the page as unavailable if that release’s copy was not saved ([web/AGENTS.md:32](web/AGENTS.md#L32)).

- [P3] Bound automatic pointer checks after a failed Retry — web/src/components/GrossPrices.tsx:108-112
  When `latest.json` keeps returning 503 after Retry, pressing Back and then reopening Madhya Pradesh each fetch the pointer and health again before using data from the known release. Because only success consumes the attempt, every later navigation can wait on the same outage. Allow one automatic follow-up, then wait for explicit Retry or reconnect, consistent with the [national loading plan](docs/03-nationwide-plan.md#L67).

