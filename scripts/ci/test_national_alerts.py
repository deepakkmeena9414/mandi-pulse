"""Offline MP-48 fixtures using the reviewed clock and synthetic GitHub and Pages responses."""

import gzip
import json
import subprocess
import unittest
from collections import Counter
from datetime import timedelta
from unittest.mock import Mock, patch
from tempfile import TemporaryDirectory
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import test_alerts as legacy

from pipeline.codec import digest, encode, timestamp
from scripts.ci import alerts

setUpModule = legacy.setUpModule
NOW = legacy.ist("2026-12-07T07:25:00")
MORNING = legacy.ist("2026-12-07T06:15:00")
SCHEDULE = alerts.Schedule()


def capture_run(slot=MORNING, status="queued", run_id=123, title=None, **fields):
    key = slot.isoformat(timespec="seconds")
    return {
        "id": run_id, "run_attempt": 1, "head_branch": "main", "event": "workflow_dispatch",
        "display_title": title or f"Capture mandi data {key}", "status": status,
        "created_at": (slot + timedelta(seconds=4)).isoformat(),
        "head_repository": {"full_name": legacy.REPO}, **fields,
    }


def attempt(slot=MORNING, source="historical", *, at=None, status="ok", reason=None, rows=1000):
    target = slot.date() - (alerts.DAY if source == "historical" else timedelta())
    return {
        "slot": slot.isoformat(timespec="seconds"), "purpose": "due",
        "targetDate": str(target), "sourceId": source,
        "attemptedAt": (at or slot + timedelta(minutes=2)).isoformat(),
        "sourceUpdatedAt": slot.replace(hour=5, minute=4).isoformat(),
        "receiptSha256": "a" * 64, "expectedRows": rows, "receivedRows": rows,
        "status": status, "reason": reason,
    }


