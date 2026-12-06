Fixed the capture proxy’s deploy blocker for the Mumbai account with a concurrency limit of 10.

| Area | Result |
|---|---|
| CloudFormation | Defaults to `0` and omits the reservation. A positive value sets reserved concurrency. |
| Deploy script | Passes `2` at 102 or more unreserved executions. Below 102, it prints a note and passes `0`. |
| README and ADR 0009 | Document the shared limit of 10 and how Lambda’s Always Free allowance covers the expected 20 invocations per day. |
| Offline verification | All 78 pipeline tests and 33 release/ops tests passed, including stubbed quotas of 10, 101, and 102 and CloudFormation lint. The capture workflow check passed. |

AWS calls, Git commands, and ledger edits were all avoided.