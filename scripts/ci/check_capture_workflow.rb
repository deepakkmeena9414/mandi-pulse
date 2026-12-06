require "yaml"

workflow = YAML.safe_load_file(".github/workflows/capture.yml")
capture = workflow.fetch("jobs").fetch("capture")
steps = capture.fetch("steps")

abort "Capture must be scheduled or dispatched" unless workflow.fetch("on").keys.sort == %w[schedule workflow_dispatch]
abort "Capture must use the hosted runner on main" unless
  capture["runs-on"] == "ubuntu-latest" && capture["if"] == "github.ref == 'refs/heads/main'"
abort "Capture job requires scoped Release and OIDC permissions" unless
  workflow["permissions"] == {} && capture["permissions"] == { "contents" => "write", "id-token" => "write" }

aws = steps.find { |step| step["id"] == "aws" }
abort "Pin the AWS credentials action to a full commit SHA" unless
  aws&.fetch("uses", "")&.match?(%r{\Aaws-actions/configure-aws-credentials@[a-f0-9]{40}\z})
abort "Only live capture should assume the AWS role in Mumbai" unless
  aws["if"] == "inputs.recover != true" && aws.dig("with", "aws-region") == "ap-south-1" &&
    aws.dig("with", "role-to-assume") == '${{ vars.AWS_CAPTURE_ROLE_ARN }}'
abort "Defer role assumption failure so health can be saved" unless aws["continue-on-error"] == true

aws_failure = steps.find { |step| step["id"] == "aws_failure" }
abort "Record failed health only for an unsuccessful role assumption" unless
  aws_failure&.fetch("if", nil) == "steps.aws.outcome == 'failure'" &&
    aws_failure.dig("env", "CAPTURE_DATE") == '${{ steps.target.outputs.date }}'
collect = steps.find { |step| step["id"] == "collect" }
abort "The collector requires the proxy URL from repository variables" unless
  collect&.dig("env", "CAPTURE_PROXY_URL") == '${{ vars.CAPTURE_PROXY_URL }}'
abort "Collection requires a successful role assumption" unless
  collect["if"] == "inputs.recover != true && steps.aws.outcome == 'success'"

save = steps.find { |step| step.fetch("run", "").include?("-m scripts.ci.releases save ") }
result = steps.find { |step| step["id"] == "result" }
abort "Save the failure bundle before reporting a failed run" unless
  save && !save.key?("if") && result && steps.index(aws) < steps.index(aws_failure) &&
    steps.index(aws_failure) < steps.index(save) && steps.index(save) < steps.index(result) &&
    result["if"] == "steps.aws.outcome == 'failure' || steps.collect.outputs.status == '1'"

puts "Capture workflow YAML, trigger, runner and OIDC checks passed."
