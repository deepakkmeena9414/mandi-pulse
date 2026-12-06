#!/usr/bin/env bash
set -euo pipefail

region=ap-south-1
stack=mandi-pulse-capture-proxy
source_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
export AWS_PAGER=""

render_template() {
  python3 - "$source_dir" <<'PY'
import sys
from pathlib import Path
from textwrap import indent

directory = Path(sys.argv[1])
template = (directory / "capture-proxy.yaml").read_text(encoding="utf-8")
source = (directory / "capture_proxy/handler.py").read_text(encoding="utf-8")
marker = "          # deploy.sh inserts capture_proxy/handler.py here.\n"
if template.count(marker) != 1:
    sys.exit("Expected one inline Lambda source marker.")
rendered = template.replace(marker, indent(source.rstrip() + "\n", " " * 10))
if len(rendered.encode("utf-8")) > 51_200:
    sys.exit("The rendered template is too large for a direct CloudFormation upload.")
sys.stdout.write(rendered)
PY
}

if [[ "${1:-}" == --render && $# -eq 1 ]]; then
  render_template
  exit
fi
if [[ $# -ne 0 ]]; then
  echo "Usage: $0 [--render]" >&2
  exit 2
fi

work_dir="$(mktemp -d)"
trap 'rm -rf "$work_dir"' EXIT
render_template > "$work_dir/capture-proxy.yaml"

# Reuse the same parameter on updates so the stack retains ownership of a provider it created.
if ! provider_arn="$(aws cloudformation describe-stacks --region "$region" --stack-name "$stack" \
    --query "Stacks[0].Parameters[?ParameterKey=='ExistingGitHubOidcProviderArn'].ParameterValue | [0]" \
    --output text 2>"$work_dir/describe-error")"; then
  if ! grep -Fq "Stack with id $stack does not exist" "$work_dir/describe-error"; then
    cat "$work_dir/describe-error" >&2
    exit 1
  fi
  provider_arn="$(aws iam list-open-id-connect-providers --region "$region" \
    --query "OpenIDConnectProviderList[?ends_with(Arn, '/token.actions.githubusercontent.com')].Arn | [0]" \
    --output text)"
fi
if [[ "$provider_arn" == None ]]; then
  provider_arn=""
fi
if [[ -n "$provider_arn" ]]; then
  audience="$(aws iam get-open-id-connect-provider --region "$region" \
    --open-id-connect-provider-arn "$provider_arn" \
    --query "contains(ClientIDList, 'sts.amazonaws.com')" --output text)"
  if [[ "$audience" != True ]]; then
    echo "The existing GitHub OIDC provider must allow the sts.amazonaws.com audience." >&2
    exit 1
  fi
fi

unreserved_concurrency="$(aws lambda get-account-settings --region "$region" \
  --query 'AccountLimit.UnreservedConcurrentExecutions' --output text)"
if [[ ! "$unreserved_concurrency" =~ ^(0|[1-9][0-9]*)$ ]]; then
  echo "Could not read the unreserved Lambda concurrency for $region." >&2
  exit 1
fi

reserved_concurrency=0
if (( unreserved_concurrency >= 102 )); then
  reserved_concurrency=2
else
  echo "Skipping reserved Lambda concurrency in $region ($unreserved_concurrency unreserved, 102 required to reserve two)."
fi

aws cloudformation deploy --region "$region" --stack-name "$stack" \
  --template-file "$work_dir/capture-proxy.yaml" --capabilities CAPABILITY_IAM \
  --parameter-overrides "ExistingGitHubOidcProviderArn=$provider_arn" \
    "CaptureProxyReservedConcurrency=$reserved_concurrency" \
  --no-fail-on-empty-changeset

aws cloudformation describe-stacks --region "$region" --stack-name "$stack" \
  --query 'Stacks[0].Outputs[].{Name:OutputKey,Value:OutputValue}' --output table
