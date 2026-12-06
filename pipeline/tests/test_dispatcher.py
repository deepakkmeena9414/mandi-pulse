"""Offline tests for the Mumbai ISO-slot dispatcher and its deployment contract."""

import http.client
import io
import json
import os
import signal
import socket
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from infra.aws.dispatcher import handler as dispatcher


DIRECTORY = Path(__file__).resolve().parents[2] / "infra/aws/dispatcher"
DEPLOY = DIRECTORY / "deploy.sh"
NOW = datetime(2026, 12, 6, 9, 46, tzinfo=timezone.utc)
EVENT = {"target": "capture", "scheduled_time": "2026-12-06T09:45:00Z"}
SLOT_IST = "2026-12-06T15:15:00+05:30"
FAKE_TOKEN = "fixture" + "-credential"
PARAMETER_NAME = "/mandi-pulse/dispatcher/github-token"


def setUpModule():
    for name in ("socket", "create_connection", "getaddrinfo"):
        guard = patch.object(socket, name, side_effect=AssertionError("Network disabled in tests"))
        guard.start()
        unittest.addModuleCleanup(guard.stop)


class Response:
    def __init__(self, status, body=None, headers=None, truncated=False):
        self.status = status
        self.headers = headers or {}
        self.body = json.dumps(body).encode() if body is not None else b""
        self.length = len(self.body) + int(truncated)

    def getheader(self, name, default=None):
        return self.headers.get(name, default)

    def read(self, count):
        chunk = self.body[:count]
        self.length -= len(chunk)
        return chunk


