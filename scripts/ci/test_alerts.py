"""Offline checks for the Pages watchdog and capture issue lifecycle."""

import io
import json
import socket
import unittest
from datetime import datetime, timedelta
from http.client import BadStatusLine
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

from scripts.ci import alerts

SCHEDULE = ["07:15", "17:15"]
REPO = "example/mandi-pulse"
TIMESTAMPS_ONLY = {"schemaVersion": 1, "arrivalDate": "2026-12-02", "fetchedAt": "2026-12-02T02:01:00Z"}
RELEASE_ID = "a" * 64
BASE_PATH = f"data/v1/r/{RELEASE_ID}/"
PAGES_MANIFEST = {**TIMESTAMPS_ONLY, "releaseId": RELEASE_ID, "configRevision": "b" * 64,
                  "sourceUpdatedAt": None, "basePath": BASE_PATH, "cataloguePath": BASE_PATH + "catalogue.json"}
PAGES_CATALOGUE = {"schemaVersion": 1, "releaseId": RELEASE_ID, "configRevision": "b" * 64,
                   "states": [], "crops": [], "districts": [], "vehicles": [],
                   "rulesPath": "rules.json", "boundaryPath": "boundaries.geojson"}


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
                         {"schemaVersion": 2}, {"schemaVersion": True}, {"fetchedAt": "2026-12-02"},
                         {"sourceUpdatedAt": "2026-12-02T02:00:00+00:00"}, {"configRevision": ""},
                         {"releaseId": "../release", "basePath": "data/v1/r/../release/",
                          "cataloguePath": "data/v1/r/../release/catalogue.json"},
                         {"basePath": "data/v1/r/other/"}, {"cataloguePath": BASE_PATH + "../catalogue.json"}):
            with self.subTest(metadata=metadata), self.assertRaises(ValueError):
                alerts.assess_freshness({**PAGES_MANIFEST, **metadata}, ist("2026-12-02T11:15:00"), SCHEDULE)

    def test_manifest_requires_every_v1_field_even_nullable_source_timestamp(self):
        for field in PAGES_MANIFEST:
            manifest = {key: value for key, value in PAGES_MANIFEST.items() if key != field}
            with self.subTest(field=field), self.assertRaises((ValueError, KeyError)):
                alerts.assess_freshness(manifest, ist("2026-12-02T13:00:00"), SCHEDULE)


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

    def test_watchdog_reads_public_pages_and_hosted_capture_status_without_auth(self):
        self.http.side_effect = [
            response(PAGES_MANIFEST), response(PAGES_CATALOGUE),
            response({"workflow_runs": [{"id": 25, "status": "queued", "conclusion": None}]}),
            response([issue("data-stale")]), response({}),
        ]
        with patch("scripts.ci.alerts.utc_now", return_value=ist("2026-12-02T22:00:00")):
            alerts.watchdog(self.github)
        public, catalogue, public_run, *_ = self.requests()
        self.assertTrue(public.full_url.startswith(alerts.LATEST_URL + "?watchdog="))
        self.assertEqual(public.get_header("Cache-control"), "no-cache")
        self.assertIsNone(public.get_header("Authorization"))
        self.assertEqual(catalogue.full_url, f"https://deepakkmeena9414.github.io/mandi-pulse/{BASE_PATH}catalogue.json")
        self.assertIsNone(catalogue.get_header("Authorization"))
        self.assertIsNone(public_run.get_header("Authorization"))
        self.assertTrue(public_run.full_url.endswith(alerts.CAPTURE_RUNS + "?branch=main&per_page=1"))
        body = self.writes()[0][2]["body"]
        for fact in ("2026-12-02T17:15", "2026-12-02T07:31", "14.5 hours", "is queued", "Mumbai proxy"):
            self.assertIn(fact, body)

    def test_watchdog_still_reports_stale_pages_when_capture_status_is_unavailable(self):
        self.http.side_effect = [
            response(PAGES_MANIFEST), response(PAGES_CATALOGUE), http_error(403),
            response([issue("data-stale")]), response({}),
        ]
        with patch("scripts.ci.alerts.utc_now", return_value=ist("2026-12-02T22:00:00")):
            alerts.watchdog(self.github)
        self.assertIn("Latest run status unavailable", self.writes()[0][2]["body"])

    def test_watchdog_recovers_only_after_valid_manifest_and_catalogue(self):
        active = issue("data-stale")
        with patch("scripts.ci.alerts.utc_now", return_value=ist("2026-12-02T13:00:00")):
            for pages, error in (
                ([http_error(503)], HTTPError),
                ([response(TIMESTAMPS_ONLY)], ValueError),
                ([response(PAGES_MANIFEST), http_error(404)], HTTPError),
                ([response(PAGES_MANIFEST), io.BytesIO(b"<html>Pages error</html>")], ValueError),
                ([response(PAGES_MANIFEST), response({**PAGES_CATALOGUE, "releaseId": "other"})], ValueError),
            ):
                with self.subTest(error=error, pages=len(pages)):
                    self.http.reset_mock()
                    self.http.side_effect = [*pages, response([active])]
                    with self.assertRaises(error):
                        alerts.watchdog(self.github)
                    self.assertEqual(len(self.requests()), len(pages))
                    self.assertEqual(self.writes(), [])
            self.http.side_effect = [response(PAGES_MANIFEST), response(PAGES_CATALOGUE),
                                     response([active]), response([]), response({}), response({})]
            alerts.watchdog(self.github)
        self.assertIn("serving a fresh live capture", self.writes()[0][2]["body"])
        self.assertEqual(self.writes()[1][2]["state"], "closed")

    def test_capture_reports_attempt_and_failing_step_without_log_text(self):
        runs = {"workflow_runs": [self.run_record(12, "failure", attempt=2), self.run_record(11, "success")]}
        jobs = {"jobs": [{"steps": [{"name": alerts.LIVE_STEP, "conclusion": "success"},
                                   {"name": "Report the collection result", "conclusion": "failure"}]}]}
        self.http.side_effect = [response(runs), response(jobs), response([self.capture_issue(12, 2)]), response({})]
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
        replay = self.archive_jobs()
        live = {"jobs": [{"steps": [{"name": alerts.LIVE_STEP, "conclusion": "success"}]}]}
        self.http.side_effect = [response(runs), response({"jobs": []}), response(replay), response(live),
                                 response([self.capture_issue(12)]), response([]), response({}), response({})]
        alerts.capture_result(self.github, failed)
        self.assertIn("/runs/11/attempts/2", self.writes()[0][2]["body"])
        self.assertEqual(self.writes()[1][2]["state"], "closed")

    def test_archive_success_preserves_failure_during_queued_or_running_rerun(self):
        failed = self.run_record(12, "failure")
        older_live = self.run_record(11, "success")
        archive = self.run_record(13, "success")
        for status in ("queued", "in_progress"):
            with self.subTest(status=status):
                rerun = self.run_record(12, None, attempt=2, status=status)
                self.http.reset_mock()
                self.http.side_effect = [
                    response({"workflow_runs": [archive, rerun, older_live]}), response(failed),
                    response(self.archive_jobs()), response({"jobs": []}),
                    response([self.capture_issue(12)]), response({}),
                ]
                alerts.capture_result(self.github, archive)
                listing, previous, _, failed_jobs, *_ = self.requests()
                self.assertNotIn("status", parse_qs(urlsplit(listing.full_url).query))
                self.assertTrue(previous.full_url.endswith("/runs/12/attempts/1"))
                self.assertTrue(urlsplit(failed_jobs.full_url).path.endswith("/runs/12/attempts/1/jobs"))
                self.assertEqual(len(self.writes()), 1)
                self.assertIn("finished with `failure`", self.writes()[0][2]["body"])

    def test_unavailable_previous_rerun_attempt_leaves_issue_unchanged(self):
        archive = self.run_record(13, "success")
        runs = [archive, self.run_record(12, None, attempt=2, status="queued"), self.run_record(11, "success")]
        self.http.side_effect = [response({"workflow_runs": runs}), http_error(404)]
        with self.assertRaises(HTTPError):
            alerts.capture_result(self.github, archive)
        self.assertEqual(self.writes(), [])

    def test_delayed_live_success_cannot_close_newer_failure_missing_from_listing(self):
        older_live = self.run_record(11, "success")
        self.http.side_effect = [
            response({"workflow_runs": [older_live]}),
            response({"jobs": [{"steps": [{"name": alerts.LIVE_STEP, "conclusion": "success"}]}]}),
            response([self.capture_issue(12)]), response(self.run_record(12, "failure")),
        ]
        alerts.capture_result(self.github, older_live)
        self.assertTrue(self.requests()[-1].full_url.endswith("/runs/12/attempts/1"))
        self.assertEqual(self.writes(), [])

    def test_delayed_failure_cannot_replace_newer_failure_missing_from_listing(self):
        older_failure = self.run_record(11, "failure")
        self.http.side_effect = [
            response({"workflow_runs": [older_failure]}), response({"jobs": []}),
            response([self.capture_issue(12)]), response(self.run_record(12, "failure")),
        ]
        alerts.capture_result(self.github, older_failure)
        self.assertEqual(self.writes(), [])

    def test_success_without_capture_mode_metadata_leaves_issue_unchanged(self):
        success = self.run_record(13, "success")
        self.http.side_effect = [response({"workflow_runs": [success]}), response({"jobs": []})]
        with self.assertRaises(ValueError):
            alerts.capture_result(self.github, success)
        self.assertEqual(self.writes(), [])

    def test_historical_december_6_conflict_allows_newer_live_recovery(self):
        event = self.run_record(47957118094, "success", updated="2026-12-08T02:00:00Z")
        event.update(event="schedule", run_started_at="2026-12-08T01:45:00Z")
        prior = self.run_record(47950000000, "success", updated="2026-12-07T11:50:00Z")
        old = self.run_record(47691868251, "failure", updated="2026-12-06T19:31:00Z")
        old.update(event="schedule", head_sha="42137bd")
        active = self.capture_issue(old["id"])
        active["body"] += "\n<!-- capture-scope: daily 2026-12-07 -->"
        prefix = f"/repos/{REPO}/issues/7"
        recovery = ("A live capture succeeded. "
                    f"[Capture run]({self.github.web}/actions/runs/{event['id']}/attempts/1).")
        for open_issue in (False, True):
            with self.subTest(open_issue=open_issue):
                self.http.reset_mock()
                recovery_replies = [response([active] if open_issue else [])]
                if open_issue:
                    recovery_replies.extend((response([]), response({}), response({})))
                self.http.side_effect = [
                    response({"workflow_runs": [event, prior, old]}),
                    response(self.outcome_jobs("success", "daily 2026-12-08")),
                    response(self.outcome_jobs("success", "daily 2026-12-07")),
                    response(self.conflicting_jobs()), *recovery_replies, response([]),
                ]
                alerts.capture_result(self.github, event)
                self.assertTrue(urlsplit(self.requests()[3].full_url).path.endswith("/47691868251/attempts/1/jobs"))
                self.assertEqual(self.writes(), [
                    ("POST", f"{prefix}/comments", {"body": recovery}),
                    ("PATCH", prefix, {"state": "closed", "state_reason": "completed"}),
                ] if open_issue else [])

    def test_historical_conflict_with_successful_run_requires_scope_agreement(self):
        old = self.run_record(12, "success")
        noop = self.run_record(13, "success")
        invalid_slot = "slot 0001-01-01T00:00:00+05:30"
        for success_scope, failure_scope, scoped in (
            ("daily 2026-12-07", "daily 2026-12-07", True),
            ("daily 2026-12-07", "daily 2026-12-06", False),
            (invalid_slot, invalid_slot, False),
        ):
            with self.subTest(success_scope=success_scope, failure_scope=failure_scope):
                self.http.reset_mock()
                self.http.side_effect = [
                    response({"workflow_runs": [noop, old]}), response(self.outcome_jobs("no-op")),
                    response(self.conflicting_jobs(success_scope=success_scope, failure_scope=failure_scope)),
                    response([]), response({}), response({}),
                ]
                alerts.capture_result(self.github, noop)
                if scoped:
                    self.assertEqual(self.writes(), [])
                    self.assertTrue(urlsplit(self.requests()[-1].full_url).path.endswith("/issues"))
                else:
                    [(method, path, payload)] = self.writes()
                    self.assertEqual((method, path), ("POST", f"/repos/{REPO}/issues"))
                    self.assertIn("/runs/12/attempts/1) finished with `failure`", payload["body"])
                    self.assertIn("Conflicting capture outcomes", payload["body"])
                    self.assertNotIn("capture-scope", payload["body"])

    def test_historical_daily_conflict_opens_then_later_live_success_closes(self):
        old = self.run_record(12, "failure", updated="2026-12-06T19:31:00Z")
        noop = self.run_record(13, "success", updated="2026-12-07T10:46:00Z")
        live = self.run_record(14, "success", updated="2026-12-08T02:00:00Z")
        live.update(event="schedule", run_started_at="2026-12-08T01:45:00Z")
        self.http.side_effect = [
            response({"workflow_runs": [noop, old]}), response(self.outcome_jobs("no-op")),
            response(self.conflicting_jobs()), response([]), response({}), response({}),
        ]
        alerts.capture_result(self.github, noop)
        [(method, path, created)] = self.writes()
        prefix = f"/repos/{REPO}/issues"
        self.assertEqual((method, path, created["labels"]), ("POST", prefix, ["capture-failed"]))
        self.assertIn("<!-- capture-scope: daily 2026-12-07 -->", created["body"])

        active = {**issue("capture-failed"), "body": created["body"]}
        self.http.reset_mock()
        self.http.side_effect = [
            response({"workflow_runs": [live, noop, old]}),
            response(self.outcome_jobs("success", "daily 2026-12-08")), response(self.outcome_jobs("no-op")),
            response(self.conflicting_jobs()), response([active]), response([]), response({}), response({}),
        ]
        alerts.capture_result(self.github, live)
        recovery = f"A live capture succeeded. [Capture run]({self.github.web}/actions/runs/14/attempts/1)."
        self.assertEqual(self.writes(), [
            ("POST", f"{prefix}/7/comments", {"body": recovery}),
            ("PATCH", f"{prefix}/7", {"state": "closed", "state_reason": "completed"}),
        ])

    def test_historical_archive_recovery_conflict_stays_out_of_live_alerts(self):
        archive_run = {**self.run_record(12, "success"), "event": "workflow_dispatch"}
        noop = self.run_record(13, "success")
        archive = self.archive_jobs()
        archive["jobs"][0]["steps"].extend([
            {"name": "Capture outcome verified-recovery", "conclusion": "success"},
            {"name": "Capture outcome success daily 2026-12-07", "conclusion": "success"},
        ])
        self.http.side_effect = [
            response({"workflow_runs": [noop, archive_run]}), response(self.outcome_jobs("no-op")),
            response(archive), response([]), response({}), response({}),
        ]
        alerts.capture_result(self.github, noop)
        self.assertEqual(self.writes(), [])
        self.assertEqual(len(self.requests()), 3)

    def test_historical_partial_slot_conflict_delegates_to_source_watchdog(self):
        partial = self.run_record(12, "failure")
        noop = self.run_record(13, "success")
        scope = "slot 2026-12-02T15:15:00+05:30"
        steps = [
            {"name": alerts.SLOT_LIVE_STEP, "conclusion": "success"},
            {"name": alerts.SAVED_BUNDLE, "conclusion": "success"},
            {"name": f"Capture outcome success {scope}", "conclusion": "success"},
            {"name": f"Capture outcome failure {scope}", "conclusion": "failure"},
        ]
        self.http.side_effect = [
            response({"workflow_runs": [noop, partial]}), response(self.outcome_jobs("no-op")),
            response({"jobs": [{"steps": steps}]}), response([]), response({}), response({}),
        ]
        with patch.object(alerts, "summary") as summary:
            alerts.capture_result(self.github, noop, slot_mode=True)
        self.assertEqual(self.writes(), [])
        summary.assert_called_once_with(f"{scope} saved partial health. The watchdog owns the source deadline incidents.")

    def test_conflicting_event_attempt_raises_even_with_newer_success(self):
        event = {**self.run_record(12, "failure"), "event": "schedule"}
        newer = self.run_record(13, "success")
        replies = {
            "/actions/workflows/capture.yml/runs": {"workflow_runs": [newer, event]},
            "/actions/runs/13/attempts/1/jobs": {"jobs": [{"steps": [
                {"name": alerts.LIVE_STEP, "conclusion": "success"},
            ]}]},
            "/actions/runs/12/attempts/1/jobs": self.conflicting_jobs(),
            "/issues": [],
        }

        def reply(request, **kwargs):
            path = urlsplit(request.full_url).path.removeprefix(f"/repos/{REPO}")
            return response(replies[path])

        self.http.side_effect = reply
        with self.assertRaisesRegex(ValueError, "Conflicting capture outcomes"):
            alerts.capture_result(self.github, event)
        self.assertEqual(self.writes(), [])

    def test_startup_failure_without_jobs_still_alerts(self):
        failed = self.run_record(15, "startup_failure")
        self.http.side_effect = [response({"workflow_runs": []}),
                                 http_error(404), response([self.capture_issue(15)]), response({})]
        alerts.capture_result(self.github, failed)
        self.assertIn("Unavailable in job metadata", self.writes()[0][2]["body"])

    def test_explicit_noop_does_not_hide_slot_failure(self):
        scope = "slot 2026-12-02T15:15:00+05:30"
        failed = self.run_record(12, "failure")
        noop = self.run_record(13, "success")
        self.http.side_effect = [
            response({"workflow_runs": [noop, failed]}), response(self.outcome_jobs("no-op")),
            response(self.outcome_jobs("failure", scope)), response([self.capture_issue(12)]), response({}),
        ]
        alerts.capture_result(self.github, noop)
        self.assertEqual(len(self.writes()), 1)
        self.assertIn(scope, self.writes()[0][2]["body"])

    def test_daily_mode_fallback_noop_has_no_incident(self):
        for number in (16, 22):
            with self.subTest(run=number):
                self.http.reset_mock()
                noop = self.run_record(number, "success")
                self.http.side_effect = [
                    response({"workflow_runs": [noop]}), response(self.outcome_jobs("no-op")),
                ]
                alerts.capture_result(self.github, noop)
                self.assertEqual(self.writes(), [])

    def test_noop_rerun_keeps_preceding_failure_visible(self):
        scope = "slot 2026-12-02T15:15:00+05:30"
        failed = self.run_record(12, "failure")
        noop = self.run_record(12, "success", attempt=2, updated="2026-12-02T12:20:00Z")
        self.http.side_effect = [
            response({"workflow_runs": [noop]}), response(self.outcome_jobs("no-op")),
            response(failed), response(self.outcome_jobs("failure", scope)),
            response([self.capture_issue(12)]), response({}),
        ]
        alerts.capture_result(self.github, noop)
        self.assertEqual(len(self.writes()), 1)
        self.assertIn("/runs/12/attempts/1", self.writes()[0][2]["body"])

    def test_successful_slot_rerun_closes_incident_despite_older_unrelated_failure(self):
        scope = "slot 2026-12-02T21:15:00+05:30"
        earlier_scope = "slot 2026-12-02T15:15:00+05:30"
        failure = self.run_record(12, "failure")
        rerun = self.run_record(12, "success", attempt=2, updated="2026-12-02T12:30:00Z")
        older = self.run_record(11, "failure")
        active = self.capture_issue(12)
        active["body"] += f"\n<!-- capture-scope: {scope} -->"

        def reply(request, **kwargs):
            path = urlsplit(request.full_url).path
            if path.endswith("/capture.yml/runs"):
                return response({"workflow_runs": [rerun, older]})
            if path.endswith("/12/attempts/2/jobs"):
                return response(self.outcome_jobs("success", scope))
            if path.endswith("/11/attempts/1/jobs"):
                return response(self.outcome_jobs("failure", earlier_scope))
            if path.endswith("/12/attempts/1"):
                return response(failure)
            if path.endswith("/issues") and request.method == "GET":
                return response([active])
            if path.endswith("/issues/7/comments"):
                return response([] if request.method == "GET" else {})
            if path.endswith("/issues/7") and request.method == "PATCH":
                return response({})
            self.fail(f"Unexpected request: {request.method} {path}")

        self.http.side_effect = reply
        alerts.capture_result(self.github, rerun)
        writes = self.writes()
        self.assertEqual([method for method, _, _ in writes], ["POST", "PATCH"])
        self.assertIn("/runs/12/attempts/2", writes[0][2]["body"])
        self.assertEqual(writes[1][2]["state"], "closed")

    def test_only_matching_verified_live_slot_success_closes_incident(self):
        scope = "slot 2026-12-02T15:15:00+05:30"
        success = self.run_record(14, "success")
        failed = self.run_record(12, "failure")
        active = self.capture_issue(12)
        active["body"] += f"\n<!-- capture-scope: {scope} -->"
        for outcome, recovery_scope, closes in (
            ("verified-recovery", scope, False),
            ("success", "daily 2026-12-02", False),
            ("success", "slot 2026-12-02T21:15:00+05:30", False),
            ("success", scope, True),
        ):
            with self.subTest(outcome=outcome, recovery_scope=recovery_scope):
                self.http.reset_mock()
                def reply(request, **kwargs):
                    path = urlsplit(request.full_url).path
                    if path.endswith("/capture.yml/runs"):
                        return response({"workflow_runs": [success, failed]})
                    if path.endswith("/14/attempts/1/jobs"):
                        return response(self.outcome_jobs(outcome, recovery_scope))
                    if path.endswith("/12/attempts/1/jobs"):
                        return response(self.outcome_jobs("failure", scope))
                    if path.endswith("/issues") and request.method == "GET":
                        return response([active])
                    return response([] if request.method == "GET" else {})
                self.http.side_effect = reply
                alerts.capture_result(self.github, success)
                self.assertEqual(any(payload.get("state") == "closed" for _, _, payload in self.writes()), closes)

    @staticmethod
    def outcome_jobs(outcome, scope=""):
        return {"jobs": [{"steps": [{"name": f"Capture outcome {outcome} {scope}".rstrip(),
                                     "conclusion": "failure" if outcome == "failure" else "success"}]}]}

    @staticmethod
    def conflicting_jobs(*, success_scope="daily 2026-12-07", failure_scope="daily 2026-12-07"):
        return {"jobs": [{"steps": [
            {"name": alerts.LIVE_STEP, "conclusion": "success"},
            {"name": f"Capture outcome success {success_scope}", "conclusion": "success"},
            {"name": f"Capture outcome failure {failure_scope}", "conclusion": "failure"},
        ]}]}

    def capture_issue(self, run_id, attempt=1):
        return issue("capture-failed", f"[Capture run]({self.github.web}/actions/runs/{run_id}/attempts/{attempt})")

    @staticmethod
    def archive_jobs():
        return {"jobs": [{"steps": [{"name": alerts.LIVE_STEP, "conclusion": "skipped"},
                                   {"name": alerts.ARCHIVE_STEP, "conclusion": "success"}]}]}

    @staticmethod
    def run_record(number, conclusion, attempt=1, updated=None, status="completed"):
        return {"id": number, "run_attempt": attempt, "conclusion": conclusion, "status": status,
                "updated_at": updated or f"2026-12-02T12:{number:02d}:00Z",
                "head_repository": {"full_name": REPO}}