class NationalHistoryTests(unittest.TestCase):
    def setUp(self):
        self.github = alerts.GitHub("https://api.example", "https://github.example", legacy.REPO, "fixture-token")
        self.http = self.enterContext(patch.object(alerts, "urlopen"))
        self.summary = self.enterContext(patch.object(alerts, "summary"))

    def reads(self):
        return [call.args[0] for call in self.http.call_args_list]

    def capture_signals(self, fixture, *, total=None, checked_at=NOW):
        self.http.side_effect = [
            legacy.response({"workflow_runs": fixture, "total_count": len(fixture) if total is None else total}),
            legacy.response({"workflow_runs": [], "total_count": 0}),
        ]
        signals, detail = alerts.delivery_signals(self.github, SCHEDULE, checked_at, True)
        return [item for item in signals if item.path == "capture.yml 06:15"], detail[MORNING.isoformat()]

    def test_queued_and_running_prove_delivery_without_public_marker(self):
        for status, words in (("queued", "Actions queue wait"), ("in_progress", "Runner in progress")):
            with self.subTest(status=status):
                signals, message = self.capture_signals([capture_run(status=status)])
                self.assertEqual(len(signals), 1)
                self.assertTrue(signals[0].healthy)
                self.assertIn(words, message)
                gaps = alerts.source_signals(SCHEDULE, NOW, [], None, None, {MORNING.isoformat(): message})
                self.assertIn(words, next(item for item in gaps if item.label == "historical-final").message)
        expected = {
            "/repos/example/mandi-pulse/actions/workflows/capture.yml/runs",
            "/repos/example/mandi-pulse/actions/workflows/freshness-watchdog.yml/runs",
        }
        self.assertEqual({urlsplit(item.full_url).path for item in self.reads()}, expected)
        for request in self.reads():
            query = parse_qs(urlsplit(request.full_url).query)
            self.assertEqual(query["event"], ["workflow_dispatch"])
            self.assertEqual(query["branch"], ["main"])
            self.assertEqual(query["per_page"], ["100"])
            self.assertIn("..", query["created"][0])
            self.assertEqual(request.get_header("Authorization"), "Bearer fixture-token")

    def test_missing_primary_after_grace_even_with_fresh_fallback(self):
        clock, message = self.capture_signals([capture_run(title=f"Capture mandi data {MORNING.isoformat()} extra")])
        self.assertFalse(clock[0].healthy)
        self.assertIn("missing after grace", message)
        latest = alerts.source_signals(SCHEDULE, NOW, [attempt()], MORNING.date() - alerts.DAY,
                                       NOW, {MORNING.isoformat(): message})
        self.assertTrue(next(item for item in latest if item.label == "historical-final").healthy)

    def test_missing_before_grace_does_not_open_clock_incident(self):
        results, detail = self.capture_signals([capture_run(slot=MORNING - alerts.DAY)],
                                               checked_at=legacy.ist("2026-12-07T07:14:59"))
        self.assertTrue(all(result.healthy for result in results))
        self.assertIn("within grace", detail)

    def test_incomplete_unavailable_and_duplicate_run_lookup_is_unknown(self):
        for fixture, total in (([], 1), ([capture_run()], 501), ([capture_run()] * 2, 2)):
            with self.subTest(total=total):
                signals, message = self.capture_signals(fixture, total=total)
                self.assertEqual(signals, [])
                self.assertIn("unknown", message)
        self.http.side_effect = [
            legacy.http_error(503), legacy.response({"workflow_runs": [], "total_count": 0}),
        ]
        signals, delivery = alerts.delivery_signals(self.github, SCHEDULE, NOW, True)
        self.assertFalse(any(signal.path.startswith("capture.yml ") for signal in signals))
        self.assertIn("unknown", delivery[MORNING.isoformat()])

    def test_clock_disabled_skips_all_delivery_queries(self):
        self.assertEqual(alerts.delivery_signals(self.github, SCHEDULE, NOW, False), ([], {}))
        self.http.assert_not_called()
        self.summary.assert_called_once_with("primary clock not activated")

    def test_pagination_requires_complete_coverage(self):
        records = [capture_run(run_id=number) for number in range(101)]
        self.http.side_effect = [
            legacy.response({"workflow_runs": records[:100], "total_count": 101}),
            legacy.response({"workflow_runs": records[100:], "total_count": 101}),
        ]
        actual = alerts.run_listing(self.github, "capture.yml", "workflow_dispatch", MORNING, NOW)
        self.assertEqual(actual, records)
        self.assertEqual(parse_qs(urlsplit(self.reads()[-1].full_url).query)["page"], ["2"])

    def test_bad_pointer_and_transient_failure_are_different(self):
        manifest = legacy.PAGES_MANIFEST
        health = {"schemaVersion": 1, "lastComplete": {**manifest, "releaseId": "b" * 64}}
        self.http.side_effect = [legacy.response(manifest), legacy.response(legacy.PAGES_CATALOGUE),
                                 legacy.response(manifest), legacy.response(health)]
        with self.assertRaises(alerts.BadPointer):
            alerts.read_public(1, NOW)
        self.assertTrue(all(request.get_header("Authorization") is None for request in self.reads()))
        self.http.side_effect = [legacy.http_error(503)]
        with self.assertRaises(alerts.HTTPError):
            alerts.read_public(1, NOW)

    def test_bad_pointer_creates_publish_issue_while_clock_disabled(self):
        github = Mock(wraps=self.github)
        with patch.object(alerts, "read_public", side_effect=alerts.BadPointer("bad release")):
            github.open_issue.return_value = None
            github.apply_issue.return_value = None
            alerts.run_watchdog(github, NOW, clock_active=False, slot_mode=False, national=False)
        label, _, _, incident, _ = github.apply_issue.call_args.args
        self.assertEqual(label, "pages-publish")
        self.assertIn("bad public pointer", incident)
        github.request.assert_not_called()

    def test_pilot_noop_replay_or_backfill_cannot_prove_live_recovery(self):
        run = capture_run(slot=MORNING, status="completed", conclusion="success",
                          run_started_at="2026-12-07T06:16:00+05:30", updated_at=NOW.isoformat())
        current = {**legacy.PAGES_MANIFEST, "arrivalDate": "2026-12-07", "fetchedAt": "2026-12-07T01:50:00Z"}
        for outcome, day in (("no-op", "2026-12-07"), ("verified-recovery", "2026-12-07"),
                             ("success", "2026-12-06"), ("success", "2026-12-07")):
            with self.subTest(outcome=outcome, day=day):
                manifest = {**current, "arrivalDate": day}
                fresh = alerts.assess_freshness(manifest, NOW + timedelta(hours=4), alerts.pilot_times(SCHEDULE))
                steps = [{"name": f"Capture outcome {outcome}" + (f" daily {day}" if outcome == "success" else ""),
                          "conclusion": "success"},
                         {"name": alerts.LIVE_STEP, "conclusion": "success"}]
                with (patch.object(alerts, "run_listing", side_effect=[[], [run]]),
                      patch.object(alerts, "capture_steps", return_value=steps)):
                    verified, _ = alerts.pilot_run_evidence(self.github, fresh, NOW + timedelta(hours=4))
                self.assertEqual(verified, outcome == "success" and day == "2026-12-07")

    def test_slot_archive_publication_cannot_clear_live_incident(self):
        archive = capture_run(status="completed", display_title="Capture mandi data (manual)",
                              updated_at=NOW.isoformat())
        archive_steps = [{"name": alerts.SLOT_ARCHIVE_STEP, "conclusion": "success"},
                         {"name": "Confirm capture bundle saved", "conclusion": "success"}]
        for runs, expected in (([archive], False), (None, False), ([], True)):
            with (patch.object(alerts, "run_listing", return_value=runs),
                  patch.object(alerts, "capture_steps", return_value=archive_steps)):
                self.assertEqual(alerts.live_publication_verified(self.github, MORNING, NOW), expected)

    def test_pilot_delayed_cron_is_reported_and_noop_is_ignored(self):
        checked = legacy.ist("2026-12-07T06:00:00")
        fetch = {**legacy.PAGES_MANIFEST, "arrivalDate": "2026-12-07", "fetchedAt": "2026-12-06T23:15:00Z"}
        fresh = alerts.assess_freshness(fetch, checked, alerts.pilot_times(SCHEDULE))
        delayed = capture_run(legacy.ist("2026-12-07T04:25:00"), status="completed", event="schedule",
                              conclusion="success", run_started_at="2026-12-07T04:30:00+05:30",
                              updated_at="2026-12-07T05:02:00+05:30")
        noop = {**delayed, "id": 124, "created_at": "2026-12-07T05:15:00+05:30"}
        run_steps = [{"name": alerts.LIVE_STEP, "conclusion": "success"},
                     {"name": "Capture outcome success daily 2026-12-07", "conclusion": "success"}]
        with (patch.object(alerts, "run_listing", side_effect=[[noop, delayed], []]),
              patch.object(alerts, "capture_steps", side_effect=[
                  [{"name": "Capture outcome no-op", "conclusion": "success"}], run_steps,
              ])):
            verified, detail = alerts.pilot_run_evidence(self.github, fresh, checked)
        self.assertTrue(verified)
        self.assertIn("run 123", detail)
        self.assertIn("queue delay", detail)
        self.assertIn("after the preceding pilot cron time", detail)

    def test_saved_partial_slot_delegates_to_source_watchdog(self):
        failure = legacy.GitHubTests.run_record(12, "failure")
        steps = [{"name": "Run and commit the reserved two-feed slot", "conclusion": "success"},
                 {"name": "Confirm capture bundle saved", "conclusion": "success"},
                 {"name": f"Capture outcome failure slot {MORNING.isoformat()}", "conclusion": "failure"}]
        self.http.side_effect = [legacy.response({"workflow_runs": [failure]}),
                                 legacy.response({"jobs": [{"steps": steps}]})]
        alerts.capture_result(self.github, failure, slot_mode=True)
        self.assertEqual([item.method for item in self.reads()], ["GET", "GET"])
        self.summary.assert_called_once()

    def test_deploy_gate_uses_existing_release_budget_incident(self):
        run = capture_run(status="completed", event="push", updated_at=NOW.isoformat())
        steps = [{"name": alerts.DEPLOY_GATE, "conclusion": "failure"}]
        with (patch.object(alerts, "run_listing", side_effect=[[run], [], []]),
              patch.object(alerts, "capture_steps", return_value=steps)):
            self.assertEqual(alerts.deployment_signals(self.github, NOW, NOW), ([], True))
        self.http.assert_not_called()

    def test_failed_deploy_and_newer_live_deploy_have_same_path(self):
        run = capture_run(status="completed", event="push", updated_at=NOW.isoformat())
        for conclusion in ("failure", "success"):
            steps = [{"name": alerts.DEPLOY_GATE, "conclusion": "success"},
                     {"name": "Deploy to GitHub Pages", "conclusion": conclusion}]
            with (patch.object(alerts, "run_listing", side_effect=[[run], [], []]),
                  patch.object(alerts, "capture_steps", return_value=steps),
                  patch.object(self.github, "pages", return_value=iter([]))):
                findings, gate_blocked = alerts.deployment_signals(self.github, NOW, NOW)
            self.assertFalse(gate_blocked)
            self.assertEqual([signal.path for signal in findings], ["deploy"])
            self.assertEqual(findings[0].healthy, conclusion == "success")

    def test_corrected_deploy_closes_existing_gate_issue_with_live_evidence(self):
        run = capture_run(status="completed", event="push", updated_at=NOW.isoformat())
        steps = [{"name": alerts.DEPLOY_GATE, "conclusion": "success"},
                 {"name": "Deploy to GitHub Pages", "conclusion": "success"}]
        budget = {"body": "A Pages release failed its restore or promotion gate.", "number": 42,
                  "title": "Existing deploy incident", "created_at": MORNING.isoformat(),
                  "user": {"login": alerts.BOT}}
        for event, live_at, closes in (("workflow_dispatch", NOW, False), ("push", None, False),
                                       ("push", MORNING, False), ("push", NOW, True)):
            with (patch.object(alerts, "run_listing", side_effect=[[{**run, "event": event}], [], []]),
                  patch.object(alerts, "capture_steps", return_value=steps),
                  patch.object(self.github, "pages", return_value=iter([budget])),
                  patch.object(self.github, "apply_issue") as apply_issue):
                alerts.deployment_signals(self.github, NOW, live_at)
                self.assertEqual(apply_issue.called, closes)
                if closes:
                    self.assertEqual(apply_issue.call_args.args[2:4], (budget, None))

    def test_pilot_scheduled_live_recovery_can_close_prior_day_but_backfill_cannot(self):
        run = capture_run(run_started_at=MORNING.isoformat())
        self.assertTrue(alerts.same_live_scope("daily 2026-12-07", run, "daily 2026-12-06"))
        self.assertFalse(alerts.same_live_scope("daily 2026-12-06", run, "daily 2026-12-06"))
        self.assertFalse(alerts.same_live_scope("daily 2026-12-07", run, "slot " + MORNING.isoformat()))

    def test_failed_recovery_opens_only_archive_recovery(self):
        failure = legacy.GitHubTests.run_record(14, "failure")
        steps = [{"name": alerts.SLOT_ARCHIVE_STEP, "conclusion": "failure"}]
        self.http.side_effect = [
            legacy.response({"workflow_runs": [failure]}), legacy.response({"jobs": [{"steps": steps}]}),
            legacy.response([]), legacy.response({}), legacy.response({}),
        ]
        alerts.capture_result(self.github, failure)
        writes = [json.loads(item.data) for item in self.reads() if item.method == "POST"]
        self.assertEqual(writes[0]["labels"], ["archive-recovery"])
        self.assertIn("/runs/14/attempts/1", writes[0]["body"])

    def test_archive_recovery_closes_only_after_same_verified_request(self):
        failure = legacy.GitHubTests.run_record(14, "failure")
        live = legacy.GitHubTests.run_record(15, "success")
        retry = legacy.GitHubTests.run_record(14, "success", attempt=2, updated=NOW.isoformat())
        with patch.object(self.github, "open_issue") as existing, patch.object(self.github, "apply_issue") as write:
            existing.return_value = None
            alerts.reconcile_archive(self.github, failure, alerts.SLOT_ARCHIVE_STEP)
            existing.return_value = legacy.issue("archive-recovery", write.call_args.args[3])
            write.reset_mock()
            alerts.reconcile_archive(self.github, live, alerts.SLOT_ARCHIVE_STEP)
            write.assert_not_called()
            alerts.reconcile_archive(self.github, retry, alerts.SLOT_ARCHIVE_STEP)
            self.assertIsNone(write.call_args.args[3])
            self.assertIn("/runs/14/attempts/2", write.call_args.args[4])


class NationalSourceTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(alerts, "summary"))

    def source_signal(self, item, label="historical-final", now=NOW, public=True):
        signals = alerts.source_signals(SCHEDULE, now, [item], now.date() if public else None,
                                        now if public else None, {})
        return next(signal for signal in signals if signal.label == label)

    def test_final_verified_at_0716_is_late(self):
        item = attempt(at=legacy.ist("2026-12-07T07:16:00"))
        result = self.source_signal(item)
        self.assertFalse(result.healthy)
        self.assertIn("07:16", result.message)
        self.assertIn("after deadline", result.message)

    def test_unchanged_qualifies_for_exact_source_date_and_slot(self):
        item = attempt(status="unchanged")
        self.assertTrue(self.source_signal(item).healthy)
        for changes in ({"targetDate": "2026-12-05"}, {"sourceId": "daily"},
                        {"slot": "2026-12-06T21:15:00+05:30"}, {"purpose": "history"},
                        {"receivedRows": 999}):
            with self.subTest(changes=changes):
                evidence = alerts.slot_attempts({"slotHealth": {"attempts": [{**item, **changes}]}}, None)
                signals = alerts.source_signals(SCHEDULE, NOW, evidence, NOW.date(), NOW, {})
                self.assertFalse(next(result for result in signals if result.label == "historical-final").healthy)

    def test_muted_sunday_keeps_dated_gap_and_early_empty_is_normal(self):
        morning = MORNING - alerts.DAY
        afternoon = morning.replace(hour=15)
        early = attempt(morning, "daily", status="empty", reason="no_rows", rows=0)
        quiet = attempt(afternoon, "daily", status="empty", reason="no_rows", rows=0)
        results = alerts.source_signals(SCHEDULE, afternoon + timedelta(hours=1, minutes=10),
                                        [early, quiet], morning.date(), afternoon, {})
        afternoon_gap = next(item for item in results if item.label == "daily-observation")
        self.assertIn("Muted Sunday", afternoon_gap.message)
        self.assertIn(str(afternoon.date()), afternoon_gap.message)
        self.assertFalse(any(item.when == alerts.parse_timestamp(early["attemptedAt"]) for item in results))

    def test_afternoon_observation_cannot_satisfy_evening(self):
        item = attempt(MORNING.replace(hour=15), "daily", status="unchanged")
        later = NOW.replace(hour=22)
        self.assertTrue(self.source_signal(item, "daily-observation", now=later).healthy)
        self.assertFalse(self.source_signal(item, "daily-evening", now=later).healthy)

    def test_collapse_uses_own_incident_and_requires_live_same_date(self):
        held = attempt(status="held", reason="historical_collapse_hold", rows=1)
        results = alerts.source_signals(SCHEDULE, NOW, [held], NOW.date(), NOW, {})
        self.assertFalse(any(signal.label == "historical-final" for signal in results))
        self.assertIn("1 rows received", next(item.message for item in results if item.label == "historical-collapse"))
        healthy = attempt(at=MORNING + timedelta(minutes=10))
        results = alerts.source_signals(SCHEDULE, NOW, [held, healthy], NOW.date(), NOW, {})
        self.assertTrue(any(item.healthy and item.path == held["targetDate"] for item in results))

    def test_missing_state_uses_comparable_complete_baseline(self):
        current = attempt()
        priors = [attempt(MORNING - timedelta(days=age)) for age in (3, 4, 5)]
        due = next(check for check in alerts.due_checks(SCHEDULE, NOW) if check.label == "historical-final")
        row_counts = lambda item: Counter({"state-a": 0 if item is current else 15, "state-b": 20})
        self.assertEqual(alerts.state_signals(due, current, priors[:2], row_counts, may_recover=True), [])
        results = alerts.state_signals(due, current, priors, row_counts, may_recover=True)
        self.assertEqual([item.path for item in results if not item.healthy], ["historical 06:15 state-a"])
        self.assertIn("0 raw rows, median 15 across 3 checks", results[0].message)

    def test_state_counts_use_verified_raw_receipt_and_dated_state_alias(self):
        item = attempt(rows=3)
        target = item["targetDate"]
        rows = [{"Arrival_Date": alerts.parse_iso_date(target).strftime("%d/%m/%Y"), "State": state}
                for state in ("Known State", "Known State", "Unresolved State")]
        row_hash = digest(rows)
        fetched = timestamp(alerts.parse_timestamp(item["attemptedAt"]))
        update = timestamp(alerts.parse_timestamp(item["sourceUpdatedAt"]))
        metadata = {
            "schemaVersion": 2, "adapterVersion": 1, "sourceId": "historical",
            "resourceId": alerts.SOURCES["historical"].path.rsplit("/", 1)[1],
            "arrivalDate": target, "updated_date": update, "sourceToken": {"updated": None, "version": None},
            "expectedTotal": 3, "receivedTotal": 3, "fetchedAt": fetched, "requestCount": 1,
            "pageSize": 1000, "captureKind": "live", "recordsSha256": row_hash,
        }
        receipt_id = digest(metadata)
        item.update(receiptSha256=receipt_id, sourceUpdatedAt=update)
        assets = {f"{target}-capture-{receipt_id}.json": encode(metadata),
                  f"{target}-{row_hash}.json.gz": gzip.compress(encode(rows))}

        def download(asset, path):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(asset)

        with (TemporaryDirectory() as directory, patch.object(alerts, "Releases") as releases,
              patch.object(alerts, "Registry") as registry):
            releases.return_value.assets.return_value = assets
            releases.return_value.download.side_effect = download
            registry.return_value.resolve_state.side_effect = lambda label, **kwargs: Mock(
                entity_id="state-a" if label == "Known State" else None)
            counts = alerts.ArchivedStateCounts(Path(directory))
            self.assertEqual(counts(item), Counter({"state-a": 2}))
            registry.return_value.resolve_state.assert_any_call(
                "Known State", feed="historical", on=alerts.parse_iso_date(target))
            self.assertEqual(counts(item), Counter({"state-a": 2}))
            self.assertEqual(releases.return_value.download.call_count, 2)

    def test_state_decline_requires_two_comparable_checks(self):
        current = attempt()
        priors = [attempt(MORNING - timedelta(days=age)) for age in (3, 4, 5, 6)]
        due = next(check for check in alerts.due_checks(SCHEDULE, NOW) if check.label == "historical-final")
        for low_count in (1, 2):
            lows = [current, *priors[:low_count - 1]]
            records = lambda item: Counter({"state-a": 3 if item in lows else 15})
            result = alerts.state_signals(due, current, priors, records, may_recover=True)
            self.assertEqual(len(result), low_count - 1)

    def test_seed_or_backfill_cannot_close_live_source_incident(self):
        verified = attempt()
        self.assertFalse(alerts.public_live({"captureKind": "seed"}, {}))
        self.assertFalse(alerts.public_live({}, {"deploymentNote": "operator_rollback"}))
        seed = alerts.source_signals(SCHEDULE, NOW, [verified], None, None, {}, rollback=True)
        backfill = alerts.slot_attempts({}, {"slots": {"old": {"attempts": [{**verified, "purpose": "history"}]}}})
        self.assertFalse(any(item.healthy for item in seed))
        self.assertEqual(backfill, [])

    def test_incident_deduplicates_and_only_same_path_recovers(self):
        github = Mock(web="https://github.example/example/mandi-pulse")
        github.open_issue.return_value = None
        missing = alerts.Signal("primary-clock", "capture.yml 06:15", MORNING, "missing capture")
        alerts.reconcile_signals(github, [missing, missing])
        github.apply_issue.assert_called_once()
        body = github.apply_issue.call_args.args[3]
        github.open_issue.return_value = legacy.issue("primary-clock", body)
        github.apply_issue.reset_mock()
        other = alerts.Signal("primary-clock", "freshness-watchdog.yml 07:25", NOW, "watchdog delivered", True)
        alerts.reconcile_signals(github, [missing, other])
        github.apply_issue.assert_not_called()
        recovered = alerts.Signal("primary-clock", missing.path, NOW, "capture delivered", True)
        alerts.reconcile_signals(github, [recovered, other])
        label, _, _, incident, recovery = github.apply_issue.call_args.args
        self.assertEqual((label, incident, recovery), ("primary-clock", None, "capture delivered"))

    def test_workflow_inputs_scopes_and_cron_remain_compatible(self):
        script = """
require "yaml"
files = %w[freshness-watchdog capture-alert].map do |file|
  YAML.safe_load_file(".github/workflows/#{file}.yml")
end
puts files.to_json
"""
        watchdog, capture_alert = json.loads(subprocess.check_output(["ruby", "-rjson", "-e", script],
                                                                    cwd=alerts.ROOT))
        event = watchdog["on"]["workflow_dispatch"]["inputs"]["scheduled_slot_ist"]
        self.assertEqual((event["required"], event["type"]), (False, "string"))
        self.assertIn("inputs.scheduled_slot_ist", watchdog["run-name"])
        self.assertEqual(watchdog["on"]["schedule"], [{"cron": "47 */3 * * *"}])
        self.assertEqual(watchdog["permissions"], {"actions": "read", "contents": "read", "issues": "write"})
        self.assertEqual(capture_alert["permissions"], watchdog["permissions"])
        self.assertEqual(capture_alert["on"]["workflow_run"]["branches"], ["main"])


if __name__ == "__main__":
    unittest.main()
