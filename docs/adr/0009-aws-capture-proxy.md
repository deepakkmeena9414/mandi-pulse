# ADR 0009 · Capture through AWS Lambda in Mumbai

**Accepted · 6 Dec 2026** · Supersedes the runtime choice in [ADR 0007](0007-india-capture-runner.md).

## Context

GitHub-hosted runners in ADR 0007 reached the internet from the US and could not connect to data.gov.in. The owner's Mac in India could reach the source, but after a long sleep GitHub invalidated its runner session with `TaskAgentSessionExpiredException: Runner session is invalid`. The launchd service failed to restart the runner. The 4–5 December jobs expired after 24 hours in the queue, and Pages served 3 December prices until a manual restart. The freshness watchdog opened issue #17. [Freshness incident](https://github.com/deepakkmeena9414/mandi-pulse/issues/17)

## Decision

Run scheduled and manually dispatched captures on GitHub-hosted Ubuntu. Route only the national resource requests to an AWS Lambda Function URL in Mumbai (`ap-south-1`). Keep collection validation, backoff, archiving and publication on the runner. Local live collection from India can still use the direct source endpoint.

Use `AWS_IAM` authentication and GitHub OIDC. The role trusts the exact immutable subject for this repository's `main` ref and the `sts.amazonaws.com` audience. New Function URLs require two IAM actions. Grant both on this function and restrict `InvokeFunction` to invocations through the URL. The workflow signs each request with temporary credentials and sends the data.gov.in key in a signed header. Lambda adds the key to the upstream query in memory. It logs only response status, duration and bytes. [GitHub OIDC reference](https://docs.github.com/en/actions/reference/security/oidc#immutable-subject-claims) · [AWS Function URL permissions](https://docs.aws.amazon.com/lambda/latest/dg/urls-auth.html)

## Consequences

The proxy uses managed Python 3.13 on ARM64 with 128 MB of memory, a 24-second timeout and 14 days of log retention. It reads upstream in bounded chunks and returns the status and body using Lambda's buffered Function URL mode. The 4.4 MB raw body cap leaves space for base64 and response metadata within the 6 MB Lambda limit. [Lambda response modes](https://docs.aws.amazon.com/lambda/latest/dg/configuration-response-streaming.html)

The template defaults to zero reserved executions. Deployment reserves two only when Mumbai has at least 102 unreserved executions. Below that threshold the function uses the shared account pool. In the target account, the account-wide limit of 10 already caps parallel invocations. [Deployment and cost notes](../../infra/aws/README.md)

Capture no longer depends on the Mac's uptime. GitHub can still delay a scheduled job, and Mumbai Lambda uses AWS-managed egress addresses. Live verification must confirm that the source accepts Mumbai egress and that both scheduled slots succeed with the Mac offline. Lambda's Always Free tier covers the expected 20 invocations per day within the account's available monthly allowance. [Deployment and cost notes](../../infra/aws/README.md)
