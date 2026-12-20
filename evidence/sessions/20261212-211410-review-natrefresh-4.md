# Codex review · national refresh round 4

`codex review --base d817971` · gpt-6.2-sol · high · 12 Dec 2026 · branch fix/national-refresh at d4c204f

All 458 existing web tests passed, but additional offline fixtures reproduced an inaccessible saved price page, a stale directory after partial refresh, blocked state selection, and extra requests after a successful retry.

Full review comments:

- [P2] Prefer saved crop entries when browsing offline — web/src/components/GrossPrices.tsx:73-79
  Open only page 2 of Madhya Pradesh Tur, return to the crop list, then go offline and select Tur again. The in-memory index now takes precedence over `listSavedGross()`, so the picker drops the saved page ID, requests page 1, and reports that no saved prices exist. Prefer the validated offline directory when it has entries for the state so the picker can reopen the page the farmer actually saved ([web/AGENTS.md:32](web/AGENTS.md#L32)).

- [P2] Keep a failed index fallback local to its route — web/src/components/GrossPrices.tsx:68-70
  When the successor catalogue validates but its Madhya Pradesh gross index returns 503, `fromCache()` replaces the shared `latest` entry with the predecessor. Pressing Back then shows the old state directory instead of the validated successor catalogue. If `latest.json` also returns 503 on Retry, the app can reread the predecessor index and drop the Retry notice without recovering. Keep the dated fallback local to the failed route and retain the validated successor for other routes ([AGENTS.md:44](AGENTS.md#L44)).

- [P2] Skip canceled area checks when choosing a saved state — web/src/components/NationalFlow.tsx:315-320
  From saved Ujjain, open Change area with `latest.json` delayed, press Back to saved, go offline, and reopen Change area. Selecting Madhya Pradesh now waits for the canceled request even though its validated district list is already available. Only await a check that belongs to the current area change and use the saved list immediately when offline ([AGENTS.md:44–45](AGENTS.md#L44-L45)).

- [P2] Recheck the release only once per reported-price retry — web/src/components/GrossPrices.tsx:141-144
  After Retry successfully restores the Madhya Pradesh crop list, selecting Tur still fetches `latest.json`, stable health, and the catalogue before loading the crop. The new Retry button leaves `attempt` truthy for every subsequent navigation, adding three requests even though the release was just validated. Consume the retry trigger once so later navigation stays within the [gross-price request budget](docs/adr/0011-nationwide-registry-and-bundle.md#L61) ([AGENTS.md:45](AGENTS.md#L45)).

