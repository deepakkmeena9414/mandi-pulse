"""Offline deploy and CloudFormation checks for the capture proxy."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from textwrap import dedent


DEPLOY_SCRIPT = Path(__file__).resolve().parents[2] / "infra/aws/deploy.sh"
PROVIDER_ARN = "arn:aws:iam::123456789012:oidc-provider/token.actions.githubusercontent.com"
AWS_STUB = r"""#!/bin/bash
set -eu
printf '%s\n' "$1 $2" >> "$CALLS"
case "$1 $2" in
  'cloudformation describe-stacks')
    if [[ "$*" == *OutputKey* ]]; then
      printf 'fixture outputs\n'
    elif [[ "$OIDC_CASE" == update ]]; then
      printf '\n'
    else
      printf 'ValidationError: Stack with id mandi-pulse-capture-proxy does not exist\n' >&2
      exit 254
    fi ;;
  'iam list-open-id-connect-providers')
    printf '%s\n' "$DISCOVERED_PROVIDER" ;;
  'iam get-open-id-connect-provider')
    printf '%s\n' "$HAS_AUDIENCE" ;;
  'lambda get-account-settings')
    [[ "$*" == 'lambda get-account-settings --region ap-south-1 --query AccountLimit.UnreservedConcurrentExecutions --output text' ]]
    printf '%s\n' "$UNRESERVED_CONCURRENCY" ;;
  'cloudformation deploy')
    printf '%s\n' "$@" >> "$CALLS" ;;
  *) exit 99 ;;
esac
"""


class CaptureProxyDeployTests(unittest.TestCase):
    def test_rendered_timeout_and_buffered_iam_transport(self):
        rendered = subprocess.check_output(["bash", str(DEPLOY_SCRIPT), "--render"], text=True, timeout=15)
        self.assertIn("\n      Timeout: 60\n", rendered)
        self.assertIn("\n      AuthType: AWS_IAM\n      InvokeMode: BUFFERED\n", rendered)
        inline_code = rendered.split("        ZipFile: |\n", 1)[1].split("\n  CaptureProxyUrl:", 1)[0]
        handler = {}
        exec(compile(dedent(inline_code), "capture-proxy.yaml", "exec"), handler)
        self.assertEqual(handler["UPSTREAM_TIMEOUT"], 45)
        self.assertEqual(handler["READ_CHUNK"], 65_536)
        self.assertEqual(handler["MAX_BODY_BYTES"], 4_400_000)
        self.assertEqual(handler["DATE_FILTERS"], {
            "/resource/9ef84268-d588-465a-a308-a864a43d0070": "filters[arrival_date.keyword]",
            "/resource/35985678-0d79-46b4-9ed6-6f13308a1d24": "filters[Arrival_Date]",
        })

    def deploy_with_stub(self, quota, oidc_case):
        with tempfile.TemporaryDirectory() as directory:
            location = Path(directory)
            aws = location / "aws"
            aws.write_text(AWS_STUB, encoding="utf-8")
            aws.chmod(0o755)
            calls = location / "calls"
            env = os.environ | {
                "PATH": f"{location}{os.pathsep}{os.environ['PATH']}",
                "CALLS": str(calls),
                "OIDC_CASE": oidc_case,
                "DISCOVERED_PROVIDER": PROVIDER_ARN if oidc_case in ("reuse", "missing_audience") else "None",
                "HAS_AUDIENCE": "False" if oidc_case == "missing_audience" else "True",
                "UNRESERVED_CONCURRENCY": quota,
            }
            result = subprocess.run(
                ["bash", str(DEPLOY_SCRIPT)], env=env, capture_output=True, text=True, timeout=15
            )
            return result, calls.read_text(encoding="utf-8").splitlines()

    def test_reservation_threshold_and_provider_selection(self):
        for quota, oidc_case, reserved in (
            ("10", "new", 0),
            ("101", "reuse", 0),
            ("102", "update", 2),
        ):
            with self.subTest(quota=quota, oidc_case=oidc_case):
                result, calls = self.deploy_with_stub(quota, oidc_case)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("fixture outputs", result.stdout)
                self.assertEqual("Skipping reserved Lambda concurrency" in result.stdout, reserved == 0)
                self.assertIn("lambda get-account-settings", calls)
                self.assertIn(f"CaptureProxyReservedConcurrency={reserved}", calls)
                provider = PROVIDER_ARN if oidc_case == "reuse" else ""
                self.assertIn(f"ExistingGitHubOidcProviderArn={provider}", calls)
                self.assertEqual("iam list-open-id-connect-providers" in calls, oidc_case != "update")

    def test_invalid_settings_or_oidc_audience_stops_deployment(self):
        for quota, oidc_case, error in (
            ("None", "new", "Could not read the unreserved Lambda concurrency"),
            ("102", "missing_audience", "must allow the sts.amazonaws.com audience"),
        ):
            with self.subTest(quota=quota, oidc_case=oidc_case):
                result, calls = self.deploy_with_stub(quota, oidc_case)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(error, result.stderr)
                self.assertNotIn("cloudformation deploy", calls)

    @unittest.skipUnless(shutil.which("cfn-lint"), "cfn-lint is required for the template check")
    def test_cloudformation_lint(self):
        rendered = subprocess.check_output(["bash", str(DEPLOY_SCRIPT), "--render"], timeout=15)
        with tempfile.TemporaryDirectory() as directory:
            template = Path(directory) / "capture-proxy.yaml"
            template.write_bytes(rendered)
            result = subprocess.run(
                ["cfn-lint", "--regions", "ap-south-1", "--template", str(template)],
                capture_output=True, text=True, timeout=60,
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
