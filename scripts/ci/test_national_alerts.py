"""Offline MP-48 fixtures using the reviewed clock and synthetic GitHub and Pages responses."""

import gzip
import json
import subprocess
import unittest
from collections import Counter
from datetime import timedelta
from io import BytesIO
from unittest.mock import Mock, patch
from tempfile import TemporaryDirectory
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from zipfile import ZipFile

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

    def watchdog_signals(self, public, journal, *, now=NOW, national=False, retention=None, archive=None,
                         provenance=True):
        verify = Mock(return_value=True) if provenance else alerts.live_publication_verified
        with (patch.object(alerts, "read_public", side_effect=lambda schema, now: public[schema]
                           if schema in public else self.bad_pointer()),
              patch.object(alerts, "request_json", return_value=retention),
              patch.object(alerts, "ControlReleases"), patch.object(alerts, "Journal") as snapshots,
              patch.object(alerts, "live_publication_verified", side_effect=verify),
              patch.object(alerts, "ArchivedStateCounts"),
              patch.object(alerts, "deployment_signals", return_value=([], False)),
              patch.object(self.github, "pages", side_effect=lambda *args, **kwargs: iter(())),
              patch.object(alerts, "reconcile_signals") as reconcile):
            snapshots.side_effect = OSError if journal is None else None
            snapshots.return_value.state = journal
            if archive is not None:
                snapshots.return_value = archive
            signals = alerts.run_watchdog(self.github, now, clock_active=False, slot_mode=True, national=national)
            self.assertIsNone(signals)
            return reconcile.call_args.args[1]

    @staticmethod
    def bad_pointer():
        raise alerts.BadPointer("Missing fixture object")

    @staticmethod
    def public_fixture(now, items, *, day=None, schema=1, **health):
        base = f"data/v{schema}/r/{legacy.RELEASE_ID}/"
        manifest = {**legacy.PAGES_MANIFEST, "schemaVersion": schema, "arrivalDate": str(day or now.date()),
                    "fetchedAt": timestamp(now), "basePath": base, "cataloguePath": base + "catalogue.json"}
        return manifest, {"schemaVersion": schema, "status": "ok", "missingDates": [],
                          "slotHealth": {"finishedAt": timestamp(now), "attempts": items}, **health}

    def test_v1_newer_pointer_with_explicit_gap_cannot_clear_dated_paths(self):
        now = legacy.ist("2026-12-08T06:00:00")
        items = [attempt(MORNING.replace(hour=hour), "daily") for hour in (15, 21)]
        public = {1: self.public_fixture(now, items, missingDates=["2026-12-07"])}
        signals = self.watchdog_signals(public, None, now=now)
        paths = {"daily-observation", "daily-evening"}
        self.assertFalse(any(signal.healthy and (signal.label in paths or signal.path in paths)
                             for signal in signals))
        self.assertEqual({signal.path for signal in signals if signal.label == "pages-publish" and not signal.healthy},
                         paths)

    def test_v2_requires_dated_entry_and_historical_final(self):
        now = legacy.ist("2026-12-08T06:00:00")
        items = [attempt(), attempt(MORNING.replace(hour=15), "daily"),
                 attempt(MORNING.replace(hour=21), "daily")]
        days = [{"date": day, "dayStatus": "so_far", "historicalReceiptId": None, "finalizedAt": None}
                for day in ("2026-12-06", "2026-12-08")]
        feeds = [{"source": item["sourceId"], "targetDate": item["targetDate"],
                  "checkedAt": item["attemptedAt"], "status": item["status"]} for item in items]
        manifest, health = self.public_fixture(now, [], schema=2,
            feeds=feeds, dueSlot={"scheduledAt": items[-1]["slot"], "status": "ok"})
        manifest["days"] = days
        public = {1: self.public_fixture(now, items), 2: (manifest, health)}
        paths = {"historical-final", "daily-observation", "daily-evening"}
        signals = self.watchdog_signals(public, None, now=now, national=True)
        self.assertFalse(any(signal.healthy and (signal.label in paths or signal.path in paths)
                             for signal in signals))
        days[0].update(dayStatus="final", historicalReceiptId=items[0]["receiptSha256"],
                       finalizedAt=timestamp(MORNING))
        days.insert(1, {"date": "2026-12-07", "dayStatus": "so_far", "historicalReceiptId": None,
                        "finalizedAt": None})
        signals = self.watchdog_signals(public, None, now=now, national=True)
        self.assertEqual({signal.label for signal in signals if signal.healthy} & paths, paths)

    def test_v2_reads_dated_entries_from_immutable_manifest_with_stable_health(self):
        item = attempt()
        manifest, _ = self.public_fixture(NOW, [], day=MORNING.date() - alerts.DAY, schema=2)
        manifest["days"] = [{"date": item["targetDate"], "dayStatus": "final",
                             "historicalReceiptId": item["receiptSha256"], "finalizedAt": timestamp(MORNING)}]
        health = {"schemaVersion": 2, "lastComplete": {field: manifest[field] for field in
                  ("releaseId", "arrivalDate", "fetchedAt")}, "feeds": [],
                  "dueSlot": {"status": "ok", "scheduledAt": timestamp(MORNING)}}
        catalogue = {**legacy.PAGES_CATALOGUE, "schemaVersion": 2}
        self.http.side_effect = [legacy.response(value) for value in (manifest, catalogue, manifest, health)]
        public = alerts.read_public(2, NOW)
        self.assertTrue(alerts.dated_observation(*public, item))
        self.assertFalse(alerts.dated_observation(*public, {**item, "receiptSha256": "b" * 64}))

    def test_fallback_health_reports_uncovered_slots_unknown(self):
        now = legacy.ist("2026-12-07T22:25:00")
        evening = attempt(MORNING.replace(hour=21), "daily")
        signals = self.watchdog_signals({1: self.public_fixture(now, [evening])}, None, now=now)
        self.assertEqual([signal.label for signal in signals if signal.label in
                          {"historical-final", "daily-observation", "daily-evening"}], ["daily-evening"])
        messages = [call.args[0] for call in self.summary.call_args_list]
        self.assertTrue(any("historical" in message and "unknown" in message for message in messages))
        self.assertTrue(any("15:15" in message and "unknown" in message for message in messages))

    def test_verified_pilot_only_pin_withdraws_v2_but_required_v2_missing_alerts(self):
        pair = "pages-2026-12-" + "a" * 64 + ".zip"
        manifest, health = self.public_fixture(NOW, [], deploymentNote="operator_rollback")
        retention = {"format": 1, "pin": pair, "pair": pair,
                     "chains": {"v1": [{"id": manifest["releaseId"], "asset": pair}]}}
        for includes_v2 in (False, True):
            with self.subTest(includes_v2=includes_v2):
                if includes_v2:
                    retention["chains"]["v2"] = [{"id": "b" * 64, "asset": pair}]
                signals = self.watchdog_signals({1: (manifest, health)}, None, national=True, retention=retention)
                self.assertEqual(any(signal.path == "v2-pointer" and not signal.healthy for signal in signals),
                                 includes_v2)

    def test_failed_upload_opens_pages_publish_in_pilot(self):
        run = capture_run(status="completed", event="push", updated_at=NOW.isoformat())
        for name in ("Upload artifact", "Record artifact handoff"):
            with self.subTest(name=name):
                steps = [{"name": alerts.DEPLOY_GATE, "conclusion": "success", "completed_at": MORNING.isoformat()},
                         {"name": name, "conclusion": "failure", "started_at": NOW.isoformat()}]
                github = Mock(wraps=self.github, web=self.github.web)
                github.open_issue.return_value = None
                with (patch.object(alerts, "read_public", return_value=self.public_fixture(NOW, [])),
                      patch.object(alerts, "request_json", return_value=None),
                      patch.object(alerts, "watchdog", return_value=NOW),
                      patch.object(alerts, "run_listing", side_effect=[[run], [], []]),
                      patch.object(alerts, "capture_steps", return_value=steps)):
                    alerts.run_watchdog(github, NOW, clock_active=False, slot_mode=False, national=False)
                github.apply_issue.assert_called_once()
                self.assertEqual(github.apply_issue.call_args.args[0], "pages-publish")
                self.assertIn("failed after assembly", github.apply_issue.call_args.args[3])

    def test_restore_failure_uses_dispatch_intent_and_verified_rerun_closes(self):
        failure = capture_run(status="completed", title="Capture mandi data (manual)", conclusion="failure",
                              inputs={"recover": True, "capture_mode": "daily"}, updated_at=MORNING.isoformat())
        retry = {**failure, "run_attempt": 2, "conclusion": "success", "updated_at": NOW.isoformat()}
        failed_steps = [{"name": "Restore raw history and resolve the target date", "conclusion": "failure"}]
        success_steps = [{"name": alerts.ARCHIVE_STEP, "conclusion": "success"},
                         {"name": "Capture outcome verified-recovery", "conclusion": "success"}]
        with (patch.object(alerts, "_completed_captures", side_effect=[[failure], [retry]]),
              patch.object(alerts, "capture_steps", side_effect=[failed_steps, success_steps]),
              patch.object(alerts, "_capture_attempt") as previous,
              patch.object(self.github, "open_issue", return_value=None) as issue,
              patch.object(self.github, "apply_issue") as write):
            alerts.capture_result(self.github, failure)
            label, _, _, body, _ = write.call_args.args
            self.assertEqual(label, "archive-recovery")
            issue.return_value = legacy.issue(label, body)
            write.reset_mock()
            alerts.capture_result(self.github, retry)
            write.assert_called_once()
            self.assertIsNone(write.call_args.args[3])
            previous.assert_not_called()

    def test_delayed_archive_failure_does_not_reopen_a_verified_rerun(self):
        failure = capture_run(status="completed", conclusion="failure", inputs={"recover": True},
                              updated_at=MORNING.isoformat())
        retry = {**failure, "run_attempt": 2, "conclusion": "success", "updated_at": NOW.isoformat()}
        steps = [{"name": "Capture outcome verified-recovery", "conclusion": "success"}]
        with (patch.object(alerts, "_completed_captures", return_value=[retry]),
              patch.object(alerts, "capture_steps", side_effect=[[], steps]),
              patch.object(self.github, "open_issue", return_value=None),
              patch.object(self.github, "apply_issue") as write):
            alerts.capture_result(self.github, failure)
        write.assert_not_called()

    def test_manual_restore_reads_only_recover_input_from_attempt_job_log(self):
        run = capture_run(status="completed", title="Capture mandi data (manual)", conclusion="failure",
                          updated_at=NOW.isoformat())
        step = {"name": "Restore raw history and resolve the target date", "conclusion": "failure"}
        for value, expected in (("true", "archive-recovery"), ("false", "capture-failed")):
            with self.subTest(value=value):
                body = ('2026-12-07T00:00:00Z ##[group]Run if [[ "$RECOVER" == true && -z "$REQUESTED_DATE" ]]; then\n'
                        '2026-12-07T00:00:00Z env:\n'
                        f'2026-12-07T00:00:00Z \x1b[36;1m  RECOVER: {value}\x1b[0m\n'
                        '2026-12-07T00:00:00Z ##[endgroup]\n'
                        '2026-12-07T00:00:00Z PROXY_SECRET: fixture-secret-text\n')
                self.http.side_effect = [legacy.response({"workflow_runs": [run]}),
                                         legacy.response({"jobs": [{"id": 1200, "steps": [step]}]}),
                                         BytesIO(body.encode())]
                with (patch.object(self.github, "open_issue", return_value=None),
                      patch.object(self.github, "apply_issue") as write):
                    alerts.capture_result(self.github, run)
                self.assertEqual(write.call_args.args[0], expected)
                self.assertNotIn("fixture-secret-text", write.call_args.args[3])
                self.assertTrue(self.reads()[-1].full_url.endswith("/actions/jobs/1200/logs"))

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
        archive = capture_run(status="completed", display_title="Capture mandi data (manual)", conclusion="success",
                              updated_at=NOW.isoformat(), run_started_at=MORNING.isoformat())
        public = self.public_fixture(NOW, [])
        asset = {"name": "bundle-2026-12-123-1.zip", "created_at": NOW.isoformat(), "id": 1}
        for available, step, expected in ((True, alerts.SLOT_ARCHIVE_STEP, False),
                                          (False, alerts.SLOT_LIVE_STEP, False),
                                          (True, alerts.SLOT_LIVE_STEP, True)):
            steps = [{"name": step, "conclusion": "success"},
                     {"name": "Confirm capture bundle saved", "conclusion": "success"}]
            with (patch.object(alerts, "Releases"),
                  patch.object(alerts, "recent_capture_assets", return_value=[asset] if available else []),
                  patch.object(alerts, "bundle_matches", return_value=True),
                  patch.object(alerts, "_capture_attempt", return_value=archive),
                  patch.object(alerts, "capture_steps", return_value=steps)):
                self.assertEqual(alerts.live_publication_verified(self.github, MORNING, NOW, public=public), expected)

    def test_old_archive_rerun_uses_the_attempt_that_saved_the_served_bundle(self):
        archive = capture_run(status="completed", title="Capture mandi data (manual)", run_attempt=2,
                              created_at=(MORNING - 3 * alerts.DAY).isoformat(),
                              run_started_at=MORNING.isoformat(), updated_at=NOW.isoformat(), conclusion="success")
        created = MORNING + timedelta(minutes=10)
        through = MORNING + timedelta(minutes=5)
        manifest, health = self.public_fixture(through, [attempt()])
        asset = {"name": "bundle-2026-12-123-2.zip", "created_at": created.isoformat(), "id": 1}
        pair = "pages-2026-12-" + "a" * 64 + ".zip"
        retention = {"format": 1, "pin": "", "pair": pair,
                     "chains": {"v1": [{"id": manifest["releaseId"], "asset": pair}]}}
        deployment = {"state": "uploaded", "created_at": (created + timedelta(minutes=1)).isoformat(),
                      "digest": "sha256:" + digest(retention)}
        newer = {"name": "bundle-2026-12-124-1.zip", "state": "uploaded",
                 "created_at": (created + timedelta(minutes=2)).isoformat(), "id": 2}
        steps = [{"name": alerts.SLOT_ARCHIVE_STEP, "conclusion": "success"},
                 {"name": "Confirm capture bundle saved", "conclusion": "success"}]
        with (patch.object(alerts, "run_listing", return_value=[]), patch.object(alerts, "Releases") as releases,
              patch.object(alerts, "_capture_attempt", return_value=archive) as lookup,
              patch.object(alerts, "capture_steps", return_value=steps)):
            def download(asset, path):
                files = {"data/v1/latest.json": manifest, "data/v1/health.json": health}
                with ZipFile(path, "w") as bundle:
                    bundle.writestr("bundle-inventory.json", encode({"version": 1, "files": {
                        name: digest(value) for name, value in files.items()}}))
                    for name, value in files.items():
                        bundle.writestr(name, encode(value))

            releases.return_value.releases = {"data-archive-2026-12": 1}
            releases.return_value.assets.return_value = {asset["name"]: {**asset, "state": "uploaded"},
                f"deployment-{digest(retention)}.json": deployment, newer["name"]: newer}
            releases.return_value.download.side_effect = download
            # The original listing would omit the run completely by its creation time.
            findings = self.watchdog_signals({1: (manifest, health)}, None, retention=retention, provenance=False)
            self.assertFalse(any(signal.label == "historical-final" and signal.healthy for signal in findings))
            lookup.assert_called_once_with(self.github, 123, 2)
            steps[0]["name"] = "Run and commit the reserved two-feed slot"
            findings = self.watchdog_signals({1: (manifest, health)}, None, retention=retention, provenance=False)
            self.assertTrue(any(signal.label == "historical-final" and signal.healthy for signal in findings))

    def test_healthy_pilot_watchdog_performs_no_github_writes(self):
        checked = NOW + timedelta(hours=4)
        fetch = NOW - timedelta(minutes=5)
        manifest, health = self.public_fixture(NOW, [])
        manifest["fetchedAt"] = timestamp(fetch)
        with (patch.object(alerts, "read_public", return_value=(manifest, health)),
              patch.object(alerts, "pilot_run_evidence", return_value=(True, "verified")),
              patch.object(alerts, "live_publication_verified", return_value=True),
              patch.object(alerts, "run_listing", return_value=[])):
            self.http.side_effect = [legacy.http_error(404), legacy.response([]), legacy.response([])]
            alerts.run_watchdog(self.github, checked, clock_active=False, slot_mode=False, national=False)
        self.assertTrue(all(request.method == "GET" for request in self.reads()))
        self.assertTrue(any("labels=data-stale" in request.full_url for request in self.reads()))

    def test_retry_recovers_first_qualifying_check_from_journal_snapshot(self):
        first = attempt(at=legacy.ist("2026-12-07T06:30:00"))
        fallback = attempt(at=legacy.ist("2026-12-07T07:17:00"), status="unchanged")
        key = MORNING.isoformat()
        earlier = {"sequence": 2, "slots": {key: {"attempts": [first]}}}
        latest = {"sequence": 3, "slots": {key: {"attempts": [fallback]}}}
        archive = Mock(state=latest)
        archive.storage.releases = {"capture-control-2026-12": 1}
        archive.storage.assets.return_value = {f"journal-00000002-{digest(earlier)}.json": {}}
        archive.read_asset.return_value = encode(earlier)
        findings = self.watchdog_signals({1: self.public_fixture(NOW, [fallback])}, latest, archive=archive)
        morning = next(signal for signal in findings if signal.label == "historical-final")
        self.assertTrue(morning.healthy)
        self.assertIn("06:30", morning.message)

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

    def test_screening_conflict_jump_with_stable_rows(self):
        self.assert_screening_alert("conflict keys", conflict_keys=10)

    def test_screening_new_unit_labels_with_stable_rows(self):
        self.assert_screening_alert("unit labels", unit_labels=frozenset({"pending", "new"}))

    def test_screening_unresolved_identity_growth_with_stable_rows(self):
        self.assert_screening_alert("unresolved identities", unresolved_identities=5)

    def test_screening_uses_source_lots_and_dated_registry_decisions(self):
        first = {"State": "Fixture state", "District": "Fixture district", "Market": "Fixture market",
                 "Commodity": "Pending unit", "Variety": "Other", "Grade": "FAQ", "Arrival_Date": "06/12/2026",
                 "Min_Price": "250", "Modal_Price": "300", "Max_Price": "350"}
        rows = [first, {**first, "Modal_Price": "325"}, {**first, "Market": "Unresolved market"},
                {**first, "Commodity": "Reviewed unit"}]
        registry = Mock()
        registry.resolve_state.return_value.entity_id = "state-a"
        registry.resolve_district.return_value.entity_id = "district-a"
        registry.resolve_market.side_effect = lambda market, **kwargs: Mock(
            entity_id=None if market[-1] == "Unresolved market" else "market-a")
        registry.resolve_commodity.side_effect = lambda label, **kwargs: Mock(
            entity_id="commodity-a", reason_code="unit_pending_review" if label == "Pending unit" else None)
        target = MORNING.date() - alerts.DAY
        counters = alerts.receipt_screening(rows, target, "historical", registry)
        self.assertEqual(counters, alerts.ScreeningCounts(1, frozenset({"Pending unit"}), 1))
        registry.resolve_market.assert_any_call(("Fixture state", "Fixture district", "Unresolved market"),
                                                feed="historical", on=target)

    def test_screening_conflict_limit_is_inclusive_and_multiplier_is_strict(self):
        current = attempt()
        due = next(check for check in alerts.due_checks(SCHEDULE, NOW) if check.label == "historical-final")
        priors = [attempt(MORNING - timedelta(days=age)) for age in (7, 14, 21)]
        for prior, observed, opens in ((4, 9, False), (4, 10, True), (5, 10, False), (5, 11, True)):
            with self.subTest(prior=prior, observed=observed):
                read = lambda item: alerts.ScreeningCounts(observed if item == current else prior, frozenset(), 0)
                signals = alerts.screening_signals(due, current, priors, read, may_recover=False)
                self.assertEqual(bool(signals), opens)

    def assert_screening_alert(self, metric, **changed):
        current = attempt()
        priors = [attempt(MORNING - timedelta(days=age)) for age in (7, 14, 21)]
        baseline = dict(conflict_keys=4, unit_labels=frozenset({"pending"}), unresolved_identities=4)
        receipts = Mock(return_value=Counter({"state-a": 1000}))
        receipts.screening.side_effect = lambda item: Mock(**(baseline | changed if item == current else baseline))
        findings = alerts.compare_states(SCHEDULE, NOW, [current, *priors], receipts, NOW, None)
        self.assertTrue(any(signal.label == "screening-anomaly" and metric in signal.message and not signal.healthy
                            for signal in findings))
        self.assertFalse(any(signal.label == "state-reporting" and not signal.healthy for signal in findings))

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
