# Mumbai IST dispatcher

MP-37 adds a separate CloudFormation stack in `ap-south-1`. EventBridge Scheduler uses the `mandi-pulse-dispatcher` group and the `Asia/Kolkata` time zone with flexible delivery turned off. Capture runs at 06:15, 15:15 and 21:15 IST. The watchdog runs at 01:25, 04:25, 07:25, 10:25, 13:25, 16:25, 19:25 and 22:25 IST. GitHub cron continues as fallback. [ADR 0010](../../../docs/adr/0010-two-feed-capture-and-schedule.md#dispatcher-failure-and-cost-boundaries)

The dispatcher uses GitHub REST API version `2026-03-10` for dispatches to `deepakkmeena9414/mandi-pulse` at `main`. The API acknowledges acceptance with HTTP 200 and a workflow run ID by default. The dispatcher also accepts HTTP 204 without a run ID. Check the Actions run for queueing, job completion and publication. If acceptance is uncertain after a POST, inspect Actions for a possible duplicate before running the workflow again. [GitHub workflow dispatch API](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event)

## Deploy and activate

Use AWS CLI v2, Python 3 and a signed-in operator with deployment and direct Lambda invocation rights in the target account. Run these commands from the repository root.

1. Render offline and deploy with all four schedules disabled. Use the rendered JSON directly with CloudFormation if deploying without the wrapper. The stack, function and schedule group use the same name.

   ```sh
   bash infra/aws/dispatcher/deploy.sh --render
   bash infra/aws/dispatcher/deploy.sh --deploy
   ```

2. The repository owner creates a fine-grained personal access token limited to **`mandi-pulse` only**, with **Actions read and write** and **Metadata read**. Use a 30-day expiration and put a rotation reminder a week before expiry. In the signed-in AWS console, open Systems Manager Parameter Store in Mumbai and create **`/mandi-pulse/dispatcher/github-token`** as a **Standard** tier **SecureString** with the default AWS-managed key **`alias/aws/ssm`**. Enter the value only in the console's value field. Keep it out of command arguments, shell history, terminal output, chat and evidence. [GitHub fine-grained token setup](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens#creating-a-fine-grained-personal-access-token) · [SSM SecureString](https://docs.aws.amazon.com/systems-manager/latest/userguide/secure-string-parameter-kms-encryption.html)
3. From the signed-in AWS CLI, manually invoke each dispatcher target while the schedules are disabled.

   ```sh
   bash infra/aws/dispatcher/deploy.sh --test capture
   bash infra/aws/dispatcher/deploy.sh --test watchdog
   aws logs tail /aws/lambda/mandi-pulse-dispatcher --region ap-south-1 \
     --log-stream-names dispatch --since 30m
   ```

   Confirm `success` for each invocation and confirm the corresponding **Capture mandi data** and **Watch published data freshness** runs exist on `main`. Match the run ID when available and check the eventual job outcomes. If the invocation also reports `log_error: log_write_failed`, verify the run in Actions and resolve the logging failure before enabling schedules. Use the returned run ID to locate an accepted run. A `possible_duplicate` result needs a run lookup before repeating the test, including when logging fails. Manual invocations use the current UTC instant unless a UTC slot is passed explicitly. When a slot marker is configured, pass the actual recent scheduled UTC instant as the third argument, formatted `YYYY-MM-DDTHH:MM:SSZ`. Test within ten minutes of an applicable slot.
4. After the MP-47 and MP-48 cutover gates and both manual tests pass, enable the schedules. This first checks the exact parameter name and type using `GetParameter` without decryption or value output. A failed check requests a disabled state for all schedules and exits unsuccessfully. If the AWS update or rollback cannot be confirmed, inspect CloudFormation and verify all four states in Scheduler before proceeding.

   ```sh
   bash infra/aws/dispatcher/deploy.sh --enable
   ```

   Verify the next scheduled invocation of each target and record the slot, acceptance/run ID and eventual job outcome. Use the Lambda `Errors`, `Throttles` and `AsyncEventsDropped` metrics and Scheduler target errors and dropped invocations for an independent AWS-side check. Review the dispatch stream and correlate it with Actions and Pages to distinguish a missed trigger from a delayed job or capture failure. A terminal error raises a Lambda error. MP-48 owns automated clock incidents and watches for missing primary delivery even if fallback keeps prices fresh. Keep owner monitoring independent of the dispatch token.
5. Rotate before expiry. The owner creates a replacement with the same repository access and expiry policy, overwrites the same SecureString in the console, repeats both signed-in tests and then revokes the old token. The dispatcher reads the current value per invocation. After suspected disclosure, disable the schedules and revoke the exposed token immediately, then replace it and repeat activation checks.
6. Disable the Mumbai schedules to return to GitHub cron alone. Check Actions for jobs already queued before disabling.

   ```sh
   bash infra/aws/dispatcher/deploy.sh --disable
   ```

   For teardown, `--delete` disables the schedules, deletes the stack and waits for deletion. The owner separately revokes the token and deletes the manually created Parameter Store entry if retiring the dispatcher.

## Workflow slot marker

With both marker parameters empty, each POST sends only `{"ref":"main"}`. **MP-47** must add the optional string input `scheduled_slot_ist` under `workflow_dispatch.inputs` in `.github/workflows/capture.yml` alongside the existing manual inputs, and add a top-level `run-name` that includes `${{ inputs.scheduled_slot_ist }}`. **MP-48** must add both the same optional string input and a top-level `run-name` that includes it in `.github/workflows/freshness-watchdog.yml`.

```yaml
run-name: Capture mandi data ${{ inputs.scheduled_slot_ist }}
on:
  workflow_dispatch:
    inputs:
      scheduled_slot_ist:
        description: Original dispatcher slot in IST with a +05:30 offset
        required: false
        type: string
```

The watchdog uses the same pattern with `run-name: Watch published data freshness ${{ inputs.scheduled_slot_ist }}`. GitHub exposes the slot key in the run's display title while it is queued. The watchdog lists workflow runs and matches the slot key to distinguish an accepted, queued run from a slot that was never dispatched.

The value is RFC 3339 at second precision, such as `2026-12-06T15:15:00+05:30`. An omitted value denotes normal fallback or manual resolution. MP-47 validates the intended slot and uses it for deduplication and missed-slot repair. Slot time describes trigger intent. Determine the daily arrival date using the execution day's IST clock. A marker sent before its workflow declaration reaches `main` produces terminal HTTP 422. [Slot and calendar contract](../../../docs/adr/0010-two-feed-capture-and-schedule.md#which-date-and-which-clock)

Set `CaptureSlotInput=scheduled_slot_ist` or `WatchdogSlotInput=scheduled_slot_ist` only after the corresponding workflow has both the input and the `run-name` on `main`. Redeploy disabled with `--deploy --capture-slot-marker`, `--deploy --watchdog-slot-marker` or both flags, then repeat signed-in verification and enable.

## Delivery bounds and IAM

Scheduler and Lambda asynchronous invocation both have an event age of 600 seconds and zero configured retries. The handler also enforces 600 seconds from the original slot, including queue time, and a five-second future clock tolerance. The Lambda timeout is 30 seconds. The deadline covers the connection, POST and full response read across attempts and reserves five seconds for logging and return. The handler allows two jittered retries for a pre-POST transport failure, a GitHub 5xx or throttling. It uses the primary reset time only when the primary quota is zero. Secondary throttling without a retry hint requires at least 60 seconds, which exceeds the invocation budget. The function attempts to write one sanitized record to the precreated `dispatch` stream. When a log write fails, an accepted or ambiguous dispatch still returns its outcome and any run ID with `log_error` set separately.

| Role | Trust and allowed actions |
|---|---|
| Scheduler | `sts:AssumeRole` by `scheduler.amazonaws.com` with `aws:SourceAccount = AWS::AccountId` and `aws:SourceArn = DispatcherScheduleGroup.Arn`. `lambda:InvokeFunction` on `Dispatcher.Arn` only. |
| Dispatcher | `sts:AssumeRole` by `lambda.amazonaws.com`. `ssm:GetParameter` on `arn:${AWS::Partition}:ssm:${AWS::Region}:${AWS::AccountId}:parameter/mandi-pulse/dispatcher/github-token`. Uses `WithDecryption=true` with the AWS-managed SSM key. `logs:PutLogEvents` on `arn:${AWS::Partition}:logs:${AWS::Region}:${AWS::AccountId}:log-group:/aws/lambda/mandi-pulse-dispatcher:log-stream:dispatch` in the deployed stack. |

## Cost and offline checks

Three capture plus eight watchdog dispatches per day give **341 Scheduler invocations and 341 Lambda requests in a 31-day month**. At 128 MiB and the full 30-second timeout, Lambda uses at most `341 × 0.125 × 30 = 1,278.75 GB-s` for those invocations. Compare with the monthly Always Free allowances of 14 million Scheduler invocations, 1 million Lambda requests and 400,000 Lambda GB-s. One Standard SSM parameter and 341 decrypting reads at standard throughput fit the no-charge Standard tier. At one record per invocation and a 1 KiB budget per record, log ingestion is under 0.4 MiB per month. Fourteen-day retention keeps stored logs well below CloudWatch's monthly 5 GB ingestion and 5 GB archive allowances. Allowances are shared with other account workloads. The stack uses on-demand Lambda, the AWS-managed SSM key and built-in metrics with no paid alerting, advanced parameters, customer-managed key or provisioned concurrency. [Scheduler pricing](https://aws.amazon.com/eventbridge/pricing/) · [Lambda pricing](https://aws.amazon.com/lambda/pricing/) · [Systems Manager pricing](https://aws.amazon.com/systems-manager/pricing/) · [CloudWatch pricing](https://aws.amazon.com/cloudwatch/pricing/)

`python3 -m unittest discover -s pipeline/tests` discovers `test_dispatcher.py`. The tests block network sockets, use fake service responses and AWS CLI fixtures, and check the rendered template, retry behavior, activation gating and log redaction.
