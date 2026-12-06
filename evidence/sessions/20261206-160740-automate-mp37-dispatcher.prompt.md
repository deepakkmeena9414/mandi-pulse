AUTOMATE stage · work package **MP-37 · IST dispatcher** (branch `feat/mp37-ist-dispatcher`).

Read first: root `AGENTS.md`, `docs/adr/0009-aws-capture-proxy.md`, `docs/adr/0010-two-feed-capture-and-schedule.md` (sections "Which date and which clock" and "Dispatcher, failure and cost boundaries"), the MP-37 row of `docs/03-nationwide-plan.md`, `infra/aws/` (the existing proxy template, `deploy.sh`, README) and `docs/operations.md`. Those documents are the contract. This prompt only scopes the PR.

## Why

GitHub's `schedule` trigger delivered 9 of 14 capture slots in a week, a median of 8 hours late. An EventBridge Scheduler in Mumbai will fire on time in `Asia/Kolkata` and ask GitHub to start the existing workflows. GitHub cron stays as fallback.

## Scope

A **separate** stack under `infra/aws/dispatcher/`. You own that directory, its offline tests, and the activation notes. Do not edit the capture proxy template or handler, any workflow file, the pipeline or the web app (MP-34, MP-47 and MP-48 own those). If the dispatcher needs a workflow input that does not exist yet, document the exact input MP-47 must add instead of adding it.

Deliver:

1. **CloudFormation template** (plain CloudFormation, deployable with the AWS CLI, same conventions as `infra/aws/capture-proxy.yaml`): one small non-public Lambda (Python, standard library only, arm64, 128 MB, short timeout, no Function URL, no VPC), its precreated log group with 14-day retention, a named schedule group, and schedules in `Asia/Kolkata`: capture at 06:15, 15:15 and 21:15, watchdog every three hours at minute 25 (`cron(25 1,4,7,10,13,16,19,22 * * ? *)`). **Every schedule is created `DISABLED`.** A template parameter may enable them, defaulting to disabled.
2. **Least privilege**, exactly as ADR 0010 states: Scheduler execution role trusted only by `scheduler.amazonaws.com` for this account and this schedule group, allowed to invoke only the dispatcher; dispatcher role allowed `ssm:GetParameter` with decryption on the one exact parameter ARN and to write only its own log streams. No list or path reads, no parameter writes, no access to the capture proxy, no wildcard resources.
3. **Handler.** Input is the schedule's fixed target enum (`capture` or `watchdog`) plus the Scheduler slot context. Owner, repository, the two workflow file names and the ref `main` are constants in code. It reads the fine-grained token from the SSM SecureString at call time (never cached to disk, never logged), sends one `workflow_dispatch` to the pinned GitHub REST endpoint, and classifies the result per ADR 0010: success, throttle with bounded `Retry-After`/reset, retryable transport/5xx (at most two retries with jitter inside the delivery window), ambiguous success treated as a possible duplicate, terminal 401/permission 403/missing parameter/invalid workflow configuration. It logs only slot time, target, sanitised HTTP class, duration and an optional run id. Never headers, bodies, the token, or the full event.
   **Slot marker.** GitHub rejects a dispatch that carries an input the workflow does not declare (HTTP 422). Today's `capture.yml` and `freshness-watchdog.yml` do not declare a slot input, so by default the handler sends **no** inputs. Make the slot marker opt-in through one fixed template parameter per target (the input name, empty by default); when set, the handler sends only that one input with the non-secret IST slot time. Test both modes, and test that a 422 is classified as invalid workflow configuration, not retried.
4. **Delivery bounds.** Scheduler retry policy and maximum event age, and Lambda asynchronous retry and event age, set explicitly so a late delivery cannot dispatch a stale slot hours later.
5. **Deploy and activation script and notes** (`infra/aws/dispatcher/README.md`, plus a short pointer from `docs/operations.md`): render, deploy with schedules disabled, the owner creating the SecureString themselves (exact parameter name; the value is never passed on a command line that lands in shell history, never printed, never sent in chat), a manual signed-in test of each target, the enable step that first checks the exact parameter exists and leaves both targets disabled on failure, rotation before expiry, disable and delete. State the fine-grained token's exact minimum scope (this repository only, Actions read and write, metadata read) and recommend an expiry.
6. **Cost note** with the arithmetic: 3 capture + 8 watchdog dispatches a day, against the always-free Scheduler, Lambda, SSM standard parameter and CloudWatch allowances. No paid feature (no advanced parameters, no customer-managed key, no provisioned concurrency, no paid alerting).

## Tests (offline, network blocked, no AWS)

Fake SSM and GitHub clients: missing parameter; expired or revoked token (401); permission 403; rate-limit 403 and 429 with reset; 5xx then success; transport error then success; retry exhaustion; ambiguous success; unknown target enum; an event that tries to supply a ref, URL, repository or extra inputs (must be ignored or rejected, never used). Template tests: every schedule disabled by default; exact role trust and resource ARNs with no wildcard; no Function URL; log retention 14 days; outputs contain no secret. Assert that no log line in any test contains the fake token.

## Constraints

- Python standard library only. No new dependency.
- No live network, no AWS calls, no git, no writes to `evidence/ledger.csv`.
- No secret, token, e-mail address or absolute local path in any file. The AWS account id must stay a pseudo-parameter (`AWS::AccountId`), never a literal.
- All existing Python suites, `ruby scripts/ci/check_capture_workflow.rb` and `bash infra/aws/deploy.sh --render` must still pass, and the new tests must run under the existing CI discovery without editing `.github/workflows/ci.yml` (the proxy's tests live in `pipeline/tests/test_capture_proxy.py`; follow that convention and say which command picks yours up).
- Add one `EVIDENCE.md` Automate row without token numbers.

Finish with: what was built, a table of failure case → handler outcome → test name, the exact IAM statements, the operator steps in order (deploy disabled → owner stores token → manual test → enable → rotate → disable), and anything you could not verify offline.
