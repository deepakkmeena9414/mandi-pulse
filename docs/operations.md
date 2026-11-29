# Mandi Pulse operations

## Owner setup

1. Merge the workflows into the default branch, `main`, and enable repository Actions.
2. In **Settings → Pages → Build and deployment**, set **Source** to **GitHub Actions**. Keep the `github-pages` deployment environment restricted to `main` if branch restrictions are configured.
3. Set the repository Actions secret from an authenticated GitHub CLI checkout. Enter the key at the prompt.

   ```sh
   gh secret set DATA_GOV_IN_API_KEY
   ```

4. Keep release immutability enforcement disabled for this repository. The publisher appends new assets to each month's releases and leaves uploaded records and receipts in place.
5. Run **Deploy Pages** on `main` if the merge deployment ran before Pages was enabled. Open the Pages URL and `data/v1/latest.json` and `data/v1/health.json` under it. Run **Capture mandi data** once after setting the secret and check those endpoints again after the deployment completes.

## Triggers and permissions

| Workflow | Triggers | Token permissions |
|---|---|---|
| CI | Pull requests and pushes to `main` | `contents: read` |
| Capture mandi data | Daily at 07:15 and 17:15 IST (`45 1,11 * * *` UTC) and manual dispatch on `main` | `contents: write` in the capture job for Release assets |
| Deploy Pages | Pushes to `main`, completed captures on `main` that succeeded or failed, and manual dispatch on `main` | `contents: read` to check the revision and restore bundles. `pages: read` in the build job to resolve the Pages URL. `pages: write` and `id-token: write` in the deployment job. |

Capture runs wait in a single Actions concurrency queue. Each run restores the previous public bundle and relevant raw revisions, queries the exact IST arrival date, screens the rows, archives complete revisions, and uploads a new bundle. The repository secret is available only to the pipeline step and is masked by Actions. A failed or partial collection retains the previous manifest, uploads the changed health when storage is available, and leaves the capture run marked failed. Pages can then deploy that health alongside the last complete prices. Jobs can start late, so use `attemptedAt`, `targetDate`, and `nextAttemptAt` in health to check what happened. Timestamps are UTC. Update the cron and `scheduleIST` in `config/coverage.json` together when changing the slots. [GitHub Actions concurrency](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)

## Manual capture and recovery

Run **Actions → Capture mandi data → Run workflow** and select `main`. A blank arrival date uses the current IST date when the job resolves its target. Enter `YYYY-MM-DD` to retry a specific date, including after midnight. The upstream may no longer serve older dates.

```sh
gh workflow run capture.yml --ref main
gh workflow run capture.yml --ref main -f arrival_date=2026-11-29
```

1. Check the capture run and its Release bundle name. Compare `data/v1/health.json` with `data/v1/latest.json`. For an upstream failure, expect the attempt status and reason in health and the previous release ID in both `lastComplete` and the manifest. Fix the cause and dispatch the appropriate date again. Save the run URL, public release ID, outcome and `nextAttemptAt` for the first hosted run and recovery rehearsal.
2. If the raw records and capture receipt were uploaded but the bundle upload failed, dispatch **Capture mandi data** with the original `arrival_date` and **recover** enabled. This rebuilds from the archived live receipt with its original fetch time and works after midnight without contacting the upstream API. A missing live receipt requires a normal capture retry. If the bundle already exists, dispatch a fresh **Deploy Pages** run on `main` with the bundle input blank. Check the deployment URL and both JSON endpoints afterward.

   ```sh
   gh workflow run capture.yml --ref main -f arrival_date=2026-11-29 -f recover=true
   ```

3. If a complete bundle is unsuitable, dispatch **Deploy Pages** with a known-good bundle filename from GitHub Releases. This publishes that bundle with `deploymentNote: operator_rollback` in stable health. Verify `latest.json` and its referenced catalogue. The next automatic deployment uses the latest stored bundle, so correct and recapture the affected data before relying on the next scheduled deployment.

   ```sh
   gh workflow run deploy.yml --ref main -f bundle=bundle-2026-11-123456789-1.zip
   ```

## History and Pages data contract

GitHub Releases named `data-archive-YYYY-MM` contain the append-only archive specified in [ADR 0002](adr/0002-dated-history.md). The raw record assets are `YYYY-MM-DD-<records-sha256>.json.gz`, grouped by IST arrival month. Each `YYYY-MM-DD-capture-<receipt-sha256>.json` receipt links to its raw asset by `recordsSha256` and records the fetch time, source update, row count and request count. Identical rows share a raw asset. Corrections retain earlier revisions and use the newest complete receipt for each day in the 30-day history. Review archive size monthly. [GitHub Releases limits](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases#storage-and-bandwidth-quotas)

Each `bundle-YYYY-MM-<run-id>-<run-attempt>.zip` lives in the release for the run's IST month. It carries the stable manifest and health report, the active immutable release and its preceding stored release when available. Before building, the serialized Pages workflow checks that its recorded commit is still the tip of `main` and checks out that exact SHA. It restores the selected bundle and retains the release currently served by Pages when switching the manifest. A redeploy of the same release preserves the predecessor already served. The public `data/v1/deployment-files.json` lists the immutable files staged for both releases. A deployment retry needs a fresh build so it can check what Pages now serves.

Vite copies the staged `web/public/data/` tree into `web/dist/data/`. Resolve `data/v1/latest.json` and `data/v1/health.json` relative to `import.meta.env.BASE_URL` (`/mandi-pulse/`). Manifest paths are site-relative, and catalogue shard paths are release-relative. The Pages artifact contains the built web app and public data only. The web app in this track still uses its dated fixture. [ADR 0005](adr/0005-pages.md)

Before the first stored bundle, both workflows can build from `data/snapshots/2026-11-29.json` offline. The manifest and health's `lastComplete` report `captureKind: seed` with the original date and fetch time. The first capture run can retain that seed as history. A normal live capture is used once a live revision becomes active.

## Offline rehearsal

From the repository root, use a fresh temporary workspace for the archive and public output.

```sh
python3 -m unittest discover -s pipeline/tests
python3 -m unittest discover -s scripts/ci

mkdir -p pipeline/.tmp
work="$(mktemp -d pipeline/.tmp/rehearsal.XXXXXX)"
python3 -m pipeline run --date 2026-11-29 --offline data/snapshots/2026-11-29.json \
  --seed --archive-dir "$work/archive" --output-dir "$work/site"
cp "$work/site/data/v1/latest.json" "$work/prior.json"
DATA_GOV_IN_API_KEY= python3 -m pipeline run --date 2026-11-29 \
  --archive-dir "$work/archive" --output-dir "$work/site"
cmp "$work/prior.json" "$work/site/data/v1/latest.json"
```

The empty-key command exits 1 and records `missing_or_invalid_api_key`. Check that the manifest is unchanged and that `health.json` reports the failed attempt. The Release tests exercise restore, duplicate content, rollback and retained public health on fresh temporary runners using an offline stand-in for GitHub.
