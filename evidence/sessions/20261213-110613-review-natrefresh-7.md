# Codex review · national refresh round 7

`codex review --base 71de889` · gpt-6.2-sol · high · 13 Dec 2026 · fix/national-refresh at e3cf415

All 469 existing web tests passed, but two additional offline-fixture tests reproduced failures: a saved crop is rejected after a download error, and a failed reconnect can silently switch pagination to an older release.

Full review comments:

- [P2] Restore the saved crop when the latest download fails — web/src/components/GrossPrices.tsx:89-92
  Save Tur from the predecessor release, then open the successor’s Madhya Pradesh crop list with its Tur shard returning 503. Selecting Tur now shows a generic error because `fromCache` rejects the validated predecessor copy. Keep release matching strict for page-selector navigation, but let a failed crop selection reopen the last saved crop with its original dates and a Retry notice, as required by the [last-good rule](AGENTS.md#L44).

- [P2] Keep the selected page’s release through a failed reconnect — web/src/components/GrossPrices.tsx:125-125
  With predecessor Tur page 1 and successor page 2 saved, select page 1 from the successor’s selector while offline. It correctly shows that the page was not saved. But if reconnect verifies the pointer while page 1 returns 503, the selector disappears; going offline again silently opens the predecessor’s page 1. Keep the selector and its release until a replacement page loads so [offline results retain their original release and dates](web/AGENTS.md#L32).

