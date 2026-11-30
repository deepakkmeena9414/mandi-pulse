All 218 offline tests passed, but targeted replays exposed a publication regression and two cases where the published release does not honor configured crop coverage.

Full review comments:

- [P2] Keep expired archive receipts off the publication path — ~/Desktop/mandi-pulse/pipeline/archive.py:99-101
  `Archive.receipts()` parses every dated receipt before the publisher applies the 30-day window. In a long-lived local archive, an unreadable receipt can therefore block fresh prices indefinitely. I reproduced this by publishing `punjab-markets.json`, corrupting its receipt, then replaying a complete capture dated 30 days later: `main` published it, but this patch kept the old release and reported `archive_or_publish_failed`. Use the persisted report shard for older evidence and keep routine publication independent of expired receipts.

- [P2] Honor crop exclusions in the legacy example comparison — ~/Desktop/mandi-pulse/pipeline/publish.py:123-126
  With `punjab-markets.json`, exclude `radish` for both Tanda Urmur and Kalanaur. The publisher correctly leaves Hoshiarpur with no covered radish markets, but `Today.tsx` uses that empty set to activate its legacy example and ranks both excluded mandis using their retained Grade A quotes. Gate the example on an explicit legacy-fixture signal rather than empty coverage so farmers can still see the quotes without the example overriding the configured comparison scope ([AGENTS.md:37](AGENTS.md#L37)).

- [P3] Stop republishing reports for retired crops and states — ~/Desktop/mandi-pulse/pipeline/reporting.py:42-45
  Publishing `punjab-markets.json`, disabling `radish`, and publishing the next day removes radish from the catalogue and quotes, but the new public `market-crop-reports.json` still lists both radish markets. `shard()` republishes restored entries indefinitely even when the pair is no longer enabled, contrary to the documented retirement behavior ([pipeline/README.md:26](pipeline/README.md#L26)). Filter the public report shard to enabled pairs; keep retired evidence separately if reactivation needs it.