class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.elapsed = 0
        self.alarm_at = None
        self.delays = []
        self.records = []
        self.stdout = io.StringIO()
        self.stderr = io.StringIO()
        self.enterContext(redirect_stdout(self.stdout))
        self.enterContext(redirect_stderr(self.stderr))
        self.addCleanup(self.check_redaction)
        self.enterContext(patch.dict(os.environ, {
            "DISPATCHER_LOG_GROUP": "/aws/lambda/mandi-pulse-dispatcher",
            "DISPATCHER_LOG_STREAM": "dispatch",
        }, clear=True))
        self.enterContext(patch.object(dispatcher, "utc_now", side_effect=self.now))
        self.enterContext(patch.object(dispatcher.time, "monotonic", side_effect=lambda: self.elapsed))
        self.enterContext(patch.object(dispatcher.time, "sleep", side_effect=self.sleep))
        self.enterContext(patch.object(signal, "setitimer", side_effect=self.set_timer))
        self.enterContext(patch.object(dispatcher.random, "uniform", return_value=0.25))
        self.ssm_result = (200, {"Parameter": {
            "Type": "SecureString", "Name": PARAMETER_NAME, "Value": FAKE_TOKEN,
        }})
        self.log_result = (200, {})
        self.log_duration = 0
        self.aws = self.enterContext(patch.object(dispatcher, "aws_json", side_effect=self.fake_aws))
        self.https = self.enterContext(patch.object(dispatcher.http.client, "HTTPSConnection"))
        self.github = self.https.return_value
        self.github.getresponse.return_value = Response(200, {"workflow_run_id": 123})
        self.context = SimpleNamespace(get_remaining_time_in_millis=lambda: 30_000 - int(self.elapsed * 1000))

    def check_redaction(self):
        for line in [self.stdout.getvalue(), self.stderr.getvalue(), *self.records]:
            self.assertNotIn(FAKE_TOKEN, line)

    def now(self):
        return NOW + timedelta(seconds=self.elapsed)

    def sleep(self, delay):
        self.delays.append(delay)
        self.elapsed += delay

    def set_timer(self, which, seconds):
        self.assertEqual(which, signal.ITIMER_REAL)
        self.alarm_at = self.elapsed + seconds if seconds else None

    def advance_io(self, seconds):
        if self.alarm_at is not None and self.alarm_at <= self.elapsed + seconds:
            self.elapsed = self.alarm_at
            self.alarm_at = None
            signal.getsignal(signal.SIGALRM)(signal.SIGALRM, None)
        self.elapsed += seconds

    def fake_aws(self, service, operation, payload):
        if service == "ssm":
            self.assertEqual(operation, "AmazonSSM.GetParameter")
            self.assertEqual(payload, {"Name": PARAMETER_NAME, "WithDecryption": True})
            return self.ssm_result
        self.assertEqual((service, operation), ("logs", "Logs_20140328.PutLogEvents"))
        self.assertEqual(payload["logGroupName"], "/aws/lambda/mandi-pulse-dispatcher")
        self.assertEqual(payload["logStreamName"], "dispatch")
        self.assertEqual(len(payload["logEvents"]), 1)
        self.records.append(payload["logEvents"][0]["message"])
        self.advance_io(self.log_duration)
        return self.log_result

    def invoke(self, expected, event=EVENT):
        if expected in ("success", "possible_duplicate"):
            result = dispatcher.handler(event, self.context)
        else:
            with self.assertRaises(dispatcher.DispatchError) as error:
                dispatcher.handler(event, self.context)
            self.assertEqual(str(error.exception), expected)
            result = json.loads(self.records[-1])
        self.assertEqual(len(self.records), 1)
        self.assertEqual(json.loads(self.records[0]), result)
        self.assertEqual(result["http_class"], expected)
        self.assertEqual(set(result) - {"run_id"}, {"slot_ist", "target", "http_class", "duration_ms"})
        self.assertGreaterEqual(result["duration_ms"], 0)
        return result

    def test_default_dispatch_ignores_caller_overrides_and_omits_inputs(self):
        result = self.invoke("success", EVENT | {
            "ref": FAKE_TOKEN, "url": "https://invalid.example", "repository": "other-repo",
            "owner": "other-owner", "workflow": "other.yml",
            "inputs": {"recover": "true", "scheduled_slot_ist": FAKE_TOKEN},
        })
        self.assertEqual(result["slot_ist"], SLOT_IST)
        self.assertEqual(result["run_id"], 123)
        self.https.assert_called_once_with("api.github.com", timeout=3)
        (method, path), kwargs = self.github.request.call_args
        self.assertEqual(method, "POST")
        self.assertEqual(path, "/repos/deepakkmeena9414/mandi-pulse/actions/workflows/capture.yml/dispatches")
        self.assertEqual(json.loads(kwargs["body"]), {"ref": "main"})
        self.assertEqual(kwargs["headers"]["X-GitHub-Api-Version"], "2026-03-10")
        self.assertEqual(kwargs["headers"]["Authorization"], f"Bearer {FAKE_TOKEN}")

    def test_capture_marker_does_not_enable_watchdog_marker(self):
        os.environ["CAPTURE_SLOT_INPUT"] = "scheduled_slot_ist"
        self.invoke("success", EVENT | {"target": "watchdog"})
        self.assertTrue(self.github.request.call_args.args[1].endswith("/freshness-watchdog.yml/dispatches"))
        self.assertNotIn("inputs", json.loads(self.github.request.call_args.kwargs["body"]))

    def test_watchdog_marker_sends_one_ist_input_and_records_run_id(self):
        os.environ["WATCHDOG_SLOT_INPUT"] = "scheduled_slot_ist"
        self.github.getresponse.return_value = Response(200, {"workflow_run_id": 123, "ignored": FAKE_TOKEN})
        result = self.invoke("success", EVENT | {"target": "watchdog", "inputs": {"recover": "true"}})
        self.assertEqual(result["run_id"], 123)
        self.assertEqual(json.loads(self.github.request.call_args.kwargs["body"]), {
            "ref": "main", "inputs": {"scheduled_slot_ist": SLOT_IST},
        })

    def test_capture_marker_sends_only_ist_slot(self):
        os.environ["CAPTURE_SLOT_INPUT"] = "scheduled_slot_ist"
        self.invoke("success")
        body = json.loads(self.github.request.call_args.kwargs["body"])
        self.assertEqual(body, {"ref": "main", "inputs": {"scheduled_slot_ist": SLOT_IST}})

    def test_204_succeeds_without_a_run_id(self):
        self.github.getresponse.return_value = Response(204)
        self.assertNotIn("run_id", self.invoke("success"))

    def test_missing_parameter(self):
        self.ssm_result = (400, {"__type": "ssm#ParameterNotFound", "message": FAKE_TOKEN})
        self.invoke("missing_parameter")
        self.https.assert_not_called()

    def test_token_is_read_once_per_invocation_and_never_cached(self):
        dispatcher.handler(EVENT, self.context)
        self.ssm_result[1]["Parameter"]["Value"] = "replacement-credential"
        dispatcher.handler(EVENT, self.context)
        first, second = self.github.request.call_args_list
        self.assertEqual(first.kwargs["headers"]["Authorization"], f"Bearer {FAKE_TOKEN}")
        self.assertEqual(second.kwargs["headers"]["Authorization"], "Bearer replacement-credential")
        self.assertEqual([call.args[0] for call in self.aws.call_args_list], ["ssm", "logs", "ssm", "logs"])

    def assert_terminal_http(self, response, expected):
        self.github.getresponse.return_value = response
        self.invoke(expected)
        self.github.request.assert_called_once()
        self.assertEqual(self.delays, [])

    def test_401_expired_or_revoked_token(self):
        self.assert_terminal_http(Response(401, {"message": FAKE_TOKEN}), "http_401")

    def test_403_permission_even_with_unrelated_reset(self):
        self.assert_terminal_http(Response(403, {"message": f"Forbidden {FAKE_TOKEN}"}, {
            "X-RateLimit-Remaining": "19", "X-RateLimit-Reset": str(int(NOW.timestamp()) + 5),
        }), "http_403_permission")

    def test_403_rate_limit_waits_for_reset(self):
        self.github.getresponse.side_effect = [Response(403, headers={
            "X-RateLimit-Remaining": "0", "X-RateLimit-Reset": str(int(NOW.timestamp()) + 6),
            "Retry-After": "3",
        }), Response(204)]
        self.invoke("success")
        self.assertEqual(self.delays, [6.25])
        self.assertEqual(self.github.request.call_count, 2)

    def test_429_waits_for_primary_reset_when_quota_is_zero(self):
        self.github.getresponse.side_effect = [Response(429, headers={
            "X-RateLimit-Remaining": "0",
            "X-RateLimit-Reset": str(int(NOW.timestamp()) + 5),
        }), Response(204)]
        self.invoke("success")
        self.assertEqual(self.delays, [5.25])

    def test_429_secondary_limit_ignores_primary_reset(self):
        self.assert_terminal_http(Response(429, headers={
            "X-RateLimit-Remaining": "19", "X-RateLimit-Reset": str(int(NOW.timestamp()) + 5),
        }), "http_429_throttle_retry_window")

    def test_429_unknown_primary_quota_does_not_use_reset(self):
        self.assert_terminal_http(Response(429, headers={
            "X-RateLimit-Reset": str(int(NOW.timestamp()) + 5),
        }), "http_429_throttle_retry_window")

    def test_429_honours_retry_after_http_date_with_broken_body(self):
        self.github.getresponse.side_effect = [Response(429, headers={
            "Retry-After": format_datetime(NOW + timedelta(seconds=4), usegmt=True),
        }, truncated=True), Response(204)]
        self.invoke("success")
        self.assertEqual(self.delays, [4.25])

    def test_throttle_beyond_retry_bound_is_not_retried_early(self):
        self.assert_terminal_http(Response(429, headers={"Retry-After": "120"}), "http_429_throttle_retry_window")

    def test_secondary_limit_without_hint_exceeds_runtime(self):
        self.assert_terminal_http(Response(403, {"message": f"You hit a secondary rate limit. {FAKE_TOKEN}"}, {
            "X-RateLimit-Remaining": "19", "X-RateLimit-Reset": str(int(NOW.timestamp()) + 5),
        }), "http_403_throttle_retry_window")

    def test_5xx_then_success(self):
        self.github.getresponse.side_effect = [Response(503, {"message": FAKE_TOKEN}), Response(204)]
        self.invoke("success")
        self.assertEqual(self.delays, [1.25])
        self.assertEqual(self.github.request.call_count, 2)

    def test_connection_failure_then_success(self):
        self.github.connect.side_effect = [TimeoutError(FAKE_TOKEN), None]
        self.invoke("success")
        self.assertEqual(self.https.call_count, 2)
        self.assertEqual(self.delays, [1.25])
        self.github.request.assert_called_once()

    def test_retry_exhaustion_after_three_attempts(self):
        self.github.getresponse.return_value = Response(502)
        self.invoke("http_5xx_retry_exhausted")
        self.assertEqual(self.github.request.call_count, 3)
        self.assertEqual(self.delays, [1.25, 2.25])
        self.assertEqual([call.args[0] for call in self.aws.call_args_list], ["ssm", "logs"])

    def test_connection_lost_after_post_is_possible_duplicate(self):
        self.github.getresponse.side_effect = http.client.RemoteDisconnected(FAKE_TOKEN)
        self.invoke("possible_duplicate")
        self.github.request.assert_called_once()
        self.assertEqual(self.delays, [])

    def test_truncated_success_is_possible_duplicate(self):
        self.github.getresponse.return_value = Response(200, {"workflow_run_id": 123}, truncated=True)
        self.invoke("possible_duplicate")
        self.github.request.assert_called_once()
        self.assertEqual(self.delays, [])

    def test_log_503_preserves_accepted_run_id(self):
        self.log_result = (503, {"message": FAKE_TOKEN})
        result = dispatcher.handler(EVENT, self.context)
        self.assertEqual(result, json.loads(self.records[0]) | {"log_error": "log_write_failed"})
        self.assertEqual((result["http_class"], result["run_id"]), ("success", 123))
        self.github.request.assert_called_once()

    def test_rejected_log_preserves_possible_duplicate(self):
        self.github.getresponse.side_effect = http.client.RemoteDisconnected(FAKE_TOKEN)
        self.log_result = (200, {"rejectedLogEventsInfo": {"tooOldLogEventEndIndex": 0}})
        result = dispatcher.handler(EVENT, self.context)
        self.assertEqual(result["http_class"], "possible_duplicate")
        self.assertEqual(result["log_error"], "log_write_failed")
        self.assertNotIn("run_id", result)
        self.github.request.assert_called_once()

    def test_log_timeout_still_returns_accepted_run_id(self):
        self.log_duration = 31
        result = dispatcher.handler(EVENT, self.context)
        self.assertEqual((result["http_class"], result["run_id"]), ("success", 123))
        self.assertEqual(result["log_error"], "log_write_failed")
        self.assertLess(self.elapsed, 30)

    def test_422_is_invalid_workflow_configuration_and_is_never_retried(self):
        os.environ["CAPTURE_SLOT_INPUT"] = "scheduled_slot_ist"
        self.assert_terminal_http(Response(422, {"message": FAKE_TOKEN}), "invalid_workflow_configuration")

    def test_redirect_is_terminal_and_location_is_ignored(self):
        self.assert_terminal_http(Response(307, headers={"Location": "https://invalid.example"}),
                                  "invalid_workflow_configuration")
        self.https.assert_called_once()

    def test_unknown_target_is_rejected_without_logging_its_value(self):
        result = self.invoke("invalid_event", EVENT | {"target": FAKE_TOKEN})
        self.assertIsNone(result["target"])
        self.https.assert_not_called()
        self.assertEqual(self.aws.call_count, 1)

    def test_stale_slot_stops_before_ssm_or_github(self):
        self.invoke("invalid_slot_age", EVENT | {"scheduled_time": "2026-12-06T09:36:00Z"})
        self.https.assert_not_called()
        self.assertEqual(self.aws.call_count, 1)

    def test_future_slot_stops_before_ssm_or_github(self):
        self.invoke("invalid_slot_age", EVENT | {"scheduled_time": "2026-12-06T09:46:06Z"})
        self.https.assert_not_called()

    def test_retry_would_cross_slot_deadline(self):
        self.github.getresponse.return_value = Response(429, headers={"Retry-After": "6"})
        self.invoke("http_429_throttle_retry_window", EVENT | {"scheduled_time": "2026-12-06T09:36:07Z"})
        self.github.request.assert_called_once()
        self.assertEqual(self.delays, [])

    def test_slot_expires_during_connection_before_post(self):
        self.github.connect.side_effect = lambda: self.advance_io(7)
        self.invoke("delivery_deadline", EVENT | {"scheduled_time": "2026-12-06T09:36:06Z"})
        self.github.request.assert_not_called()
        self.assertEqual(self.elapsed, 6)

    def test_slow_retry_cannot_use_the_logging_reserve(self):
        responses = iter([Response(503), Response(503), Response(200, {"workflow_run_id": 123})])

        def getresponse():
            self.advance_io(2.5)
            return next(responses)

        self.github.connect.side_effect = lambda: self.advance_io(2.5)
        self.github.request.side_effect = lambda *args, **kwargs: self.advance_io(2.5)
        self.github.getresponse.side_effect = getresponse
        self.log_duration = 2.5
        result = self.invoke("possible_duplicate")
        self.assertEqual(result["duration_ms"], 25_000)
        self.assertEqual(self.elapsed, 27.5)
        self.assertEqual(self.github.request.call_count, 3)
        self.assertEqual(self.delays, [1.25, 2.25])

    def test_whole_attempt_deadline_also_covers_response_body(self):
        response = self.github.getresponse.return_value
        read = response.read

        def slow_read(count):
            self.advance_io(2.5)
            return read(count)

        response.read = slow_read
        self.github.connect.side_effect = lambda: self.advance_io(2.5)
        self.github.request.side_effect = lambda *args, **kwargs: self.advance_io(2.5)
        self.invoke("possible_duplicate", EVENT | {"scheduled_time": "2026-12-06T09:36:06Z"})
        self.assertEqual(self.elapsed, 6)
        self.github.request.assert_called_once()

    def test_invalid_time_cannot_reach_clients(self):
        self.invoke("invalid_event", EVENT | {"scheduled_time": "9999-12-31T23:59:59Z"})
        self.https.assert_not_called()

    def test_config_cannot_opt_in_to_recovery_input(self):
        os.environ["CAPTURE_SLOT_INPUT"] = "recover"
        self.invoke("invalid_workflow_configuration")
        self.https.assert_not_called()
        self.assertEqual(self.aws.call_count, 1)


