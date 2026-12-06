import os
import unittest
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from unittest.mock import patch

from pipeline.__main__ import main, run
from pipeline.archive import Archive
from pipeline.codec import ROOT, parse_timestamp, read_json, timestamp
from pipeline.collect import SOURCES, Capture, CaptureError, Probe
from pipeline.coverage import Coverage, Registry
from pipeline.slot import (
    DAY, JOB_CALLS, Coordinator, FetchBudget, Journal, Schedule, SlotPages, prepare_slot, publish_pilot,
    recover_slot, replay, route,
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
        row = {raw: record[normalized] for normalized, raw in SOURCES[source].fields}
        if source == "historical":
            row["Commodity_Code"] = "1"
        rows.append(row)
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
        rows = [dict(row) for row in self.suite.rows.get(
            (self.source, self.day), rows_for(self.source, self.day, probe.total)
        )]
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
        self.rows = {}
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

    def coordinator(self, *, clock=START, marker=MARKER, state=None, allowance=None, fallback_enabled=False):
        self.clock = clock
        budget = FetchBudget(allowance if allowance is not None else {str(D): JOB_CALLS, str(D + DAY): JOB_CALLS},
                             1440, now=lambda: self.clock, monotonic=lambda: 0)
        return Coordinator(self.archive, state if state is not None else self.journal().state, self.schedule,
                           self.schedule.slot(clock, marker, fallback=False), budget,
                           lambda source, day, stop: ScriptedPages(self, source, day, stop, budget),
                           started=clock, fallback_enabled=fallback_enabled)

    def set_feed(self, source, day, count=2, *, token=1, updated=START):
        self.feed[source, day] = (count, token, updated)

    def seed(self):
        run(NOVEMBER_SEED, ROOT / "data/fixtures/punjab-markets.json", self.archive.path, self.site, seed=True)

    def set_rows(self, source, day, rows, **version):
        self.rows[source, day] = rows
        self.set_feed(source, day, len(rows), **version)

    def publish_slot(self, coordinator):
        coordinator.due_work()
        history = coordinator.warm_history(fetch=False)
        shadow = replay(coordinator, Registry(ROOT / "config/registry"), None)
        publish_pilot(coordinator, self.site, coordinator.slot_health(history), shadow)
        return shadow

    def public(self, shard):
        manifest = read_json(self.site / "data/v1/latest.json")
        return read_json(self.site / manifest["basePath"] / shard)

    def test_projection_checks_winning_feed_code_and_scope(self):
        self.seed()
        target = D - DAY
        rows = rows_for("historical", target, 5)
        rows[1]["Commodity_Code"] = "999"
        del rows[2]["Commodity_Code"]
        rows[4].update(Variety=rows[3]["Variety"], Commodity_Code="999")
        self.set_rows("historical", target, rows)
        # Wheat is reviewed for Punjab historical, but outside the Punjab daily scope.
        self.set_feed("daily", D)
        _, window = self.publish_slot(self.coordinator())
        observations = self.public("quote-observations.json")["days"]
        self.assertEqual([row[2] for row in observations[str(target)]["quotes"]], ["Variety 0"])
        self.assertEqual(observations[str(D)]["quotes"], [])
        self.assertEqual(len(window.days[target].lots), 4)
        self.assertEqual(self.archive.complete_receipts(target)[0].read_records(), rows)

    def test_reporting_only_mandi_keeps_nearest_baseline(self):
        self.seed()
        target = D - DAY
        rows = rows_for("historical", target, 3)
        for row, district, market in zip(rows, ("Sangrur", "Patiala", "Sangrur"),
                                         ("Ahmedgarh APMC", "Ghanaur", "Moonak")):
            row.update(District=district, Market=market, Variety="Other")
        rows[0]["Grade"] = ""
        self.set_rows("historical", target, rows)
        self.publish_slot(self.coordinator())
        markets = {m["id"]: m for m in self.public("markets/pb.json")["markets"]}
        self.assertIn("wheat", markets["pb-ahmedgarh"]["cropIds"])
        self.assertNotIn("pb-ahmedgarh", {q["marketId"] for q in self.public("quotes/pb/wheat.json")["quotes"]})

    def test_admitted_historical_withdrawal_replaces_served_lot(self):
        self.seed()
        target = D - DAY
        self.set_feed("historical", target, 4)
        first = self.coordinator()
        self.publish_slot(first)
        self.assertEqual(len(self.public("quotes/pb/wheat.json")["quotes"]), 4)
        later = START + timedelta(hours=9)
        self.set_feed("historical", target, 3, token=2, updated=later)
        second = self.coordinator(clock=later, state=first.state)
        self.publish_slot(second)
        self.assertEqual(second.due["historical", target]["status"], "ok")
        self.assertEqual([q["variety"] for q in self.public("quotes/pb/wheat.json")["quotes"]],
                         ["Variety 0", "Variety 1", "Variety 2"])

    def test_historical_withdrawal_removes_only_corrected_crop_reports(self):
        self.seed()
        target = D - DAY
        rows = rows_for("historical", target, 4)
        rows[0].update(District="Sangrur", Market="Ahmedgarh APMC")
        rows[1].update(District="Patiala", Market="Ghanaur APMC")
        rows[2].update(District="Sangrur", Market="Moonak")
        self.set_rows("historical", target, rows)
        daily = rows_for("daily", D, 2)
        daily[0].update(district="Patiala", market="Ghanaur APMC")
        self.set_rows("daily", D, daily)
        first = self.coordinator()
        self.publish_slot(first)
        ahmedgarh = ("Punjab", "Sangrur", "Ahmedgarh APMC")
        ghanaur = ("Punjab", "Patiala", "Ghanaur APMC")
        before = {tuple(m["sourceTuple"]): m["cropIds"] for m in self.public("markets/pb.json")["markets"]}
        self.assertIn("wheat", before[ahmedgarh])
        self.assertIn("wheat", before[ghanaur])

        later = START + timedelta(hours=9)
        self.set_rows("historical", target, rows[2:], token=2, updated=later)
        self.feed.pop(("daily", D))
        _, window = self.publish_slot(self.coordinator(clock=later, state=first.state))
        self.assertFalse({rows[0]["Market"], rows[1]["Market"]} &
                         {place[2] for _, place, _, _ in window.days[target].reports})
        after = {tuple(m["sourceTuple"]): m["cropIds"] for m in self.public("markets/pb.json")["markets"]}
        self.assertNotIn("wheat", after[ahmedgarh])
        self.assertIn("wheat", after[ghanaur])
        report = next(r for r in self.public("market-crop-reports.json")["reports"]
                      if tuple(r["sourceTuple"]) == ghanaur and r["sourceCrop"] == "Wheat")
        self.assertEqual((report["firstSeen"], report["lastSeen"]), (str(D), str(D)))

    def test_thinner_intraday_projection_retains_last_good_capture(self):
        self.seed()
        # A complete intraday revision with fewer accepted lots must still pass the legacy guard.
        rows = rows_for("daily", D, 4)
        for row in rows:
            row.update(state="Madhya Pradesh", district="Dewas", market="Dewas")
        self.set_rows("daily", D, rows)
        first = self.coordinator()
        self.publish_slot(first)
        previous = read_json(self.site / "data/v1/latest.json")
        later = START + timedelta(hours=9)
        thinner = [dict(row, **{"min_price": 0, "modal_price": 20, "max_price": 30}) for row in rows]
        self.set_rows("daily", D, thinner[:3], token=2, updated=later)
        self.publish_slot(self.coordinator(clock=later, state=first.state))
        self.assertEqual(read_json(self.site / "data/v1/latest.json"), previous)

    def test_reporting_presence_survives_thinner_intraday_capture(self):
        self.seed()
        rows = rows_for("daily", D, 4)
        for row in rows:
            row.update(state="Madhya Pradesh", district="Dewas", market="Dewas")
        self.set_rows("daily", D, rows)
        first = self.coordinator()
        self.publish_slot(first)
        prior = read_json(self.site / "data/v1/latest.json")
        prior_quotes = self.public("quotes/mp/wheat.json")["quotes"]
        later = START + timedelta(hours=9)
        thinner = [dict(row, min_price=0, modal_price=20, max_price=30) for row in rows[:2]]
        thinner.append(dict(rows[0], state="Punjab", district="Sangrur", market="Ahmedgarh APMC", grade=""))
        self.set_rows("daily", D, thinner, token=2, updated=later)
        self.publish_slot(self.coordinator(clock=later, state=first.state))
        market = next(m for m in self.public("markets/pb.json")["markets"] if m["id"] == "pb-ahmedgarh")
        self.assertIn("wheat", market["cropIds"])
        self.assertEqual(self.public("quotes/mp/wheat.json")["quotes"], prior_quotes)
        self.assertEqual(read_json(self.site / "data/v1/latest.json")["fetchedAt"], prior["fetchedAt"])

    def test_historical_correction_publishes_during_daily_failure_and_survives_retry(self):
        self.seed()
        target = D - DAY
        self.set_feed("historical", target)
        self.set_feed("daily", D)
        first = self.coordinator()
        self.publish_slot(first)
        before = read_json(self.site / "data/v1/latest.json")
        self.assertEqual(before["arrivalDate"], str(D))
        later = START + timedelta(hours=9)
        self.set_feed("historical", target, token=2, updated=later)
        self.feed.pop(("daily", D))
        self.silent_edits.add(("historical", target))
        second = self.coordinator(clock=later, state=first.state)
        self.publish_slot(second)
        self.assertEqual(self.public("quote-observations.json")["days"][str(target)]["quotes"][0][-1][1], 2050)
        manifest = read_json(self.site / "data/v1/latest.json")
        self.assertEqual((manifest["arrivalDate"], manifest["fetchedAt"]), (before["arrivalDate"], before["fetchedAt"]))
        health = read_json(self.site / "data/v1/health.json")
        self.assertEqual((health["targetDate"], health["status"]), (str(D), "empty"))
        self.set_feed("daily", D)
        self.publish_slot(self.coordinator(clock=later + timedelta(hours=6), state=second.state))
        self.assertEqual(self.public("quote-observations.json")["days"][str(target)]["quotes"][0][-1][1], 2050)

    def test_mixed_capture_times_stay_in_shadow(self):
        self.seed()
        target = D - DAY
        fetched = parse_timestamp("2026-12-10T15:15:00+05:30")
        rows = rows_for("daily", target, 2)
        for row in rows:
            row.update(state="Madhya Pradesh", district="Dewas", market="Dewas")
        daily = self.archive.store_source(Capture(target, fetched, fetched, rows, 2, probe=Probe(
            "daily", target, 2, timestamp(fetched), None, 1, target
        )))
        rows = rows_for("historical", target, 2)
        rows[1]["Variety"] = "Variety 2"
        for row in rows:
            row.update(State="Madhya Pradesh", District="Dewas", Market="Dewas")
        self.set_rows("historical", target, rows)
        merged, _ = self.publish_slot(self.coordinator())
        daily_only = next(lot for lot in merged.lots.values() if lot.daily_only)
        self.assertEqual((daily_only.winner.receipt, daily_only.fetched_at),
                         (daily.receipt_sha256, timestamp(fetched)))
        self.assertEqual([q["variety"] for q in self.public("quotes/mp/wheat.json")["quotes"]],
                         ["Variety 0", "Variety 2"])

    def test_archive_only_slot_recovery_uses_v2_and_preserves_live_failure(self):
        self.seed()
        target = D - DAY
        self.set_feed("historical", target)
        coordinator = self.coordinator()
        coordinator.due_work()
        receipt = self.archive.complete_receipts(target)[0]
        self.assertEqual(receipt.schema_version, 2)
        coordinator.due_work(transport_failure="aws_role_assumption_failed")
        publish_pilot(coordinator, self.site, coordinator.slot_health({}), None)
        prior_health = read_json(self.site / "data/v1/health.json")
        control = self.releases
        storage = self.releases
        self.events.clear()
        with (patch("sys.argv", ["pipeline", "slot-recover", "--date", str(target), "--archive-dir",
                                str(self.archive.path), "--output-dir", str(self.site), "--prior-dir", str(self.site)]),
              patch("pipeline.slot.ControlReleases", return_value=control),
              patch("pipeline.slot.Releases", return_value=storage), patch("pipeline.__main__.utc_now", return_value=START),
              patch.object(storage, "restore_archive", create=True) as restore,
              patch.object(storage, "save", create=True) as save,
              patch.dict(os.environ, {"GITHUB_RUN_ID": "47", "GITHUB_RUN_ATTEMPT": "1"})):
            try:
                status = main()
            except SystemExit as error:
                status = error.code
            self.assertEqual(status, 0)
        restore.assert_called()
        save.assert_called_once()
        manifest = read_json(self.site / "data/v1/latest.json")
        self.assertEqual((manifest["arrivalDate"], manifest["fetchedAt"]), (str(target), timestamp(receipt.fetched_at)))
        health = read_json(self.site / "data/v1/health.json")
        for field in ("targetDate", "attemptedAt", "status", "reason", "slotHealth", "sourceAttempts"):
            self.assertEqual(health[field], prior_health[field])
        self.assertEqual(health["captureHistory"]["throughDate"], str(target))
        self.assertEqual(self.events, [])

    def test_slot_recovery_routes_without_role_or_reservation(self):
        for mode, default in (("slot", ""), ("auto", "slot")):
            self.assertEqual(route(mode, default, "workflow_dispatch", "", "", str(D - DAY), True,
                                   self.schedule), "slot-recover")

    def test_slot_recovery_replays_verified_legacy_daily_receipt(self):
        self.seed()
        target = D - DAY
        fetched = parse_timestamp("2026-12-10T15:15:00+05:30")
        rows = rows_for("daily", target, 2)
        rows[1].update(district="Patiala", market="Ghanaur APMC")
        daily = self.archive.store(Capture(target, fetched, fetched, rows, 1), Coverage(ROOT))
        self.assertEqual(daily.schema_version, 1)

        with (patch("pipeline.slot.ControlReleases", return_value=self.releases),
              patch("pipeline.slot.Releases", return_value=self.releases),
              patch.object(self.releases, "restore_archive", create=True),
              patch.object(self.releases, "save", create=True) as save):
            with self.assertRaisesRegex(ValueError, "No admissible source-aware receipt"):
                recover_slot(target, self.archive.path, self.site, self.site, job="47-1",
                             bundle_saved=lambda: None, now=START)
            save.assert_not_called()
            self.assertEqual(self.journal().state["inventory"], {})

            final = self.archive.store_source(Capture(target, START, START, rows_for("historical", target, 2), 1,
                                                      probe=Probe("historical", target, 2, timestamp(START),
                                                                  None, 1, target)))
            self.assertTrue(recover_slot(target, self.archive.path, self.site, self.site, job="47-2",
                                         bundle_saved=lambda: None, now=START))
            save.assert_called_once()

        journal = self.journal()
        self.assertCountEqual(journal.state["inventory"][str(target)], [daily.receipt_sha256, final.receipt_sha256])
        coordinator = self.coordinator(state=journal.state)
        merged, _ = replay(coordinator, Registry(ROOT / "config/registry"), journal.checkpoint())
        lot = next(lot for lot in merged.lots.values() if lot.daily_only)
        self.assertEqual((lot.winner.receipt, lot.fetched_at), (daily.receipt_sha256, timestamp(fetched)))
        market = next(m for m in self.public("markets/pb.json")["markets"]
                      if m["sourceTuple"] == ["Punjab", "Patiala", "Ghanaur APMC"])
        self.assertIn("wheat", market["cropIds"])
        self.assertEqual(self.events, [])

    def test_incomplete_slot_retry_includes_enabled_fallback(self):
        afternoon = parse_timestamp("2026-12-11T15:15:05+05:30")
        coordinator = self.coordinator(clock=afternoon, marker="2026-12-11T15:15:00+05:30",
                                       fallback_enabled=True)
        coordinator.due_work()
        health = coordinator.slot_health({})
        self.assertEqual(health["status"], "incomplete")
        self.assertEqual(health["nextAttemptAt"], "2026-12-11T10:45:00Z")
        self.assertEqual(coordinator.due["daily", D]["nextAttemptAt"], health["nextAttemptAt"])
        after_fallback = afternoon + timedelta(hours=1)
        self.assertEqual(self.schedule.next(after_fallback, fallbacks=True), "2026-12-11T11:45:00Z")
        self.assertEqual(self.schedule.next(after_fallback), "2026-12-11T15:45:00Z")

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

    def test_queued_evening_slot_stays_incomplete_after_midnight(self):
        self.seed()
        marker = "2026-12-11T21:15:00+05:30"
        after_midnight = parse_timestamp("2026-12-12T00:05:00+05:30")
        coordinator = self.coordinator(clock=after_midnight, marker=marker)
        self.set_feed("historical", D, updated=after_midnight)
        self.set_feed("daily", D + DAY, updated=after_midnight)
        self.publish_slot(coordinator)

        self.assertEqual([receipt.source for receipt in self.archive.complete_receipts(D)], ["historical"])
        self.assertEqual([receipt.source for receipt in self.archive.complete_receipts(D + DAY)], ["daily"])
        self.assertNotIn(("probe", "daily", D), self.events)
        health = read_json(self.site / "data/v1/health.json")
        self.assertEqual((health["targetDate"], health["status"]), (str(D + DAY), "ok"))
        self.assertEqual(health["sourceAttempts"]["historical"][str(D)]["status"], "ok")
        self.assertEqual((health["slotHealth"]["slot"], health["slotHealth"]["status"]), (marker, "incomplete"))
        self.assertEqual(health["slotHealth"]["reason"], "missed_slot_date")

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
