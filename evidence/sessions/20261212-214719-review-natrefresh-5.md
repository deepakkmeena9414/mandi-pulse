# Codex review · national refresh round 5

`codex review --base d4c204f` · gpt-6.2-sol · high · 12 Dec 2026 · fix/national-refresh at c5a32a6

All 462 existing web tests passed, but four additional offline fixtures passed on the base and failed on the patch. The regressions block access to available reported prices and can show the wrong release or capture date.

Full review comments:

- [P2] Keep fallback crop links usable during a partial refresh — web/src/components/GrossPrices.tsx:104-106
  When the successor's `gross/mp/index.json` returns 503, the Madhya Pradesh picker still offers Tur from the predecessor index. Selecting Tur before ever opening it retries only the broken successor index and shows an error, even though the predecessor's Tur shard is still available. Let crop links from the fallback picker use that state's dated predecessor without replacing the successor catalogue shown by Back ([AGENTS.md:44](AGENTS.md#L44)).

- [P2] Reopen the saved first page from the offline page selector — web/src/components/GrossPrices.tsx:79-86
  Open Tur page 1 from the crop picker and page 2 from the page selector, then cold-open page 2 offline and switch back to page 1. The selector requests `/001`, but the initial visit saved page 1 under `first`. With no current entry, the app says there are no saved prices even though both pages were downloaded. Resolve the explicit first-page ID against the matching validated saved page ([web/AGENTS.md:32](web/AGENTS.md#L32)).

- [P3] Allow a later release check after a failed Retry — web/src/components/GrossPrices.tsx:95-101
  If the successor's Madhya Pradesh index fails and `latest.json` returns 503 during Retry, `checkedAttempt` still consumes the check. If the pointer then comes back serving a rollback, pressing Back shows the superseded successor catalogue without checking the pointer or offering Retry. Allow a bounded recheck after a failed pointer request while preserving request reuse after a successful one ([AGENTS.md:51](AGENTS.md#L51)).

- [P3] Don't date the offline directory from the comparison release — web/src/components/GrossPrices.tsx:75-79
  With a saved comparison on the predecessor, open and save Tur from the successor, return to the crop picker, then go offline. The picker lists the successor's saved Tur entry, but its header shows the predecessor comparison's capture and feed status because the directory result falls back to the `entry` prop. Omit the shared coverage header for the saved directory or show dates tied to the saved results themselves ([web/AGENTS.md:32](web/AGENTS.md#L32)).

