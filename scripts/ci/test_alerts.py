"""Offline checks for the Pages watchdog and capture issue lifecycle."""

import io
import json
import socket
import unittest
from datetime import datetime, timedelta
from urllib.error import HTTPError
from urllib.parse import urlsplit
from unittest.mock import patch

from scripts.ci import alerts

SCHEDULE = ["07:15", "17:15"]
REPO = "example/mandi-pulse"
PAGES_MANIFEST = {"schemaVersion": 1, "arrivalDate": "2026-12-02", "fetchedAt": "2026-12-02T02:01:00Z"}


def setUpModule():
    for attribute in ("socket", "create_connection", "getaddrinfo"):
        guard = patch.object(socket, attribute, side_effect=AssertionError("Network disabled in tests"))
        guard.start()
        unittest.addModuleCleanup(guard.stop)


def ist(value):
    return datetime.fromisoformat(value + "+05:30")


def http_error(code):
    return HTTPError("https://api.example", code, "fixture", None, None)


def response(value):
    return io.BytesIO(json.dumps(value).encode())


def issue(label, body="old status"):
    return {"number": 7, "user": {"login": alerts.BOT},
            "body": f"<!-- mandi-pulse:{label} -->\n\n{body}"}


class FreshnessTests(unittest.TestCase):
    def test_fresh_and_overdue_at_evening_grace_boundary(self):
        before = alerts.assess_freshness(PAGES_MANIFEST, ist("2026-12-02T21:14:59"), SCHEDULE)
        self.assertFalse(before.stale)
        self.assertEqual(before.expected, ist("2026-12-02T07:15:00"))
        after = alerts.assess_freshness(PAGES_MANIFEST, ist("2026-12-02T21:15:00"), SCHEDULE)
        self.assertTrue(after.stale)
        self.assertEqual(after.expected, ist("2026-12-02T17:15:00"))
        self.assertEqual(after.age, timedelta(hours=13, minutes=44))

    def test_midnight_rollover_and_morning_grace_boundary(self):
        evening = {**PAGES_MANIFEST, "fetchedAt": "2026-12-02T11:45:00Z"}
        for day_time in ("2026-12-02T23:59:59", "2026-12-03T00:00:00", "2026-12-03T11:14:59"):
            result = alerts.assess_freshness(evening, ist(day_time), SCHEDULE)
            self.assertEqual(result.expected, ist("2026-12-02T17:15:00"))
            self.assertFalse(result.stale)
        result = alerts.assess_freshness(evening, ist("2026-12-03T11:15:00"), SCHEDULE)
        self.assertEqual(result.expected, ist("2026-12-03T07:15:00"))
        self.assertTrue(result.stale)

    def test_late_backfill_and_seed_are_stale(self):
        for metadata in ({"arrivalDate": "2026-12-01"}, {"captureKind": "seed"}):
            result = alerts.assess_freshness({**PAGES_MANIFEST, **metadata}, ist("2026-12-02T11:15:00"), SCHEDULE)
            self.assertTrue(result.stale)

    def test_future_invalid_schema_or_inconsistent_date_is_rejected(self):
        for metadata in ({"fetchedAt": "2026-12-02T06:00:00Z"}, {"arrivalDate": "2026-12-03"},
                         {"schemaVersion": 2}, {"fetchedAt": "2026-12-02"}):
            with self.subTest(metadata=metadata), self.assertRaises(ValueError):
                alerts.assess_freshness({**PAGES_MANIFEST, **metadata}, ist("2026-12-02T11:15:00"), SCHEDULE)


