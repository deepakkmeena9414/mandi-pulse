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
collect = steps.find { |step| step["id"] == "collect" }
abort "The collector requires the proxy URL from repository variables" unless
  collect&.dig("env", "CAPTURE_PROXY_URL") == '${{ vars.CAPTURE_PROXY_URL }}'

puts "Capture workflow YAML, trigger, runner and OIDC checks passed."
