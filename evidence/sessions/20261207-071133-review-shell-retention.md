Offline replays reproduced three migration paths that leave lazy chunks unavailable to open tabs before the 48-hour deadline. The existing CI suite passed with one skip, and the capture workflow check passed.

Full review comments:

- [P2] Keep legacy shell recovery retryable after download failures — ~/Desktop/mandi-pulse-worktrees/shellret/scripts/ci/releases.py:940-946
  If GitHub fails a single ZIP download during migration, assembly logs the failure but publishes `recentShells` without the legacy pair. The next deployment skips recovery because the list now exists. In the offline incident fixture, a one-time download failure followed by a successful data-only deployment still leaves `About-CIJIJVyd.js` missing for open tabs. Keep failed recovery eligible for retry until the original deadline, without serving unverified bytes. [AGENTS.md:51–52](AGENTS.md#L51-L52)

- [P2] Include reused ZIPs when recovering the first bridge rollout — ~/Desktop/mandi-pulse-worktrees/shellret/scripts/ci/releases.py:885-890
  If the first bridge attempt uploads both ZIPs but never reaches Pages, a rerun can reuse those content-addressed ZIPs while writing a new `trackedSince`. Filtering by the successful attempt’s start time then excludes both valid archives. In the offline incident fixture, dating the two ZIPs before `trackedSince` leaves legacy chunks missing throughout the recovery window. Use verified record links where available and account for earlier upload attempts when identifying an unlinked pair. [AGENTS.md:51–52](AGENTS.md#L51-L52)

- [P2] Recover legacy chunks when the first record has no predecessor — ~/Desktop/mandi-pulse-worktrees/shellret/scripts/ci/releases.py:933-939
  If the fix is deployed directly over the first old-format bridge rollout, that record can have `legacyAt` but neither `previousShell` nor `recentShells`. Recovery is skipped, and the next shell deployment removes legacy chunks that were still being served. This reproduces by using the first record from `old_format_incident` as the live origin. Trigger discovery from `legacyAt` independently of `previousShell` so the verified legacy pair survives the rollout. [AGENTS.md:52](AGENTS.md#L52)
