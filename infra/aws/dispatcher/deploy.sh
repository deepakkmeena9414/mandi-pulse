#!/usr/bin/env bash
set -euo pipefail

region=ap-south-1
stack=mandi-pulse-dispatcher
parameter=/mandi-pulse/dispatcher/github-token
source_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
export AWS_PAGER=""

render_template() {
  python3 - "$source_dir" <<'PY'
import json
import sys
from pathlib import Path

directory = Path(sys.argv[1])
template = json.loads((directory / "dispatcher.json").read_text(encoding="utf-8"))
code = template["Resources"]["Dispatcher"]["Properties"]["Code"]
if code["ZipFile"] != "# deploy.sh inserts handler.py here.":
    sys.exit("Expected one inline Lambda source marker.")
code["ZipFile"] = (directory / "handler.py").read_text(encoding="utf-8")
rendered = json.dumps(template, indent=2) + "\n"
if len(rendered.encode("utf-8")) > 51_200:
    sys.exit("The rendered template is too large for a direct CloudFormation upload.")
sys.stdout.write(rendered)
PY
}

set_schedule_state() {
  local enabled="$1" result
  if ! result="$(aws cloudformation update-stack --region "$region" --stack-name "$stack" \
      --use-previous-template --capabilities CAPABILITY_IAM --parameters \
      "ParameterKey=SchedulesEnabled,ParameterValue=$enabled" \
      ParameterKey=CaptureSlotInput,UsePreviousValue=true \
      ParameterKey=WatchdogSlotInput,UsePreviousValue=true 2>&1)"; then
    if [[ "$result" == *'No updates are to be performed.'* ]]; then
      return 0
    fi
    printf '%s\n' "$result" >&2
    return 1
  fi
  aws cloudformation wait stack-update-complete --region "$region" --stack-name "$stack"
}

check_parameter() {
  local metadata
  metadata="$(aws ssm get-parameter --region "$region" --name "$parameter" --no-with-decryption \
    --query 'Parameter.[Name,Type]' --output text 2>/dev/null)" &&
    [[ "$metadata" == "$parameter"$'\tSecureString' ]]
}

make_work_dir() {
  work_dir="$(mktemp -d)"
  trap 'rm -rf -- "$work_dir"' EXIT
}

deploy_disabled() {
  make_work_dir
  render_template > "$work_dir/dispatcher.json"
  aws cloudformation deploy --region "$region" --stack-name "$stack" \
    --template-file "$work_dir/dispatcher.json" --capabilities CAPABILITY_IAM \
    --parameter-overrides SchedulesEnabled=false "CaptureSlotInput=$capture_input" \
    "WatchdogSlotInput=$watchdog_input" --no-fail-on-empty-changeset
}

manual_test() {
  local target="$1" payload
  make_work_dir
  payload="$(printf '{"target":"%s","scheduled_time":"%s"}' "$target" "$slot_time")"
  aws lambda invoke --region "$region" --function-name "$stack" \
    --cli-binary-format raw-in-base64-out --payload "$payload" "$work_dir/result.json"
  python3 - "$work_dir/result.json" <<'PY'
import json
import sys
from pathlib import Path

result = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
if result.get("http_class") not in ("success", "possible_duplicate"):
    sys.exit("Dispatcher invocation failed. Check the log stream and Lambda Errors metric.")
print(json.dumps(result))
sys.exit(0 if result.get("http_class") == "success" else 1)
PY
}

usage() {
  printf '%s\n' 'Usage: deploy.sh [--deploy [--capture-slot-marker] [--watchdog-slot-marker] | --render | --test {capture|watchdog} [UTC-slot] | --enable | --disable | --delete]' >&2
  exit 2
}

case "${1:---deploy}" in
  --render)
    [[ $# -eq 1 ]] || usage
    render_template ;;
  --deploy)
    if [[ $# -gt 0 ]]; then shift; fi
    capture_input=
    watchdog_input=
    for option in "$@"; do
      case "$option" in
        --capture-slot-marker) capture_input=scheduled_slot_ist ;;
        --watchdog-slot-marker) watchdog_input=scheduled_slot_ist ;;
        *) usage ;;
      esac
    done
    deploy_disabled ;;
  --test)
    [[ $# -eq 2 || $# -eq 3 ]] || usage
    [[ "$2" == capture || "$2" == watchdog ]] || usage
    slot_time="${3:-$(date -u +'%Y-%m-%dT%H:%M:%SZ')}"
    [[ "$slot_time" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$ ]] || usage
    manual_test "$2" ;;
  --enable)
    [[ $# -eq 1 ]] || usage
    if ! check_parameter; then
      echo 'Cannot confirm the exact dispatcher SecureString. Keeping all schedules disabled.' >&2
      set_schedule_state false || echo 'Could not confirm disabled state in CloudFormation.' >&2
      exit 1
    fi
    if ! set_schedule_state true; then
      set_schedule_state false || echo 'Could not confirm disabled state in CloudFormation.' >&2
      exit 1
    fi ;;
  --disable)
    [[ $# -eq 1 ]] || usage
    set_schedule_state false ;;
  --delete)
    [[ $# -eq 1 ]] || usage
    set_schedule_state false
    aws cloudformation delete-stack --region "$region" --stack-name "$stack"
    aws cloudformation wait stack-delete-complete --region "$region" --stack-name "$stack" ;;
  *) usage ;;
esac
