require "yaml"
require "json"
require "time"

read_utf8 = ->(path) { File.read(path, encoding: "UTF-8") }
workflow = YAML.safe_load(read_utf8.call(".github/workflows/capture.yml"))
capture = workflow.fetch("jobs").fetch("capture")
steps = capture.fetch("steps")
step = ->(id) { steps.find { |entry| entry["id"] == id } }

schedule = JSON.parse(read_utf8.call("config/capture-schedule.json"))
dispatcher = JSON.parse(read_utf8.call("infra/aws/dispatcher/dispatcher.json"))
coverage = JSON.parse(read_utf8.call("config/coverage.json"))
triggers = workflow.fetch("on")
crons = triggers.fetch("schedule").map { |entry| entry.fetch("cron") }
abort "Keep the pilot clock and the additional fallback crons" unless
  crons == ["45 1,11 * * *", "45 10 * * *", "45 16 * * *"] &&
    crons == [schedule.fetch("legacyCronUTC"), *schedule.fetch("additionalFallbackCronsUTC")] &&
    coverage.fetch("scheduleIST") == %w[07:15 17:15]
primary = dispatcher.fetch("Resources").values.filter_map do |resource|
  next unless resource["Type"] == "AWS::Scheduler::Schedule"
  properties = resource.fetch("Properties")
  next unless properties.fetch("Name").include?("capture")
  minute, hour = properties.fetch("ScheduleExpression").delete_prefix("cron(").split
  abort "Dispatcher capture clock must be IST" unless properties["ScheduleExpressionTimezone"] == schedule["timezone"]
  format("%02d:%02d", Integer(hour), Integer(minute))
end
abort "Review primary slots against the dispatcher" unless primary.sort == schedule.fetch("primaryIST")
fallback_times = primary.map do |time|
  clock = Time.iso8601("2026-12-06T#{time}:00+05:30").utc + schedule.fetch("fallbackDelayMinutes") * 60
  "#{clock.min} #{clock.hour}"
end
cron_times = crons.flat_map do |cron|
  minute, hours, = cron.split
  hours.split(",").map { |hour| "#{minute} #{hour}" }
end
abort "Each primary slot needs a fallback one hour later" unless
  schedule["fallbackDelayMinutes"] == 60 && (fallback_times - cron_times).empty?

inputs = triggers.fetch("workflow_dispatch").fetch("inputs")
abort "Keep the manual inputs and declare slot and mode" unless
  inputs.keys.sort == %w[arrival_date capture_mode recover scheduled_slot_ist] &&
    inputs["arrival_date"].values_at("type", "required") == ["string", false] &&
    inputs["recover"].values_at("type", "default") == ["boolean", false] &&
    inputs["scheduled_slot_ist"].values_at("type", "required") == ["string", false] &&
    inputs["capture_mode"].values_at("type", "required", "default", "options") == ["choice", false, "auto", %w[auto daily slot]]
title = %q(${{ inputs.scheduled_slot_ist && format('Capture mandi data {0}', inputs.scheduled_slot_ist) || (github.event_name == 'schedule' && 'Capture mandi data (cron)' || 'Capture mandi data (manual)') }})
abort "Expose the primary slot in the run title while queued" unless
  workflow["name"] == "Capture mandi data" && workflow["run-name"] == title
abort "Keep one serialized capture queue" unless
  workflow["concurrency"] == { "group" => "mandi-data-capture", "queue" => "max" }


abort "Capture must be scheduled or dispatched" unless workflow.fetch("on").keys.sort == %w[schedule workflow_dispatch]
abort "Capture must use the hosted runner on main" unless
  capture["runs-on"] == "ubuntu-latest" && capture["if"] == "github.ref == 'refs/heads/main'" &&
    capture["timeout-minutes"] == 30
abort "Capture job requires scoped Release and OIDC permissions" unless
  workflow["permissions"] == {} && capture["permissions"] == { "contents" => "write", "id-token" => "write" }

mode = step.call("mode")
aws = step.call("aws")
abort "Validate and reserve before data restore and AWS role assumption" unless
  mode["run"].include?("-m pipeline slot-prepare") &&
    mode.dig("env", "SCHEDULED_SLOT_IST") == '${{ inputs.scheduled_slot_ist }}' &&
    steps.first["run"].include?("CAPTURE_STARTED_AT") &&
    steps.index(mode) < steps.index(steps.find { |entry| entry["name"] == "Restore the last published bundle" }) &&
    steps.index(mode) < steps.index(aws)