class GitHubTests(unittest.TestCase):
    def setUp(self):
        self.github = alerts.GitHub("https://api.example", "https://github.example", REPO, "fixture-token")
        self.http = self.enterContext(patch("scripts.ci.alerts.urlopen"))

    def requests(self):
        return [call.args[0] for call in self.http.call_args_list]

    def writes(self):
        return [(request.method, urlsplit(request.full_url).path, json.loads(request.data))
                for request in self.requests() if request.method != "GET"]

    def test_create_label_and_issue_and_ignore_manual_and_pr(self):
        manual = {**issue("data-stale"), "user": {"login": "person"}}
        pr = {**issue("data-stale"), "pull_request": {}}
        self.http.side_effect = [response([manual, pr]), http_error(404), response({}), response({})]
        self.github.reconcile("data-stale", "Overdue", incident="schedule missed")
        prefix = f"/repos/{REPO}"
        self.assertEqual(self.writes(), [
            ("POST", f"{prefix}/labels", {"name": "data-stale", "color": "b60205"}),
            ("POST", f"{prefix}/issues", {"title": "Overdue", "labels": ["data-stale"],
                                          "body": issue("data-stale", "schedule missed")["body"]}),
        ])
        self.assertTrue(all(request.get_header("Authorization") == "Bearer fixture-token"
                            for request in self.requests()))

    def test_update_same_issue_and_repeated_delivery_is_no_op(self):
        self.http.side_effect = [response([issue("capture-failed")]), response({}),
                                 response([issue("capture-failed", "new run")])]
        for _ in range(2):
            self.github.reconcile("capture-failed", "Failure", incident="new run")
        self.assertEqual(self.writes(), [("PATCH", f"/repos/{REPO}/issues/7",
                                         {"body": issue("capture-failed", "new run")["body"]})])

    def test_comment_and_close_retry_after_patch_fails(self):
        active = issue("capture-failed")
        comment = {"body": "Recovered", "user": {"login": alerts.BOT}}
        self.http.side_effect = [response([active]), response([]), response({}), http_error(500),
                                 response([active]), response([comment]), response({}), response([])]
        with self.assertRaises(HTTPError):
            self.github.reconcile("capture-failed", "Failure", incident=None, recovery="Recovered")
        for _ in range(2):
            self.github.reconcile("capture-failed", "Failure", incident=None, recovery="Recovered")
        prefix = f"/repos/{REPO}/issues/7"
        close = ("PATCH", prefix, {"state": "closed", "state_reason": "completed"})
        self.assertEqual(self.writes(), [("POST", f"{prefix}/comments", {"body": "Recovered"}), close, close])

    def test_watchdog_fetches_pages_without_auth_and_runner_status_falls_back(self):
        self.http.side_effect = [
            response(PAGES_MANIFEST), http_error(403),
            response({"workflow_runs": [{"id": 25, "status": "queued", "conclusion": None}]}),
            response([issue("data-stale")]), response({}),
        ]
        with patch("scripts.ci.alerts.utc_now", return_value=ist("2026-12-02T22:00:00")):
            alerts.watchdog(self.github)
        public, runner_api, public_run, *_ = self.requests()
        self.assertTrue(public.full_url.startswith(alerts.LATEST_URL + "?watchdog="))
        self.assertEqual(public.get_header("Cache-control"), "no-cache")
        self.assertIsNone(public.get_header("Authorization"))
        self.assertIsNone(public_run.get_header("Authorization"))
        self.assertEqual(runner_api.get_header("Authorization"), "Bearer fixture-token")
        body = self.writes()[0][2]["body"]
        for fact in ("2026-12-02T17:15", "2026-12-02T07:31", "14.5 hours", "is queued", "Wake the Mac"):
            self.assertIn(fact, body)

    def test_watchdog_recovers_only_after_a_fresh_manifest(self):
        self.http.side_effect = [http_error(503), response(PAGES_MANIFEST), response([issue("data-stale")]),
                                 response([]), response({}), response({})]
        with patch("scripts.ci.alerts.utc_now", return_value=ist("2026-12-02T13:00:00")):
            with self.assertRaises(HTTPError):
                alerts.watchdog(self.github)
            self.assertEqual(self.writes(), [])
            alerts.watchdog(self.github)
        self.assertIn("serving a fresh live capture", self.writes()[0][2]["body"])
        self.assertEqual(self.writes()[1][2]["state"], "closed")

    def test_capture_reports_attempt_and_failing_step_without_log_text(self):
        runs = {"workflow_runs": [self.run_record(12, "failure", attempt=2), self.run_record(11, "success")]}
        jobs = {"jobs": [{"steps": [{"name": alerts.LIVE_STEP, "conclusion": "success"},
                                   {"name": "Report the collection result", "conclusion": "failure"}]}]}
        self.http.side_effect = [response(runs), response(jobs), response([issue("capture-failed")]), response({})]
        alerts.capture_result(self.github, runs["workflow_runs"][0])
        self.assertTrue(self.requests()[1].full_url.split("?")[0].endswith("/12/attempts/2/jobs"))
        body = self.writes()[0][2]["body"]
        self.assertIn("/actions/runs/12/attempts/2", body)
        self.assertIn("Report the collection result", body)
        self.assertIn(alerts.LIVE_STEP, body)

    def test_capture_closes_after_latest_live_success_even_when_rerun_finishes_later(self):
        # The triggering failure is older than both a live rerun and an archive-only recovery.
        failed = self.run_record(12, "failure")
        rerun = self.run_record(11, "success", attempt=2, updated="2026-12-02T12:30:00Z")
        replay_run = self.run_record(13, "success", updated="2026-12-02T12:45:00Z")
        runs = {"workflow_runs": [replay_run, failed, rerun]}
        replay = {"jobs": [{"steps": [{"name": alerts.LIVE_STEP, "conclusion": "skipped"}]}]}
        live = {"jobs": [{"steps": [{"name": alerts.LIVE_STEP, "conclusion": "success"}]}]}
        self.http.side_effect = [response(runs), response(replay), response(live),
                                 response([issue("capture-failed")]), response([]), response({}), response({})]
        alerts.capture_result(self.github, failed)
        self.assertIn("/runs/11/attempts/2", self.writes()[0][2]["body"])
        self.assertEqual(self.writes()[1][2]["state"], "closed")

    def test_startup_failure_without_jobs_still_alerts(self):
        failed = self.run_record(15, "startup_failure")
        self.http.side_effect = [response({"workflow_runs": []}),
                                 http_error(404), response([issue("capture-failed")]), response({})]
        alerts.capture_result(self.github, failed)
        self.assertIn("Unavailable in job metadata", self.writes()[0][2]["body"])

    @staticmethod
    def run_record(number, conclusion, attempt=1, updated=None):
        return {"id": number, "run_attempt": attempt, "conclusion": conclusion,
                "updated_at": updated or f"2026-12-02T12:{number:02d}:00Z",
                "head_repository": {"full_name": REPO}}


if __name__ == "__main__":
    unittest.main()
