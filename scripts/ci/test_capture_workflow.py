"""Offline workflow contracts for capture handoff and locale handling."""

import os
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from pipeline.codec import ROOT


class CaptureWorkflowTests(unittest.TestCase):
    def test_checker_runs_with_c_locale(self):
        environment = {key: value for key, value in os.environ.items() if not key.startswith("LC_")}
        result = subprocess.run(["ruby", "scripts/ci/check_capture_workflow.rb"], cwd=ROOT,
                                env={**environment, "LANG": "C"}, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_automatic_deploy_requires_saved_bundle_for_this_attempt(self):
        contract = """
require "yaml"
capture = YAML.safe_load(File.read(".github/workflows/capture.yml", encoding: "UTF-8"))
deploy = YAML.safe_load(File.read(".github/workflows/deploy.yml", encoding: "UTF-8"))
capture_steps = capture.fetch("jobs").fetch("capture").fetch("steps")
saved = capture_steps.find { |step| step["name"] == "Confirm capture bundle saved" }
abort "Capture lacks a saved-bundle marker" unless saved
abort "Marker must follow a successful save" unless saved["if"].include?("steps.save.outcome == 'success'") &&
  saved["if"].include?("steps.slot.outputs.bundle_saved == 'true'") &&
  saved["if"].include?("steps.recover_slot.outputs.bundle_saved == 'true'")
revision = deploy.fetch("jobs").fetch("revision")
abort "Capture handoff must be checked before building" unless
  deploy.dig("jobs", "build", "if").include?("needs.revision.outputs.bundle_saved == 'true'") &&
  revision.dig("permissions", "actions") == "read"
puts revision.fetch("steps").find { |step| step["id"] == "bundle" }.fetch("run")
"""
        check = subprocess.run(["ruby", "-e", contract], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(check.returncode, 0, check.stderr)
        with TemporaryDirectory() as directory:
            output = Path(directory) / "output"
            for name, saved, expected in (
                ("no-op", "", "false"),
                ("successful capture", "Confirm capture bundle saved", "true"),
                ("failed capture with saved health", "Confirm capture bundle saved", "true"),
            ):
                with self.subTest(name=name):
                    output.unlink(missing_ok=True)
                    command = """
gh() {
  [[ "$2" == "repos/example/mandi/actions/runs/47/attempts/2/jobs" ]] || return 1
  printf '%s' "$SAVED_STEP"
}
""" + check.stdout
                    result = subprocess.run(["bash", "-e", "-c", command], capture_output=True, text=True, env={
                        **os.environ, "GITHUB_OUTPUT": str(output), "GITHUB_REPOSITORY": "example/mandi",
                        "CAPTURE_RUN_ID": "47", "CAPTURE_RUN_ATTEMPT": "2", "SAVED_STEP": saved,
                    })
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(output.read_text(), f"saved={expected}\n")


if __name__ == "__main__":
    unittest.main()