class MainTests(unittest.TestCase):
    def test_error_line_names_exception_and_reports_safe_details(self):
        unavailable = HTTPError("https://user:fixture-token@example.test/", 503, "fixture response", None,
                                io.BytesIO(b"fixture response"))
        self.addCleanup(unavailable.close)
        diagnostic_cases = (
            (alerts.ConflictingCaptureOutcomes("Conflicting capture outcomes"), "Conflicting capture outcomes"),
            (unavailable, "HTTP 503"),
            (json.JSONDecodeError("Expecting value", "fixture response", 0), "Invalid JSON at line 1, column 1"),
            (BadStatusLine("fixture response"), "Check the manifest, configuration and GitHub API availability."),
            (URLError("https://user:fixture-token@example.test/"),
             "Check the manifest, configuration and GitHub API availability."),
        )
        environment = {"GITHUB_API_URL": "https://api.example", "GITHUB_SERVER_URL": "https://github.example",
                       "GITHUB_REPOSITORY": REPO, "GITHUB_TOKEN": "fixture-token", "GITHUB_EVENT_PATH": "event.json"}
        for error, message in diagnostic_cases:
            with (self.subTest(error=type(error).__name__), patch.dict("os.environ", environment, clear=True),
                  patch("sys.argv", ["alerts", "capture-result"]), patch("sys.stderr", new_callable=io.StringIO) as stderr,
                  patch.object(alerts, "read_json", return_value={"workflow_run": {}}),
                  patch.object(alerts, "capture_result", side_effect=error)):
                self.assertEqual(alerts.main(), 1)
                self.assertEqual(stderr.getvalue(), f"Ops alert check failed. {type(error).__name__}: {message}\n")


if __name__ == "__main__":
    unittest.main()
