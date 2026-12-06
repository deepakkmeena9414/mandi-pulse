import os
import unittest
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from unittest.mock import patch

from pipeline.__main__ import run
from pipeline.archive import Archive
from pipeline.codec import ROOT, parse_timestamp, read_json, timestamp
from pipeline.collect import SOURCES, Capture, CaptureError, Probe
from pipeline.coverage import Registry
from pipeline.slot import (
    DAY, JOB_CALLS, Coordinator, FetchBudget, Journal, Schedule, SlotPages, prepare_slot, publish_pilot,
    replay, route,
)

D = date(2026, 12, 11)
START = parse_timestamp("2026-12-11T06:15:05+05:30")
MARKER = "2026-12-11T06:15:00+05:30"
NOVEMBER_SEED = date(2026, 11, 29)


class MemoryReleases:
    def __init__(self):
        self.releases = {}
        self.contents = {}
        self.unreadable = False

    def assets(self, tag):
        if self.unreadable:
            raise OSError("synthetic unavailable listing")
        return self.contents.get(tag, {})

    def upload(self, tag, paths):
        self.releases[tag] = tag
        assets = self.contents.setdefault(tag, {})
        for path in paths:
            body = path.read_bytes()
            asset = {"state": "uploaded", "body": body}
            if path.name in assets:
                assert assets[path.name] == asset
            assets[path.name] = asset

    def download(self, asset, path):
        path.write_bytes(asset["body"])


def rows_for(source, day, total):
    rows = []
    for i in range(total):
        record = {
            "state": "Punjab", "district": "Ludhiana", "market": "Ludhiana",
            "commodity": "Wheat", "variety": f"Variety {i}", "grade": "FAQ",
            "arrival_date": day.strftime("%d/%m/%Y"), "min_price": 1900, "modal_price": 2000, "max_price": 2100,
        }
        rows.append({raw: record[normalized] for normalized, raw in SOURCES[source].fields})
    return rows


class ScriptedPages:
    """Supply an explicitly synthetic version without opening a socket."""

    def __init__(self, suite, source, day, deadline, budget):
        self.suite = suite
        self.source = source
        self.day = day
        self.deadline = deadline
        self.budget = budget

    def request(self, kind):
        key = self.budget.check(self.source, self.day, self.deadline)
        self.budget.calls[key] = self.budget.calls.get(key, 0) + 1
        pair = self.source, self.day
        self.budget.requests[pair] = self.budget.requests.get(pair, 0) + 1
        self.suite.events.append((kind, *pair))

    def probe(self):
        self.request("probe")
        total, token, updated = self.suite.feed.get((self.source, self.day), (0, 1, START))
        return Probe(self.source, self.day, total, timestamp(updated), None, token, self.day if total else None)

    def collect(self, probe, *, now):
        self.request("full")
        if (self.source, self.day) in self.suite.crossings:
            self.suite.clock = self.suite.crossings.pop((self.source, self.day))
        rows = rows_for(self.source, self.day, probe.total)
        if (self.source, self.day) in self.suite.silent_edits:
            modal = dict(SOURCES[self.source].fields)["modal_price"]
            rows[0][modal] = 2050
        return Capture(self.day, now(), parse_timestamp(probe.updated_date), rows, 2, probe=probe)


class SlotTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.archive = Archive(self.root / "archive")
        self.site = self.root / "site"
        self.schedule = Schedule()
        self.releases = MemoryReleases()
        self.clock = START
        self.feed = {}
        self.events = []
        self.crossings = {}
        self.silent_edits = set()
        guard = patch("urllib.request.OpenerDirector.open", side_effect=AssertionError("network disabled"))
        git_guard = patch("subprocess.check_output", side_effect=AssertionError("subprocess disabled"))
        guard.start()
        git_guard.start()
        self.addCleanup(guard.stop)
        self.addCleanup(git_guard.stop)

    def journal(self):
        return Journal(self.releases, self.root)

    def coordinator(self, *, clock=START, marker=MARKER, state=None, allowance=None):
        self.clock = clock
        budget = FetchBudget(allowance if allowance is not None else {str(D): JOB_CALLS, str(D + DAY): JOB_CALLS},
                             1440, now=lambda: self.clock, monotonic=lambda: 0)
        return Coordinator(self.archive, state if state is not None else self.journal().state, self.schedule,
                           self.schedule.slot(clock, marker, fallback=False), budget,
                           lambda source, day, stop: ScriptedPages(self, source, day, stop, budget),
                           started=clock)

    def set_feed(self, source, day, count=2, *, token=1, updated=START):
        self.feed[source, day] = (count, token, updated)

    def seed(self):
        run(NOVEMBER_SEED, ROOT / "data/fixtures/punjab-markets.json", self.archive.path, self.site, seed=True)

    def test_early_dispatch_validation_and_empty_probe(self):
        with self.assertRaisesRegex(ValueError, "future capture slot"):
            self.schedule.slot(START - timedelta(seconds=11), MARKER, fallback=False)
        self.assertEqual(self.schedule.slot(START - timedelta(seconds=9), MARKER, fallback=False).isoformat(), MARKER)
        for invalid in ("2026-12-11T06:16:00+05:30", "2026-12-11T00:45:00Z", "2026-12-11T06:15:00.1+05:30"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.schedule.slot(START, invalid, fallback=False)
        coordinator = self.coordinator()
        self.set_feed("historical", D - DAY)
        coordinator.due_work()
        health = coordinator.slot_health(coordinator.warm_history(fetch=False))
        self.assertEqual(health["status"], "satisfied")
        self.assertEqual(coordinator.due["daily", D]["status"], "empty")
        self.assertEqual(coordinator.due["daily", D]["nextAttemptAt"], "2026-12-11T09:45:00Z")

    def test_accepted_queued_slot_has_title_before_any_health(self):
        workflow = (ROOT / ".github/workflows/capture.yml").read_text()
        run_name = next(line for line in workflow.splitlines() if line.startswith("run-name:"))
        self.assertIn("format('Capture mandi data {0}', inputs.scheduled_slot_ist)", run_name)
        self.assertIn("'Capture mandi data (cron)'", run_name)
        self.assertIn("'Capture mandi data (manual)'", run_name)
        self.assertFalse(self.journal().state["slots"])
        self.assertFalse((self.site / "data/v1/health.json").exists())

    def test_duplicate_dispatch_retries_incomplete_then_coalesces(self):
        ticket = self.root / "ticket.json"
        for job in ("1-1", "2-1"):
            mode, role = prepare_slot(ticket, started=START, marker=MARKER, fallback=False,
                                      job=job, schedule=self.schedule, storage=self.releases)
            self.assertEqual((mode, role), ("slot", True))
            journal = self.journal()
            journal.state["slots"][MARKER] = {"status": "incomplete" if job == "1-1" else "satisfied"}
            journal.settle(job, {})
            journal.save(D)
        sequence = self.journal().state["sequence"]
        self.assertEqual(prepare_slot(ticket, started=START, marker=MARKER, fallback=False,
                                      job="3-1", schedule=self.schedule, storage=self.releases), ("skip", False))
        self.assertEqual(self.journal().state["sequence"], sequence)

    def test_fallback_skips_satisfied_primary_before_assuming_role(self):
        journal = self.journal()
        journal.state["slots"][MARKER] = {"status": "satisfied"}
        journal.save(D)
        mode, role = prepare_slot(self.root / "ticket.json", started=START + timedelta(hours=1),
                                  marker="", fallback=True, job="1-1", schedule=self.schedule, storage=self.releases)
        self.assertEqual((mode, role), ("skip", False))
        self.assertFalse((self.root / "ticket.json").exists())

    def test_queued_delivery_repairs_missed_date_on_historical_only(self):
        coordinator = self.coordinator(clock=START + DAY)
        self.set_feed("historical", D, updated=START + DAY)
        self.set_feed("daily", D + DAY, updated=START + DAY)
        coordinator.due_work()
        self.assertEqual(self.events[:4], [
            ("probe", "historical", D), ("full", "historical", D),
            ("probe", "daily", D + DAY), ("full", "daily", D + DAY),
        ])
        self.assertNotIn(("probe", "daily", D), self.events)
        self.assertEqual(coordinator.slot_health(coordinator.warm_history(fetch=False))["slot"], MARKER)

    def test_in_flight_midnight_daily_is_discarded_and_restarted(self):
        before = parse_timestamp("2026-12-11T23:59:58+05:30")
        after = parse_timestamp("2026-12-12T00:00:03+05:30")
        coordinator = self.coordinator(clock=before, marker="2026-12-11T21:15:00+05:30")
        self.set_feed("daily", D)
        self.set_feed("daily", D + DAY, updated=after)
        self.set_feed("historical", D, updated=after)
        self.crossings["daily", D] = after
        coordinator.due_work()
        self.assertEqual(coordinator.due["daily", D]["reason"], "daily_midnight_rollover")
        self.assertEqual(coordinator.promoted, D + DAY)
        self.assertNotIn("daily", [receipt.source for receipt in self.archive.complete_receipts(D)])
        self.assertEqual(self.events[:6], [
            ("probe", "historical", D - DAY), ("probe", "daily", D), ("full", "daily", D),
            ("probe", "historical", D), ("full", "historical", D), ("probe", "daily", D + DAY),
        ])

    def test_cold_start_yesterday_promotes_with_30_day_window(self):
        self.seed()
        coordinator = self.coordinator()
        self.set_feed("historical", D - DAY)
        coordinator.due_work()
        history = coordinator.warm_history()
        self.assertIn("2026-11-11", history["pendingDates"])
        self.assertEqual(history["throughDate"], "2026-12-10")
        self.assertEqual(len([a for a in self.events if a[0] == "probe"]), 6)
        self.assertEqual(len(coordinator.state["history"]), 2)
        shadow = replay(coordinator, Registry(ROOT / "config/registry"), None)
        self.assertEqual(shadow[0].status, "final")
        self.assertEqual(read_json(self.site / "data/v1/latest.json")["arrivalDate"], "2026-11-29")
        publish_pilot(coordinator, self.site, coordinator.slot_health(history), shadow)
        self.assertEqual(read_json(self.site / "data/v1/latest.json")["arrivalDate"], "2026-12-10")
        health = read_json(self.site / "data/v1/health.json")
        self.assertEqual((health["targetDate"], health["status"], health["reason"]),
                         ("2026-12-11", "empty", "no_rows"))
        self.assertEqual(health["slotHealth"]["slot"], MARKER)

    def test_historical_late_with_good_daily(self):
        coordinator = self.coordinator()
        self.set_feed("historical", D - DAY, updated=START - DAY)
        self.set_feed("daily", D)
        coordinator.due_work()
        self.assertEqual(coordinator.due["historical", D - DAY]["status"], "awaiting_final")
        self.assertEqual(coordinator.due["daily", D]["status"], "ok")
        self.assertEqual(coordinator.promoted, D)
        self.set_feed("historical", D)
        future_final = coordinator.attempt("historical", D, deadline=1440)
        self.assertEqual(future_final["status"], "awaiting_final")

    def test_changed_total_restarts_from_offset_zero(self):
        coordinator = self.coordinator()
        self.set_feed("historical", D - 2 * DAY)
        coordinator.attempt("historical", D - 2 * DAY, deadline=1440)
        self.set_feed("historical", D - 2 * DAY, count=3)
        result = coordinator.attempt("historical", D - 2 * DAY, deadline=1440)
        self.assertEqual((result["status"], result["receivedRows"]), ("ok", 3))
        self.assertEqual([item[0] for item in self.events], ["probe", "full", "probe", "full"])

    def test_changed_token_with_equal_total_creates_new_receipt(self):
        coordinator = self.coordinator()
        target = D - 2 * DAY
        self.set_feed("historical", target)
        original = coordinator.attempt("historical", target, deadline=1440)
        self.set_feed("historical", target, token=2)
        result = coordinator.attempt("historical", target, deadline=1440)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["receivedRows"], original["receivedRows"])
        self.assertNotEqual(result["receiptSha256"], original["receiptSha256"])
        self.assertEqual(len(list((self.archive.path / str(target)).glob("*.json.gz"))), 1)

    def test_same_token_forces_one_complete_read_per_day(self):
        coordinator = self.coordinator()
        forced_day = D - (1 + D.toordinal() % 3) * DAY
        for offset in range(1, 4):
            self.set_feed("historical", D - offset * DAY)
        self.set_feed("daily", D)
        coordinator.due_work()
        original = coordinator.due["historical", forced_day]["receiptSha256"]
        self.assertEqual(coordinator.state["forced"][str(D)], str(forced_day))
        self.events.clear()
        coordinator = self.coordinator(state=coordinator.state)
        coordinator.due_work()
        self.assertTrue(all(event[0] == "probe" for event in self.events))
        self.assertEqual(coordinator.due["historical", forced_day]["receiptSha256"], original)
        coordinator.state["forced"].clear()
        self.silent_edits.add(("historical", forced_day))
        self.events.clear()
        coordinator = self.coordinator(state=coordinator.state)
        coordinator.due_work()
        self.assertEqual([event for event in self.events if event[0] == "full"], [("full", "historical", forced_day)])
        self.assertNotEqual(coordinator.due["historical", forced_day]["receiptSha256"], original)

    def test_429_is_metered_and_retains_reason(self):
        budget = FetchBudget({str(D): 160}, 1440, now=lambda: START, monotonic=lambda: 0)
        creds = {"CAPTURE_PROXY_URL": "https://fixture.lambda-url.ap-south-1.on.aws",
                 "AWS_ACCESS_KEY_ID": "fixture", "AWS_SECRET_ACCESS_KEY": "fixture", "AWS_SESSION_TOKEN": "fixture"}
        with (patch.dict(os.environ, creds), patch("pipeline.collect.time.sleep"),
              patch("pipeline.collect.time.monotonic", return_value=0)):
            transport = SlotPages("fixture", D, "daily", budget, 1440)
            with patch.object(transport.transport, "open", side_effect=[
                HTTPError(None, 429, "fixture", {"Retry-After": "121"}, None),
            ]):
                with self.assertRaisesRegex(CaptureError, "rate_limited"):
                    transport.probe()
        self.assertEqual(budget.calls, {str(D): 1})

    def test_per_job_cap_and_oversize_are_explicit(self):
        coordinator = self.coordinator()
        coordinator.budget.calls[str(D)] = JOB_CALLS
        self.assertEqual(coordinator.attempt("daily", D, deadline=1440)["reason"], "job_call_budget_exceeded")
        coordinator.budget.calls.clear()
        self.set_feed("daily", D, 32_001)
        result = coordinator.attempt("daily", D, deadline=1440)
        self.assertEqual((result["status"], result["reason"]), ("partial", "oversize_capture"))
        self.assertEqual(self.events, [("probe", "daily", D)])

    def test_historical_collapse_archives_but_holds_the_revision(self):
        coordinator = self.coordinator()
        target = D - DAY
        self.set_feed("historical", target, count=1)
        coordinator.due_work()
        result = coordinator.due["historical", target]
        self.assertEqual((result["status"], result["reason"]), ("held", "historical_collapse_hold"))
        self.assertIsNone(coordinator.promoted)
        self.assertEqual(self.archive.complete_receipts(target)[0].total, 1)
        self.assertNotIn(str(target), coordinator.state["inventory"])

    def test_source_limits_and_fetch_deadline_are_independent(self):
        coordinator = self.coordinator()
        budget = coordinator.budget
        budget.requests["daily", D] = 80
        with self.assertRaisesRegex(CaptureError, "request_budget_exceeded"):
            budget.check("daily", D, 1440)
        budget.requests.clear()
        budget.pages["daily", D] = 32
        with self.assertRaisesRegex(CaptureError, "oversize_capture"):
            budget.check("daily", D, 1440, full=True)
        budget.monotonic = lambda: 1440
        with self.assertRaisesRegex(CaptureError, "fetch_time_budget_exceeded"):
            budget.check("historical", D - DAY, 1440)
        self.assertEqual(budget.calls, {})

    def test_interrupted_reservations_charge_shared_daily_ceiling(self):
        for index in range(3):
            journal = self.journal()
            self.assertEqual(journal.reserve(f"{index}-1", MARKER, START), {str(D): 160})
        self.assertEqual(self.journal().state["usage"][str(D)], 480)
        self.assertEqual(self.journal().reserve("4-1", MARKER, START), {str(D): 0})

    def test_unreadable_allowance_fails_closed(self):
        self.journal().reserve("1-1", MARKER, START)
        self.releases.unreadable = True
        with self.assertRaises(OSError):
            prepare_slot(self.root / "ticket.json", started=START, marker=MARKER, fallback=False,
                         job="2-1", schedule=self.schedule, storage=self.releases)
        self.assertFalse((self.root / "ticket.json").exists())
        self.releases.unreadable = False
        assets = next(iter(self.releases.contents.values()))
        next(iter(assets.values()))["body"] = b"{}"
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.journal()

    def test_oidc_failure_records_both_feeds_without_fetch_or_promotion(self):
        self.seed()
        original = (self.site / "data/v1/latest.json").read_bytes()
        coordinator = self.coordinator()
        coordinator.due_work(transport_failure="aws_role_assumption_failed")
        history = coordinator.warm_history(fetch=False)
        health = coordinator.slot_health(history)
        publish_pilot(coordinator, self.site, health, None)
        self.assertEqual(health["status"], "incomplete")
        self.assertEqual(self.events, [])
        self.assertEqual((self.site / "data/v1/latest.json").read_bytes(), original)
        source_health = read_json(self.site / "data/v1/health.json")["sourceAttempts"]
        self.assertEqual(source_health["daily"][str(D)]["reason"], "aws_role_assumption_failed")
        self.assertEqual(source_health["historical"][str(D - DAY)]["reason"], "aws_role_assumption_failed")

    def test_backfill_cannot_advance_or_mask_live_failure(self):
        coordinator = self.coordinator()
        coordinator.due_work()
        self.assertEqual(coordinator.warm_history()["throughDate"], None)
        self.set_feed("historical", D - DAY)
        coordinator.due_work()
        older = D - 4 * DAY
        self.set_feed("historical", older)
        failure = coordinator.due["daily", D]
        coordinator.warm_history()
        self.assertEqual(coordinator.state["history"][str(older)]["status"], "ok")
        self.assertEqual(coordinator.promoted, D - DAY)
        self.assertEqual(coordinator.state["attempts"]["daily"][str(D)], failure)

    def test_latest_slot_is_ordered_by_slot_clock(self):
        coordinator = self.coordinator(clock=START + timedelta(hours=9), marker="2026-12-11T15:15:00+05:30")
        coordinator.due_work()
        coordinator.slot_health({})
        repair = self.coordinator(clock=START + timedelta(hours=10), state=coordinator.state)
        self.set_feed("historical", D - DAY)
        repair.due_work()
        repair.slot_health({})
        self.assertEqual(repair.state["latestSlot"], "2026-12-11T15:15:00+05:30")

    def test_routing_keeps_daily_mode_default_and_legacy_cron(self):
        schedule = self.schedule
        self.assertEqual(route("auto", "", "workflow_dispatch", "", "", "2026-11-29", True, schedule), "daily")
        self.assertEqual(route("daily", "slot", "workflow_dispatch", "", "", "", False, schedule), "daily")
        self.assertEqual(route("", "", "schedule", schedule.legacy_cron, "", "", False, schedule), "daily")
        for cron in schedule.fallback_crons:
            self.assertEqual(route("", "", "schedule", cron, "", "", False, schedule), "skip")
            self.assertEqual(route("", "slot", "schedule", cron, "", "", False, schedule), "slot")
        self.assertEqual(route("auto", "", "workflow_dispatch", "", MARKER, "", False, schedule), "slot")


if __name__ == "__main__":
    unittest.main()
