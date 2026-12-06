# Mumbai capture proxy

GitHub-hosted capture sends only national mandi data requests through this Lambda. The Function URL accepts SigV4 requests from the GitHub role. The role is scoped to the exact `main` OIDC subject for `deepakkmeena9414/mandi-pulse` and the `sts.amazonaws.com` audience. The subject includes the immutable owner and repository IDs. [ADR 0009](../../docs/adr/0009-aws-capture-proxy.md) · [GitHub OIDC reference](https://docs.github.com/en/actions/reference/security/oidc#immutable-subject-claims)

The function accepts a signed, bodyless GET with `format=json`, `offset`, `limit` (1–1,000) and the path's date filter (DD/MM/YYYY), each supplied once.

| Source | Path | Date filter |
|---|---|---|
| Daily | `/resource/9ef84268-d588-465a-a308-a864a43d0070` | `filters[arrival_date.keyword]` |
| Historical | `/resource/35985678-0d79-46b4-9ed6-6f13308a1d24` | `filters[Arrival_Date]` |

The proxy adds the key supplied in the `x-datagov-key` header to the fixed HTTPS upstream query. It rejects redirects and credential echoes. An upstream 429 keeps its status and a valid `Retry-After` even if the body is incomplete. The proxy forwards decimal seconds as received and normalises IMF-fixdate, RFC 850 and asctime dates to IMF-fixdate. The upstream deadline is 45 seconds, the Lambda timeout is 60 seconds and the caller deadline is 70 seconds. Address fallback and socket reads share the upstream deadline. The buffered Function URL reads pages in chunks of at most 64 KiB with a 4,400,000-byte raw cap to keep the base64 envelope under 6 MB. [ADR 0010](../../docs/adr/0010-two-feed-capture-and-schedule.md#dispatcher-failure-and-cost-boundaries) · [Lambda response modes](https://docs.aws.amazon.com/lambda/latest/dg/configuration-response-streaming.html)

## Deploy

Use AWS CLI v2 with an authenticated deployment role in the target AWS account, Python 3, and an authenticated `gh` session with write access to Actions variables. The deployer needs `lambda:GetAccountSettings`. On each deploy the script reads Mumbai's `UnreservedConcurrentExecutions` and reserves two only if at least 102 are available, leaving 100 unreserved. Below 102 it prints a note and passes zero, the template default, which omits the reservation. On a low-quota account with an account-wide limit of 10, that shared limit already caps parallel invocations. [AWS reserved concurrency](https://docs.aws.amazon.com/lambda/latest/api/API_PutFunctionConcurrency.html)

```sh
bash infra/aws/deploy.sh

repo=deepakkmeena9414/mandi-pulse
stack_output() {
  aws cloudformation describe-stacks --region ap-south-1 --stack-name mandi-pulse-capture-proxy \
    --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue | [0]" --output text
}
role_arn="$(stack_output GitHubCaptureRoleArn)"
proxy_url="$(stack_output CaptureProxyUrl)"
gh variable set AWS_CAPTURE_ROLE_ARN --repo "$repo" --body "$role_arn"
gh variable set CAPTURE_PROXY_URL --repo "$repo" --body "$proxy_url"
```

The quota check uses the current unreserved pool, which excludes existing reservations. If the pool is below 102 on a redeploy, the stack update removes any previous reservation for the proxy.

Set `DATA_GOV_IN_API_KEY` as an Actions repository secret if it is missing. Keep it out of repository variables and AWS configuration. The pinned action obtains session credentials for the live collection step. Archive recovery uses the archived receipt and skips the role assumption. [Owner setup](../../docs/operations.md#owner-setup)

The script inlines the handler under `Code.ZipFile` and prints `CaptureProxyUrl` and `GitHubCaptureRoleArn`. The stack creates an OIDC provider if the account lacks one. The script reuses an existing provider and checks that it supports the `sts.amazonaws.com` audience. Updates preserve the provider ownership selected at stack creation. The deployer needs permission to discover the account's OIDC provider on first install and to manage the stack resources. Render offline with `bash infra/aws/deploy.sh --render`. After a failed first deployment, check the CloudFormation stack events. If the stack is in `ROLLBACK_COMPLETE`, delete it after addressing the cause, then rerun deployment.

## Verify after merging to main

```sh
repo=deepakkmeena9414/mandi-pulse
proxy_url="$(gh variable get CAPTURE_PROXY_URL --repo "$repo" --json value --jq .value)"
test "$(curl -sS -o /dev/null -w '%{http_code}' "${proxy_url%/}/resource/9ef84268-d588-465a-a308-a864a43d0070")" = 403
run_id="$(gh api --method POST "repos/$repo/actions/workflows/capture.yml/dispatches" \
  -H 'X-GitHub-Api-Version: 2026-03-10' -f ref=main -F return_run_details=true --jq .workflow_run_id)"
gh run watch "$run_id" --repo "$repo" --exit-status
aws logs tail /aws/lambda/mandi-pulse-capture-proxy --region ap-south-1 --since 30m
```

In the capture job, verify the AWS role step and the live collection step both succeeded. The Lambda log should show HTTP 200 for each upstream page. After **Deploy Pages** succeeds, read the public health and manifest and confirm the expected IST arrival date, a live fetch timestamp from the new run and a matching release ID. If health records `same_day_thinner_capture`, a fuller release for the date can remain active. Confirm both scheduled slots with the Mac offline before removing its runner. [Public health](https://deepakkmeena9414.github.io/mandi-pulse/data/v1/health.json) · [Public manifest](https://deepakkmeena9414.github.io/mandi-pulse/data/v1/latest.json) · [Mac runner removal](../../docs/operations.md#retire-the-mac-runner)

```sh
pages=https://deepakkmeena9414.github.io/mandi-pulse/data/v1
curl -fsS "$pages/health.json" | jq '{status, reason, targetDate, attemptedAt, lastComplete}'
curl -fsS "$pages/latest.json" | jq '{releaseId, arrivalDate, fetchedAt, captureKind}'
```

## Costs

Lambda's Always Free allowance covers the expected 20 invocations per day within the account's available monthly allowance of 1 million requests and 400,000 GB-seconds. A 31-day month is about 620 requests and at most 4,650 GB-seconds at 128 MiB and 60 seconds per request. The function runs on demand, and any reserved concurrency has no capacity charge. The stack uses inline code and Lambda-managed egress, so it needs no VM, S3 bucket, API Gateway, NAT gateway or static IP. [Lambda pricing](https://aws.amazon.com/lambda/pricing/) · [Reserved concurrency](https://docs.aws.amazon.com/lambda/latest/dg/configuration-concurrency.html)

CloudWatch Logs and outbound transfer have separate account-wide allowances. At 620 invocations, responses at the raw cap would send under 3 GB per month. Logs retain 14 days and record status, duration and bytes. Expected incremental cost is ₹0 within the account's available allowances. For ongoing operation, check the account plan. AWS's introductory Free account plan expires after six months or when the credits run out. Always Free allowances apply on the Paid plan and usage beyond shared allowances can incur charges. [CloudWatch pricing](https://aws.amazon.com/cloudwatch/pricing/) · [Data transfer pricing](https://aws.amazon.com/ec2/pricing/on-demand/#Data_Transfer) · [AWS account plans](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html)

## Teardown

Disable the capture workflow before removing its proxy. If the stack created the OIDC provider, confirm other roles do not depend on it before deleting the stack. The template manages the function, URL, logs, roles and any provider it created. A reused provider stays in the account.

```sh
repo=deepakkmeena9414/mandi-pulse
gh workflow disable capture.yml --repo "$repo"
aws cloudformation delete-stack --region ap-south-1 --stack-name mandi-pulse-capture-proxy
aws cloudformation wait stack-delete-complete --region ap-south-1 --stack-name mandi-pulse-capture-proxy
gh variable delete AWS_CAPTURE_ROLE_ARN --repo "$repo"
gh variable delete CAPTURE_PROXY_URL --repo "$repo"
```