class AwsRequestTests(unittest.TestCase):
    def test_standard_library_signs_the_fixed_aws_json_posts(self):
        credentials = {"AWS_ACCESS_KEY_ID": "example-key", "AWS_SECRET_ACCESS_KEY": "example-secret",
                       "AWS_SESSION_TOKEN": "example-session"}
        with patch.dict(os.environ, credentials, clear=True), patch.object(dispatcher, "utc_now", return_value=NOW):
            with patch.object(dispatcher.http.client, "HTTPSConnection") as https:
                connection = https.return_value
                connection.getresponse.return_value = Response(200, {})
                for service, target, payload in (
                    ("ssm", "AmazonSSM.GetParameter", {"Name": PARAMETER_NAME, "WithDecryption": True}),
                    ("logs", "Logs_20140328.PutLogEvents", {"logEvents": []}),
                ):
                    with self.subTest(service=service):
                        self.assertEqual(dispatcher.aws_json(service, target, payload), (200, {}))
                        https.assert_called_with(f"{service}.ap-south-1.amazonaws.com", timeout=3)
                        self.assertEqual(connection.request.call_args.args, ("POST", "/"))
                        kwargs = connection.request.call_args.kwargs
                        self.assertEqual(json.loads(kwargs["body"]), payload)
                        headers = kwargs["headers"]
                        self.assertEqual(headers["x-amz-target"], target)
                        self.assertEqual(headers["x-amz-security-token"], credentials["AWS_SESSION_TOKEN"])
                        self.assertRegex(headers["authorization"], (
                            rf"^AWS4-HMAC-SHA256 Credential=example-key/20261206/ap-south-1/{service}/aws4_request,"
                            r"SignedHeaders=content-type;host;x-amz-date;x-amz-security-token;x-amz-target,"
                            r"Signature=[0-9a-f]{64}$"
                        ))