abort "Pin the AWS credentials action to a full commit SHA" unless
  aws&.fetch("uses", "")&.match?(%r{\Aaws-actions/configure-aws-credentials@[a-f0-9]{40}\z})
abort "Only live capture should assume the AWS role in Mumbai" unless
  aws["if"] == "inputs.recover != true && (steps.mode.outputs.mode == 'daily' || steps.mode.outputs.role == 'true')" && aws.dig("with", "aws-region") == "ap-south-1" &&
    aws.dig("with", "role-to-assume") == '${{ vars.AWS_CAPTURE_ROLE_ARN }}' &&
    aws.dig("with", "role-session-name") == 'mandi-capture-${{ github.run_id }}-${{ github.run_attempt }}' &&
    aws.dig("with", "role-duration-seconds") == 1800 &&
    aws.dig("with", "output-credentials") == true && aws.dig("with", "output-env-credentials") == false
abort "Defer role assumption failure so health can be saved" unless aws["continue-on-error"] == true

aws_failure = steps.find { |step| step["id"] == "aws_failure" }
abort "Record failed health only for an unsuccessful role assumption" unless
  aws_failure&.fetch("if", nil) == "steps.mode.outputs.mode == 'daily' && steps.aws.outcome == 'failure'" &&
    aws_failure.dig("env", "CAPTURE_DATE") == '${{ steps.target.outputs.date }}'
collect = steps.find { |step| step["id"] == "collect" }
abort "The collector requires the proxy URL from repository variables" unless
  collect&.dig("env", "CAPTURE_PROXY_URL") == '${{ vars.CAPTURE_PROXY_URL }}'
abort "Collection requires a successful role assumption" unless
  collect["if"] == "steps.mode.outputs.mode == 'daily' && inputs.recover != true && steps.aws.outcome == 'success'"

slot = step.call("slot")
abort "Slot execution must handle both OIDC failure and denied allowance" unless
  slot["if"] == "steps.mode.outputs.mode == 'slot'" &&
    slot.dig("env", "CAPTURE_PROXY_URL") == '${{ vars.CAPTURE_PROXY_URL }}' &&
    slot["run"].include?("--transport-failure aws_role_assumption_failed") &&
    slot["run"].include?("--transport-failure proxy_allowance_exhausted")

save = steps.find { |step| step.fetch("run", "").include?("-m scripts.ci.releases save ") }
result = steps.find { |step| step["id"] == "result" }
bundle = step.call("bundle")
abort "Save the failure bundle before reporting a failed run" unless
  save && save["if"] == "steps.mode.outputs.mode == 'daily'" && result && steps.index(aws) < steps.index(aws_failure) &&
    steps.index(aws_failure) < steps.index(save) && steps.index(save) < steps.index(result) &&
    bundle && steps.index(slot) < steps.index(bundle) && steps.index(bundle) < steps.index(result) &&
    result["if"].include?("steps.aws_failure.outcome == 'success'") &&
    result["if"].include?("steps.collect.outputs.status == '1'") && result["if"].include?("steps.slot.outputs.status == '1'")

outcomes = steps.select { |entry| entry.fetch("name", "").start_with?("Capture outcome ") }
                .to_h { |entry| [entry["name"].split.fetch(2), entry.fetch("if")] }
# A missing output can compare equal to '0'. Require the guard in the same AND branch.
guarded_output = /
  \(\s*steps\.([\w-]+)\.outcome\s*==\s*'success'\s*&&\s*
  steps\.\1\.outputs\.[\w-]+\s*[!=]=\s*'[^']*'\s*\)
/x
outcomes.each do |name, condition|
  remaining = condition.gsub(guarded_output, "").gsub(/\bsteps\.[\w-]+\.outcome\b/, "")
  if remaining.match?(/\bsteps\s*(?:\.|\[)/)
    abort "Capture outcome #{name} must guard each step output with that step's successful outcome"
  end
end
abort "Report capture outcome and scope for both routes" unless
  outcomes.keys.sort == %w[failure no-op success verified-recovery] &&
    outcomes["success"].include?("steps.bundle.outcome == 'success'") &&
    outcomes["success"].include?("steps.collect.outputs.status == '0'") &&
    outcomes["success"].include?("steps.slot.outputs.status == '0'") &&
    outcomes["no-op"].include?("steps.mode.outputs.mode == 'skip'") &&
    outcomes["verified-recovery"].include?("inputs.recover == true")

puts "Capture workflow YAML, triggers, queued title, fallback schedule, runner, OIDC and outcomes passed."
