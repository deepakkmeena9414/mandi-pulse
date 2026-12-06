Implemented on `feat/aws-capture-proxy`. Capture is ready to run on GitHub-hosted Ubuntu through the Mumbai Lambda. Deployment and live verification of Mumbai egress and both scheduled slots are pending.

The IAM role trusts this repository’s exact immutable `main` subject. AWS requires two permissions for new Function URLs, so `lambda:InvokeFunction` is restricted to requests through this function’s URL. Managed Python uses buffered responses. The handler reads upstream in chunks and caps the raw body at 4.4 MB to keep the encoded response below 6 MB. [GitHub OIDC](https://docs.github.com/en/actions/reference/security/oidc#immutable-subject-claims) · [AWS URL permissions](https://docs.aws.amazon.com/lambda/latest/dg/urls-auth.html) · [AWS response modes](https://docs.aws.amazon.com/lambda/latest/dg/configuration-response-streaming.html)

| item | change | test | status |
|---|---|---|---|
| Lambda proxy | Fixed resource and query allow-list, key in a signed header, bounded responses and status-only request metrics | Mocked upstream, key handling, retries, truncation and payload cap | Passed offline |
| AWS infrastructure | Python 3.13, ARM64, 128 MB, 24-second timeout, concurrency 2, 14-day logs and IAM-authenticated URL | Mumbai CloudFormation lint and stubbed deploy, provider reuse and redeploy | Ready to deploy |
| Pipeline | Stdlib SigV4 for proxy requests. An unset proxy URL keeps the direct path | Three AWS signing vectors, independently signed request fixture and mocked capture. 77 pipeline tests passed | Passed offline |
| Capture and alerts | Hosted Ubuntu, Python 3.12, pinned OIDC action and updated watchdog guidance | Workflow YAML and permissions check. 28 operations and release tests passed | Passed offline |
| Web and operations | Updated ADRs, backlog, cost notes, teardown and Mac runner removal | 188 web tests, lint, typecheck and build passed | Passed |

### Deploy and set repository variables

Run from the repository root using the AWS deployment credentials. A new stack needs at least 102 unreserved Lambda executions in Mumbai before it reserves two. Keep `DATA_GOV_IN_API_KEY` in GitHub Actions secrets. [Deployment runbook](~/Desktop/mandi-pulse/infra/aws/README.md)

```bash
aws lambda get-account-settings --region ap-south-1 \
  --query AccountLimit.UnreservedConcurrentExecutions --output text
bash infra/aws/deploy.sh

repo=deepakkmeena9414/mandi-pulse
stack_output() {
  aws cloudformation describe-stacks --region ap-south-1 \
    --stack-name mandi-pulse-capture-proxy \
    --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue | [0]" --output text
}
gh variable set AWS_CAPTURE_ROLE_ARN --repo "$repo" --body "$(stack_output GitHubCaptureRoleArn)"
gh variable set CAPTURE_PROXY_URL --repo "$repo" --body "$(stack_output CaptureProxyUrl)"
```

### Verify after merging to `main`

```bash
repo=deepakkmeena9414/mandi-pulse
proxy_url="$(gh variable get CAPTURE_PROXY_URL --repo "$repo" --json value --jq .value)"
test "$(curl -sS -o /dev/null -w '%{http_code}' \
  "${proxy_url%/}/resource/9ef84268-d588-465a-a308-a864a43d0070")" = 403

run_id="$(gh api --method POST "repos/$repo/actions/workflows/capture.yml/dispatches" \
  -H 'X-GitHub-Api-Version: 2026-03-10' -f ref=main -F return_run_details=true \
  --jq .workflow_run_id)"
gh run watch "$run_id" --repo "$repo" --exit-status
aws logs tail /aws/lambda/mandi-pulse-capture-proxy --region ap-south-1 --since 30m
```

After **Deploy Pages** succeeds, check the published arrival date, fetch time and release ID.

```bash
pages=https://deepakkmeena9414.github.io/mandi-pulse/data/v1
curl -fsS "$pages/health.json" | jq '{status, reason, targetDate, attemptedAt, lastComplete}'
curl -fsS "$pages/latest.json" | jq '{releaseId, arrivalDate, fetchedAt, captureKind}'
```

Retire the Mac runner after the 07:15 and 17:15 IST scheduled captures both succeed with the Mac offline. [Mac runner removal](~/Desktop/mandi-pulse/docs/operations.md:37)