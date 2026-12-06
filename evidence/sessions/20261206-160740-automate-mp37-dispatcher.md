Implemented **MP-37** as a separate Mumbai CloudFormation stack. All four schedules default to disabled. Capture is scheduled for 06:15, 15:15 and 21:15 IST, and the watchdog is scheduled every three hours at minute 25. GitHub cron remains the fallback. The Lambda rejects slots aged ten minutes or more and owns the two permitted dispatch retries. [Dispatcher template](~/Desktop/mandi-pulse-worktrees/mp37/infra/aws/dispatcher/dispatcher.json)

Dispatches omit `inputs` by default. MP-47 can enable the capture marker after declaring the optional string input `scheduled_slot_ist` on `main`. MP-48 owns the equivalent watchdog declaration. Each target opts in independently. [Workflow input contract](~/Desktop/mandi-pulse-worktrees/mp37/infra/aws/dispatcher/README.md#workflow-slot-marker)

### Failure handling

| Case | Handler outcome | Offline test |
|---|---|---|
| SecureString missing | `missing_parameter`, stops before GitHub | `test_missing_parameter` |
| Expired or revoked credential, HTTP 401 | `http_401`, terminal | `test_401_expired_or_revoked_token` |
| Permission denied, HTTP 403 | `http_403_permission`, terminal | `test_403_permission_even_with_unrelated_reset` |
| Rate-limited HTTP 403 or 429 | Honours `Retry-After` or reset within the remaining budget | `test_403_rate_limit_waits_for_reset`, `test_429_waits_for_reset_when_retry_after_is_missing`, `test_429_honours_retry_after_http_date_with_broken_body` |
| Throttle delay exceeds budget | Ends the attempt without retrying early | `test_throttle_beyond_retry_bound_is_not_retried_early` |
| GitHub 5xx or connection failure before POST | Retries with jitter and accepts a subsequent success | `test_5xx_then_success`, `test_connection_failure_then_success` |
| Retry exhaustion | `http_5xx_retry_exhausted` after three attempts | `test_retry_exhaustion_after_three_attempts` |
| Lost response after POST or truncated success | `possible_duplicate`, no repeat POST | `test_connection_lost_after_post_is_possible_duplicate`, `test_truncated_success_is_possible_duplicate` |
| HTTP 422 | `invalid_workflow_configuration`, terminal | `test_422_is_invalid_workflow_configuration_and_is_never_retried` |
| Unknown target or stale slot | Rejects before SSM or GitHub | `test_unknown_target_is_rejected_without_logging_its_value`, `test_stale_slot_stops_before_ssm_or_github` |
| Caller supplies a ref, URL, repository or extra inputs | Uses the pinned destination and omits caller inputs | `test_default_dispatch_ignores_caller_overrides_and_omits_inputs` |

### Exact IAM grants

All statements have `Effect: Allow`. The roles use exact resources.

| Role | Trust statement | Permission statements |
|---|---|---|
| Scheduler | `sts:AssumeRole` for `scheduler.amazonaws.com`, with `StringEquals aws:SourceAccount = Ref AWS::AccountId` and `ArnEquals aws:SourceArn = GetAtt DispatcherScheduleGroup.Arn` | `lambda:InvokeFunction` on `GetAtt Dispatcher.Arn` |
| Dispatcher | `sts:AssumeRole` for `lambda.amazonaws.com` | `ssm:GetParameter` on `arn:${AWS::Partition}:ssm:${AWS::Region}:${AWS::AccountId}:parameter/mandi-pulse/dispatcher/github-token` and `logs:PutLogEvents` on `arn:${AWS::Partition}:logs:${AWS::Region}:${AWS::AccountId}:log-group:/aws/lambda/mandi-pulse-dispatcher:log-stream:dispatch` |

The dispatcher requests `WithDecryption=true` using the AWS-managed SSM key. The precreated log stream allows an exact write grant, and the log group retains records for 14 days.

### Operator sequence

1. **Deploy disabled.** Run `bash infra/aws/dispatcher/deploy.sh --deploy`.
2. **Store the credential.** The owner creates `/mandi-pulse/dispatcher/github-token` in the Mumbai AWS console as a Standard SecureString using `alias/aws/ssm`. Use a 30-day fine-grained token scoped to `mandi-pulse` only, with Actions read and write and Metadata read. Enter the value only in the console.
3. **Test both targets.** Run the script with `--test capture` and `--test watchdog` from a signed-in AWS CLI. Confirm both runs exist on `main` and check their eventual outcomes.
4. **Enable.** Run `--enable` after the cutover gates pass. The script checks the exact SecureString first and requests disabled schedules if that check fails.
5. **Rotate before expiry.** Replace the value in the console, repeat both tests, then revoke the old token.
6. **Disable or delete.** Run `--disable` to return to GitHub cron alone. `--delete` disables the schedules before removing the stack. [Activation and cost notes](~/Desktop/mandi-pulse-worktrees/mp37/infra/aws/dispatcher/README.md)

**Verification.** `python3 -m unittest discover -s pipeline/tests` passed all 116 tests, including 38 dispatcher tests. The operations suite passed 32 tests and skipped its optional CloudFormation lint check because `cfn-lint` was unavailable. The Ruby workflow check and both offline template renders passed. AWS deployment, live IAM and log delivery, Scheduler timing, and GitHub run acceptance remain unverified. [Offline tests](~/Desktop/mandi-pulse-worktrees/mp37/pipeline/tests/test_dispatcher.py) · [Automate evidence](~/Desktop/mandi-pulse-worktrees/mp37/EVIDENCE.md:20)