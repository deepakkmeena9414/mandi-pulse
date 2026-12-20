# Codex review 2 · national refresh known-issues fix (gpt-6.3-astra, high)

All 173 existing NationalFlow and v2 reader tests passed, but additional offline fixture checks reproduced a redundant state download that can block district selection and a valid coverage removal incorrectly reported as a failed refresh. The saved-release labels and unredacted evidence also need attention.

Full review comments:

- [P2] Reuse the validated state shard when reconnecting — web/src/components/NationalFlow.tsx:275-276
  The shared reconnect promise discards everything except `entry`, so `chooseState()` opens a fresh picker and downloads the successor state shard again. I reproduced this with `refreshRace({ reconnect: true })`: choose Madhya Pradesh, delay the successor Soybean quote, then make `states/mp.json` return 503 after its first successful download. The comparison validates successfully, but the district picker shows an error instead of the already-validated districts. Pass the matching state and district through to `pickState()` to avoid this additional network dependency and 3G cost ([AGENTS.md:52](AGENTS.md#L52)).

- [P2] Distinguish removed gross coverage from failed page downloads — web/src/components/GrossPrices.tsx:237-239
  Setting `scopedPage: true` for every saved-directory selection makes a valid removal of coverage look like a download failure. I reproduced this by opening saved Tur from the offline directory and reconnecting to a valid successor with `mp.hasGross: false`. The `pageScope && !part` branch restores the old prices and reports that the update failed indefinitely, even after Retry. Main shows the successor's no-reports message. Preserve release isolation for offline pages, but distinguish authoritative absence from a failed request when refreshing a directory selection ([AGENTS.md:44](AGENTS.md#L44)).

- [P3] Give saved releases distinguishable crop labels — web/src/components/GrossPrices.tsx:233-235
  Different releases can share a capture timestamp, particularly when rebuilding from the same captures. Using the issue 3 fixture with `promote({})` instead of advancing the capture clock produces two identical Tur buttons, despite one opening page 002 and the other page 001 from different releases. Neither visual users nor TalkBack users can distinguish them. Include a localized distinguishing detail, such as the saved page number or verification time, when capture labels collide ([AGENTS.md:52](AGENTS.md#L52)).

- [P3] Redact local account paths from the session evidence — evidence/sessions/20261220-140650-fix-natrefresh-known-issues.jsonl:40-41
  The new JSONL evidence contains the developer's unredacted home-directory name and full local checkout paths in file-change events, build warnings and test output. These paths are absent from the other committed session logs. Normalize them to repository-relative paths or `~` before publishing the evidence, consistent with the repository's private-log rule ([AGENTS.md:41](AGENTS.md#L41)).

