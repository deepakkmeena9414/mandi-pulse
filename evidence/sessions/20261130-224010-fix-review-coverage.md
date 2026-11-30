Fixed all three PR #12 findings. All 54 pipeline tests, 7 release tests, and 161 web tests passed. Web lint, typecheck, and production build also passed. No Git commands were run.

| Finding | Fix | Test | Status |
|---|---|---|---|
| P2 · Expired archive receipts blocked publication | Read receipts only within the 30-day window and carry older reporting evidence forward from the persisted shard. | [Replay Punjab on day 30 with a corrupt original receipt](~/Desktop/mandi-pulse/pipeline/tests/test_pipeline.py:340) | Passed |
| P2 · Legacy Hoshiarpur example overrode crop exclusions | Require the explicit legacy fixture ID. Excluded mandis still show their reported prices outside the ranking. | [Exclude both radish mandis and verify their quotes remain visible without a ranking](~/Desktop/mandi-pulse/web/src/App.test.tsx:571) | Passed |
| P3 · Public shard retained retired reports | Publish reports only for enabled state/crop pairs. Archived raw captures retain the original observations for replay. | [Disable radish and Punjab in separate next-day replays](~/Desktop/mandi-pulse/pipeline/tests/test_pipeline.py:354) | Passed |