def ref(name):
    return {"Ref": name}


def arn(name):
    return {"Fn::GetAtt": [name, "Arn"]}


class TemplateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rendered = subprocess.check_output(["bash", str(DEPLOY), "--render"], timeout=10)
        cls.template = json.loads(rendered)
        cls.resources = cls.template["Resources"]

    def test_all_schedules_default_disabled_use_ist_and_have_fixed_targets(self):
        self.assertEqual(self.template["Parameters"]["SchedulesEnabled"]["Default"], "false")
        self.assertEqual(self.template["Conditions"], {
            "EnableSchedules": {"Fn::Equals": [ref("SchedulesEnabled"), "true"]},
        })
        schedules = [resource["Properties"] for resource in self.resources.values()
                     if resource["Type"] == "AWS::Scheduler::Schedule"]
        expected = {
            "capture-0615": ("cron(15 6 * * ? *)", "capture"),
            "capture-1515": ("cron(15 15 * * ? *)", "capture"),
            "capture-2115": ("cron(15 21 * * ? *)", "capture"),
            "watchdog": ("cron(25 1,4,7,10,13,16,19,22 * * ? *)", "watchdog"),
        }
        self.assertCountEqual([schedule["Name"] for schedule in schedules], expected.keys())
        for schedule in schedules:
            expression, target = expected[schedule["Name"]]
            with self.subTest(name=schedule["Name"]):
                self.assertEqual(schedule["ScheduleExpression"], expression)
                self.assertEqual(schedule["State"], {"Fn::If": ["EnableSchedules", "ENABLED", "DISABLED"]})
                self.assertEqual(schedule["ScheduleExpressionTimezone"], "Asia/Kolkata")
                self.assertEqual(schedule["FlexibleTimeWindow"], {"Mode": "OFF"})
                self.assertEqual(schedule["GroupName"], ref("DispatcherScheduleGroup"))
                self.assertEqual(schedule["Target"] | {"Input": json.loads(schedule["Target"]["Input"])}, {
                    "Arn": arn("Dispatcher"), "RoleArn": arn("SchedulerRole"),
                    "Input": {"target": target, "scheduled_time": "<aws.scheduler.scheduled-time>"},
                    "RetryPolicy": {"MaximumEventAgeInSeconds": 600, "MaximumRetryAttempts": 0},
                })

    def test_exact_role_trust_actions_and_resource_arns(self):
        roles = {name: resource["Properties"] for name, resource in self.resources.items()
                 if resource["Type"] == "AWS::IAM::Role"}
        self.assertEqual(set(roles), {"SchedulerRole", "DispatcherRole"})
        self.assertEqual(self.resources["DispatcherScheduleGroup"], {
            "Type": "AWS::Scheduler::ScheduleGroup", "Properties": {"Name": ref("AWS::StackName")},
        })
        for name, service, conditions, permissions in (
            ("SchedulerRole", "scheduler.amazonaws.com", {
                "Condition": {"StringEquals": {"aws:SourceAccount": ref("AWS::AccountId")},
                              "ArnEquals": {"aws:SourceArn": arn("DispatcherScheduleGroup")}},
            }, [{"Effect": "Allow", "Action": "lambda:InvokeFunction", "Resource": arn("Dispatcher")}]),
            ("DispatcherRole", "lambda.amazonaws.com", {}, [
                {"Effect": "Allow", "Action": "ssm:GetParameter", "Resource": {
                    "Fn::Sub": "arn:${AWS::Partition}:ssm:${AWS::Region}:${AWS::AccountId}:parameter"
                               + PARAMETER_NAME,
                }},
                {"Effect": "Allow", "Action": "logs:PutLogEvents", "Resource": {
                    "Fn::Sub": "arn:${AWS::Partition}:logs:${AWS::Region}:${AWS::AccountId}:"
                               "log-group:${DispatcherLogGroup}:log-stream:${DispatcherLogStream}",
                }},
            ]),
        ):
            with self.subTest(role=name):
                role = roles[name]
                self.assertEqual(role["AssumeRolePolicyDocument"], {
                    "Version": "2012-10-17", "Statement": [{
                        "Effect": "Allow", "Action": "sts:AssumeRole", "Principal": {"Service": service},
                    } | conditions],
                })
                self.assertEqual(set(role), {"AssumeRolePolicyDocument", "Policies"})
                self.assertEqual(len(role["Policies"]), 1)
                self.assertEqual(role["Policies"][0]["PolicyDocument"], {
                    "Version": "2012-10-17", "Statement": permissions,
                })
                self.assertNotIn("*", json.dumps(role))

    def test_function_is_private_bounded_and_logs_to_precreated_stream(self):
        self.assertNotIn("AWS::Lambda::Url", {resource["Type"] for resource in self.resources.values()})
        self.assertNotIn("AWS::Lambda::Permission", {resource["Type"] for resource in self.resources.values()})
        function = self.resources["Dispatcher"]["Properties"]
        self.assertEqual(function["Role"], arn("DispatcherRole"))
        self.assertEqual(function["Architectures"], ["arm64"])
        self.assertEqual((function["Runtime"], function["Handler"]), ("python3.13", "index.handler"))
        self.assertEqual((function["MemorySize"], function["Timeout"]), (128, 30))
        self.assertNotIn("VpcConfig", function)
        self.assertNotIn("ReservedConcurrentExecutions", function)
        self.assertEqual(self.resources["DispatcherLogGroup"]["Properties"]["RetentionInDays"], 14)
        self.assertEqual(self.resources["DispatcherLogStream"]["Properties"], {
            "LogGroupName": ref("DispatcherLogGroup"), "LogStreamName": "dispatch",
        })
        self.assertEqual(self.resources["DispatcherAsync"]["Properties"], {
            "FunctionName": ref("Dispatcher"), "Qualifier": "$LATEST",
            "MaximumEventAgeInSeconds": 600, "MaximumRetryAttempts": 0,
        })
        self.assertEqual(function["Code"]["ZipFile"], (DIRECTORY / "handler.py").read_text(encoding="utf-8"))
        compile(function["Code"]["ZipFile"], "index.py", "exec")

    def test_inputs_default_empty_and_outputs_contain_only_resource_names(self):
        for target in ("Capture", "Watchdog"):
            parameter = self.template["Parameters"][f"{target}SlotInput"]
            self.assertEqual(parameter["Default"], "")
            self.assertEqual(parameter["AllowedValues"], ["", "scheduled_slot_ist"])
            self.assertEqual(self.resources["Dispatcher"]["Properties"]["Environment"]["Variables"][
                f"{target.upper()}_SLOT_INPUT"], ref(f"{target}SlotInput"))
        self.assertEqual(self.template["Outputs"], {
            "DispatcherFunctionName": {"Value": ref("Dispatcher")},
            "DispatcherScheduleGroupName": {"Value": ref("DispatcherScheduleGroup")},
            "DispatcherLogGroupName": {"Value": ref("DispatcherLogGroup")},
        })
        self.assertNotIn(FAKE_TOKEN, json.dumps(self.template))


AWS_STUB = r"""#!/bin/bash
set -eu
printf '%s\n' "$*" >> "$CALLS"
case "$1 $2" in
  'ssm get-parameter')
    [[ "$*" == "ssm get-parameter --region ap-south-1 --name /mandi-pulse/dispatcher/github-token --no-with-decryption --query Parameter.[Name,Type] --output text" ]]
    case "$SECRETS_CASE" in
      missing) printf '%s\n' "$SYNTHETIC_VALUE" >&2; exit 249 ;;
      wrong-type) printf '/mandi-pulse/dispatcher/github-token\tString\n' ;;
      present) printf '/mandi-pulse/dispatcher/github-token\tSecureString\n' ;;
    esac ;;
  'cloudformation update-stack')
    if [[ "$*" == *ParameterValue=true* && "$FAIL_ENABLE" == yes ]]; then
      exit 253
    fi ;;
  'lambda invoke')
    [[ "$*" == *'--function-name mandi-pulse-dispatcher --cli-binary-format raw-in-base64-out'* ]]
    printf '%s\n' "$SMOKE_RESULT" > "${@: -1}" ;;
  'cloudformation deploy' | 'cloudformation wait' | 'cloudformation delete-stack') ;;
  *) exit 99 ;;
esac
"""


class DeployScriptTests(unittest.TestCase):
    def run_operator_command(self, *options, parameter="present", fail_enable=False, smoke_result=None):
        with tempfile.TemporaryDirectory() as directory:
            location = Path(directory)
            aws = location / "aws"
            aws.write_text(AWS_STUB, encoding="utf-8")
            aws.chmod(0o755)
            calls = location / "calls"
            env = os.environ | {
                "PATH": f"{location}{os.pathsep}{os.environ['PATH']}", "CALLS": str(calls),
                "SECRETS_CASE": parameter, "SYNTHETIC_VALUE": FAKE_TOKEN,
                "FAIL_ENABLE": "yes" if fail_enable else "no",
                "SMOKE_RESULT": json.dumps(smoke_result or {"http_class": "success"}),
            }
            result = subprocess.run(["bash", str(DEPLOY), *options], env=env,
                                    capture_output=True, text=True, timeout=10)
            commands = calls.read_text(encoding="utf-8").splitlines()
        for line in [*commands, result.stdout, result.stderr]:
            self.assertNotIn(FAKE_TOKEN, line)
        return result, commands

    def test_deploy_is_disabled_and_marker_opt_in_is_explicit(self):
        result, commands = self.run_operator_command("--deploy", "--capture-slot-marker")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(commands), 1)
        self.assertIn("SchedulesEnabled=false CaptureSlotInput=scheduled_slot_ist WatchdogSlotInput=", commands[0])

    def test_enable_checks_exact_secure_string_first(self):
        result, commands = self.run_operator_command("--enable")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([line.split()[:2] for line in commands], [
            ["ssm", "get-parameter"], ["cloudformation", "update-stack"], ["cloudformation", "wait"],
        ])
        self.assertIn("ParameterValue=true", commands[1])
        self.assertIn("--use-previous-template", commands[1])

    def test_missing_or_wrong_type_parameter_forces_all_schedules_disabled(self):
        for parameter in ("missing", "wrong-type"):
            with self.subTest(parameter=parameter):
                result, commands = self.run_operator_command("--enable", parameter=parameter)
                self.assertEqual(result.returncode, 1)
                self.assertIn("Cannot confirm", result.stderr)
                self.assertTrue(commands[0].startswith("ssm get-parameter"))
                self.assertIn("SchedulesEnabled,ParameterValue=false", commands[1])
                self.assertNotIn("ParameterValue=true", " ".join(commands))

    def test_enable_update_failure_restores_disabled_state(self):
        result, commands = self.run_operator_command("--enable", fail_enable=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("ParameterValue=true", commands[1])
        self.assertIn("ParameterValue=false", commands[2])

    def test_signed_manual_test_sends_only_target_and_utc_context(self):
        result, commands = self.run_operator_command("--test", "watchdog", EVENT["scheduled_time"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(commands), 1)
        self.assertIn('--payload {"target":"watchdog","scheduled_time":"2026-12-06T09:45:00Z"}', commands[0])

    def test_signed_manual_test_displays_accepted_run_even_when_logging_fails(self):
        invocation = {"http_class": "success", "run_id": 123, "log_error": "log_write_failed"}
        result, commands = self.run_operator_command("--test", "capture", smoke_result=invocation)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout.splitlines()[-1]), invocation)
        self.assertEqual(len(commands), 1)

    def test_delete_disables_first(self):
        result, commands = self.run_operator_command("--delete")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("ParameterValue=false", commands[0])
        self.assertIn("wait stack-update-complete", commands[1])
        self.assertIn("delete-stack", commands[2])
        self.assertIn("wait stack-delete-complete", commands[3])
