import gzip
import os
import shutil
import subprocess
import unittest
from contextlib import ExitStack
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import dedent
from urllib.error import HTTPError
from urllib.parse import urlsplit
from unittest.mock import patch
from zipfile import ZipFile

from pipeline.__main__ import run
from pipeline.archive import Archive, write_json
from pipeline.codec import ROOT, decode, digest, encode, parse_timestamp, read_json
from pipeline.collect import Capture, CaptureError, Probe
from scripts.ci.releases import VERSION, Releases, main, recover, unpack

DAY = date(2026, 11, 29)
FIXTURES = ROOT / "data/fixtures"
TEST_TMP = ROOT / "pipeline/.tmp"


def setUpModule():
    TEST_TMP.mkdir(exist_ok=True)


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(TemporaryDirectory(dir=TEST_TMP)))
        self.assets = {}
        self.fail_bundle = None
        stack.enter_context(patch.dict(os.environ, {"GITHUB_REPOSITORY": "owner/mandi-pulse"}))
        stack.enter_context(patch("scripts.ci.releases.gh", side_effect=self.github))
        stack.enter_context(patch("urllib.request.OpenerDirector.open",
                                  side_effect=AssertionError("HTTP disabled in release tests")))

    def github(self, *args):
        """Return the response shapes used from gh without a network or credentials."""
        endpoint = "repos/owner/mandi-pulse/releases"
        if args == ("api", "--paginate", "--slurp", f"{endpoint}?per_page=100"):
            return encode([[{"draft": False, "tag_name": tag, "id": tag} for tag in self.assets]])
        if args[:3] == ("api", "--paginate", "--slurp"):
            tag = args[3].removeprefix(f"{endpoint}/").removesuffix("/assets?per_page=100")
            return encode([[asset for asset, _ in self.assets[tag].values()]])
        if args[0] == "api" and args[1].startswith(f"{endpoint}/tags/"):
            return encode({"id": args[1].split("/")[-1]})
        if args[0] == "api" and args[1].startswith(f"{endpoint}/assets/"):
            asset_id = int(args[1].split("/")[-1])
            self.assertEqual(args[2:], ("-H", "Accept: application/octet-stream"))
            return next(data for assets in self.assets.values() for meta, data in assets.values()
                        if meta["id"] == asset_id)
        if args[:2] == ("release", "create"):
            self.assertNotIn(args[2], self.assets)
            self.assets[args[2]] = {}
            return b""
        if args[:2] == ("release", "upload"):
            assets = self.assets[args[2]]
            for filename in args[5:]:
                path = Path(filename)
                if path.name == self.fail_bundle:
                    raise subprocess.CalledProcessError(1, ["gh", "release", "upload"])
                self.assertNotIn(path.name, assets)
                data = path.read_bytes()
                asset_id = 1 + sum(map(len, self.assets.values()))
                assets[path.name] = ({
                    "name": path.name, "id": asset_id, "state": "uploaded", "size": len(data),
                    "created_at": "2026-11-29T21:00:00Z", "digest": "sha256:" + sha256(data).hexdigest(),
                }, data)
            return b""
        self.fail(f"Unexpected gh call {args}")

    def publish_bundle(self, run_id, *, fetched_at, seed=False):
        runner = self.root / str(run_id)
        site, archive, prior = runner / "site", runner / "archive", runner / "prior"
        storage = Releases()
        storage.get_bundle(site, "")
        if site.exists():
            shutil.copytree(site, prior)
            storage.restore_archive(archive, site, DAY)
        fixture = read_json(FIXTURES / "punjab-markets.json")
        fixture["metadata"]["fetched_at"] = fetched_at
        replay = runner / "replay.json"
        write_json(replay, fixture)
        manifest = run(DAY, replay, archive, site, seed=seed)
        if not prior.exists():
            shutil.copytree(site, prior)
        storage.save(archive, site, prior, f"bundle-2026-11-{run_id}-1.zip")
        return manifest

    def test_two_feed_slot_commits_raw_receipt_bundle_and_shadow_through_release_interfaces(self):
        from pipeline.slot import ControlReleases, Journal, Schedule, finish_slot, prepare_slot

        self.publish_bundle(810, fetched_at="2026-11-29T12:00:00Z", seed=True)
        runner = self.root / "slot-runner"
        runner.mkdir()
        ticket, site, prior, archive = (runner / name for name in ("ticket", "site", "prior", "archive"))
        started = parse_timestamp("2026-12-11T06:15:05+05:30")
        marker = "2026-12-11T06:15:00+05:30"
        schedule = Schedule()
        self.assertEqual(prepare_slot(ticket, started=started, marker=marker, fallback=False,
                                      job="811-1", schedule=schedule), ("slot", True))
        self.assertEqual(Journal(ControlReleases(), runner).state["usage"], {"2026-12-11": 160})
        Releases().get_bundle(site, "")
        shutil.copytree(site, prior)

        class FixturePages:
            def __init__(self, key, target, source, budget, deadline):
                self.day, self.source, self.budget = target, source, budget
                self.target = date(2026, 12, 10)

            def charge(self):
                key = "2026-12-11"
                self.budget.calls[key] = self.budget.calls.get(key, 0) + 1

            def probe(self):
                self.charge()
                has_rows = self.source == "historical" and self.day == self.target
                return Probe(self.source, self.day, 2 if has_rows else 0, "2026-12-11T00:00:00Z",
                             None, "fixture", self.day if has_rows else None)

            def collect(self, probe, *, now):
                self.charge()
                records = [{"State": "Punjab", "District": "Ludhiana", "Market": "Ludhiana",
                            "Commodity": "Wheat", "Variety": variety, "Grade": "FAQ",
                            "Arrival_Date": "10/12/2026", "Min_Price": 1900, "Modal_Price": 2000,
                            "Max_Price": 2100}
                           for variety in ("Other", "Dara")]
                return Capture(self.day, now(), parse_timestamp(probe.updated_date), records, 2, probe=probe)

        with patch("pipeline.slot.SlotPages", FixturePages), patch("pipeline.slot.load_key", return_value="fixture"):
            self.assertEqual(finish_slot(ticket, archive, site, prior, transport_failure=None, now=lambda: started), 0)

        monthly = self.assets["data-archive-2026-12"]
        raw, receipt = [asset for name, (asset, _) in monthly.items() if name.startswith("2026-12-10-")]
        self.assertTrue(raw["name"].endswith(".json.gz"))
        self.assertIn("-capture-", receipt["name"])
        self.assertLess(raw["id"], receipt["id"])
        self.assertLess(receipt["id"], monthly["bundle-2026-12-811-1.zip"][0]["id"])
        restored = self.root / "restored-slot"
        Releases().get_bundle(restored, "")
        self.assertEqual(read_json(restored / VERSION / "latest.json")["arrivalDate"], "2026-12-10")
        self.assertEqual(read_json(restored / VERSION / "health.json")["slotHealth"]["slot"], marker)
        journal = Journal(ControlReleases(), runner)
        self.assertEqual(journal.state["usage"], {"2026-12-11": 7})
        self.assertEqual(journal.state["reservations"], {})
        self.assertEqual(decode(journal.checkpoint()[1])["schemaVersion"], 2)
        control = self.assets["capture-control-2026-12"]
        merged = decode(gzip.decompress(control[journal.state["mergedDay"][1]][1]))
        self.assertEqual((merged["quoteDate"], merged["dayStatus"]), ("2026-12-10", "final"))
        self.assertEqual(prepare_slot(ticket, started=started + timedelta(hours=1), marker="", fallback=True,
                                      job="812-1", schedule=schedule), ("skip", False))

    def test_slot_recovery_rejects_corrupt_raw_then_rebuilds_from_release(self):
        from pipeline.coverage import Coverage
        from pipeline.publish import record_failure
        from pipeline.slot import ReleaseArchive, recover_slot

        served = self.publish_bundle(820, fetched_at="2026-11-29T12:00:00Z", seed=True)
        runner = self.root / "archive-recovery"
        site, prior, archive = (runner / name for name in ("site", "prior", "archive"))
        storage = Releases()
        storage.get_bundle(site, "")
        shutil.copytree(site, prior)
        day, target = date(2026, 12, 11), date(2026, 12, 10)
        now = parse_timestamp("2026-12-11T15:15:00+05:30")
        fetched = parse_timestamp("2026-12-11T06:15:05+05:30")
        updated = "2026-12-11T00:00:00Z"
        failure = CaptureError("aws_role_assumption_failed")
        record_failure(site, Coverage(ROOT), now, day, failure)
        failure_health = read_json(site / VERSION / "health.json")
        records = [{"State": "Punjab", "District": "Ludhiana", "Market": "Ludhiana", "Commodity": "Wheat",
                    "Commodity_Code": "1", "Variety": variety, "Grade": "FAQ", "Arrival_Date": "10/12/2026",
                    "Min_Price": 1900, "Modal_Price": 2000, "Max_Price": 2100} for variety in ("Other", "Dara")]
        probe = Probe("historical", target, len(records), updated, None, "fixture", target)
        receipt = ReleaseArchive(archive, storage).store_source(
            Capture(target, fetched, parse_timestamp(updated), records, 2, probe=probe)
        )
        # A fresh runner has only the Release assets after the original runner lost its workspace.
        shutil.rmtree(archive)
        monthly = self.assets["data-archive-2026-12"]
        name = f"{target}-{receipt.raw_path.name}"
        metadata, body = monthly[name]
        corrupt = gzip.compress(encode([{}]), mtime=0)
        monthly[name] = ({**metadata, "size": len(corrupt), "digest": "sha256:" + sha256(corrupt).hexdigest()},
                         corrupt)
        saved = []

        def mark_saved():
            saved.append(True)

        with (patch("pipeline.slot.load_key", side_effect=AssertionError("Recovery must not load the key")),
              patch("pipeline.slot.SlotPages", side_effect=AssertionError("Recovery must not probe"))):
            with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                recover_slot(target, archive, site, prior, job="821-1", bundle_saved=mark_saved, now=now)
            self.assertEqual(read_json(site / VERSION / "latest.json"), served)
            self.assertEqual(saved, [])
            monthly[name] = (metadata, body)
            self.assertTrue(recover_slot(target, archive, site, prior, job="822-1", bundle_saved=mark_saved, now=now))
        self.assertEqual(saved, [True])
        rebuilt = runner / "restored"
        Releases().get_bundle(rebuilt, "bundle-2026-12-822-1.zip")
        manifest = read_json(rebuilt / VERSION / "latest.json")
        quotes = read_json(rebuilt / manifest["basePath"] / "quotes/pb/wheat.json")["quotes"]
        self.assertEqual((manifest["arrivalDate"], parse_timestamp(manifest["fetchedAt"])), (str(target), fetched))
        self.assertEqual([quote["variety"] for quote in quotes], ["Dara", "Other"])
        health = read_json(rebuilt / VERSION / "health.json")
        for field in ("targetDate", "status", "reason", "attemptedAt", "nextAttemptAt"):
            self.assertEqual(health[field], failure_health[field])

    def test_recovers_complete_receipt_after_only_bundle_upload_fails(self):
        served = self.publish_bundle(200, fetched_at="2026-11-29T12:00:00Z", seed=True)
        self.fail_bundle = "bundle-2026-11-201-1.zip"
        with self.assertRaises(subprocess.CalledProcessError):
            self.publish_bundle(201, fetched_at="2026-11-29T16:00:00Z")
        captured = read_json(self.root / "201/site" / VERSION / "latest.json")
        self.fail_bundle = None
        site, archive, prior = (self.root / name for name in ("retry", "archive", "prior"))
        storage = Releases()
        storage.get_bundle(site, "")
        self.assertEqual(read_json(site / VERSION / "latest.json"), served)
        shutil.copytree(site, prior)
        storage.restore_archive(archive, site, DAY)
        self.assertEqual(len(list(archive.glob("*/captures/*.json"))), 2)
        after_midnight = datetime(2026, 11, 29, 19, tzinfo=timezone.utc)
        empty_page = {"status": "ok", "offset": 0, "total": 0, "count": 0, "records": []}
        live_retry = self.root / "live-retry"
        shutil.copytree(site, live_retry)
        with (patch.dict(os.environ, {"DATA_GOV_IN_API_KEY": "offline-test-key"}),
              patch("pipeline.__main__.utc_now", return_value=after_midnight),
              patch("pipeline.__main__.LivePages") as upstream):
            upstream.return_value.return_value = empty_page
            with self.assertRaisesRegex(CaptureError, "no_rows"):
                run(DAY, None, archive, live_retry)
            self.assertEqual(read_json(live_retry / VERSION / "latest.json"), served)
            upstream.reset_mock()
            with patch("sys.argv", ["releases", "recover", str(archive), str(site), DAY.isoformat()]):
                main()
            upstream.assert_not_called()
        Releases().save(archive, site, prior, "bundle-2026-11-202-1.zip")
        deployed = self.root / "deployed"
        Releases().get_bundle(deployed, "")
        self.assertEqual(read_json(deployed / VERSION / "latest.json"), captured)
        health = read_json(deployed / VERSION / "health.json")
        self.assertEqual(health["lastComplete"]["releaseId"], captured["releaseId"])
        self.assertEqual((health["status"], health["attemptedAt"]), ("ok", captured["fetchedAt"]))

    def test_recovery_requires_an_archived_live_receipt(self):
        seed = self.publish_bundle(203, fetched_at="2026-11-29T12:00:00Z", seed=True)
        site, archive = self.root / "site", self.root / "archive"
        storage = Releases()
        storage.get_bundle(site, "")
        storage.restore_archive(archive, site, DAY)
        with self.assertRaisesRegex(ValueError, "No archived live capture receipt"):
            recover(archive, site, DAY)
        self.assertEqual(read_json(site / VERSION / "latest.json"), seed)

    def test_failed_deployment_does_not_displace_served_shards(self):
        manifest_a = self.publish_bundle(300, fetched_at="2026-11-29T12:00:00Z")
        served = self.root / "empty-origin"
        pages_url = "https://owner.github.io/mandi-pulse"

        def public_pages(request, *, timeout):
            relative = urlsplit(request.full_url).path.removeprefix("/mandi-pulse/")
            self.assertTrue(relative.startswith("data/v1/") or relative == "data/v2/latest.json")
            path = served / relative
            if not path.is_file():
                raise HTTPError(request.full_url, 404, "Not found", {}, None)
            return BytesIO(path.read_bytes())

        storage = Releases()
        initial = self.root / "initial"
        storage.get_bundle(initial, "")
        with patch("scripts.ci.releases.urlopen", side_effect=public_pages):
            storage.prepare_deployment(initial, pages_url)
            served = initial
            manifest_b = self.publish_bundle(301, fetched_at="2026-11-29T13:00:00Z")
            failed = self.root / "failed"
            Releases().get_bundle(failed, "")
            Releases().prepare_deployment(failed, pages_url)
            # The Pages deployment for B fails, leaving A on the public origin.
            manifest_c = self.publish_bundle(302, fetched_at="2026-11-29T14:00:00Z")
            candidate = self.root / "candidate"
            Releases().get_bundle(candidate, "")
            self.assertFalse((candidate / manifest_a["cataloguePath"]).exists())
            Releases().prepare_deployment(candidate, pages_url)
            self.assertEqual(read_json(candidate / VERSION / "latest.json"), manifest_c)
            self.assertTrue((candidate / manifest_a["cataloguePath"]).is_file())
            self.assertFalse((candidate / manifest_b["basePath"]).exists())
            for path in (served / manifest_a["basePath"]).rglob("*"):
                if path.is_file():
                    self.assertEqual((candidate / path.relative_to(served)).read_bytes(), path.read_bytes())

            served = candidate  # C succeeds. A still backs cached manifests on a redeploy of C.
            redeploy = self.root / "redeploy"
            Releases().get_bundle(redeploy, "")
            Releases().prepare_deployment(redeploy, pages_url)
            self.assertTrue((redeploy / manifest_a["cataloguePath"]).is_file())
            self.assertFalse((redeploy / manifest_b["cataloguePath"]).exists())

            rollback = self.root / "rollback"
            Releases().get_bundle(rollback, "bundle-2026-11-301-1.zip")
            Releases().prepare_deployment(rollback, pages_url)
            self.assertEqual(read_json(rollback / VERSION / "latest.json"), manifest_b)
            self.assertTrue((rollback / manifest_c["cataloguePath"]).is_file())
            self.assertFalse((rollback / manifest_a["cataloguePath"]).exists())

    def test_release_fixture_blocks_http_even_if_key_is_loaded(self):
        with (patch("pipeline.__main__.load_key", return_value="offline-test-key"),
              patch("urllib.request.OpenerDirector._open", side_effect=AssertionError("HTTP transport reached"))
              as transport):
            with self.assertRaisesRegex(AssertionError, "HTTP disabled in release tests"):
                run(DAY, None, self.root / "archive", self.root / "site")
            transport.assert_not_called()

    def test_carry_forward_survives_bundle_restore_without_prior_raw_files(self):
        prior = self.publish_bundle(401, fetched_at="2026-11-29T16:00:00Z")
        runner = self.root / "fresh-runner"
        site, archive = runner / "site", runner / "archive"
        Releases().get_bundle(site, "")
        observations = read_json(site / prior["basePath"] / "quote-observations.json")
        self.assertEqual(observations["releaseId"], prior["releaseId"])
        self.assertFalse(archive.exists())

        day = DAY + timedelta(days=1)
        fixture = read_json(FIXTURES / "punjab-markets.json")
        fixture["records"] = [{**fixture["records"][0], "arrival_date": day.strftime("%d/%m/%Y")}]
        fixture["metadata"] = {"fetched_at": f"{day}T02:00:00Z", "total": 1}
        replay = runner / "replay.json"
        write_json(replay, fixture)
        release = run(day, replay, archive, site)
        shard = read_json(site / release["basePath"] / "quotes/pb/radish.json")
        self.assertEqual(shard["quotes"], [])
        rows = shard["carriedQuotes"]
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(q["carriedForward"] and q["arrivalDate"] == str(DAY)
                            and q["fetchedAt"] == prior["fetchedAt"] for q in rows))

    def test_bundle_only_historical_maize_repair_preserves_active_wheat_capture(self):
        def replay(day, commodity, *extra_rows):
            records = [{
                "state": "Madhya Pradesh", "district": "Indore", "market": "Indore APMC",
                "commodity": commodity, "variety": commodity, "grade": "FAQ", "min_price": 900,
                "modal_price": 1000, "max_price": 1100, "arrival_date": day.strftime("%d/%m/%Y"),
            }]
            records.extend({**records[0], **row} for row in extra_rows)
            path = self.root / f"{day}.json"
            write_json(path, {
                "records": records,
                "metadata": {"fetched_at": f"{day}T12:00:00Z", "total": len(records),
                             "source_updated_at": f"{day}T11:00:00Z"},
            })
            return path

        latest_day = DAY + timedelta(days=1)
        site, archive, prior = (self.root / name for name in ("site", "archive", "prior"))
        wheat = replay(latest_day, "Wheat", {"modal_price": 50, "min_price": 40, "variety": "Other"})
        active = run(latest_day, wheat, archive, site)
        original = read_json(site / active["basePath"] / "health.json")
        self.assertIn(str(DAY), original["missingDates"])
        self.assertEqual((original["quality"]["raw"], original["quality"]["screened"]), (2, 1))
        shutil.copytree(site, prior)
        storage = Releases()
        storage.save(archive, site, prior, "bundle-2026-11-501-1.zip")

        restored, empty_archive = (self.root / name for name in ("restored", "empty-archive"))
        storage.get_bundle(restored, "")
        self.assertFalse(empty_archive.exists())
        maize = replay(DAY, "Maize")
        repaired = run(DAY, maize, empty_archive, restored)
        self.assertNotEqual(repaired["releaseId"], active["releaseId"])
        self.assertEqual(read_json(restored / VERSION / "latest.json"), repaired)
        for key in ("arrivalDate", "fetchedAt", "sourceUpdatedAt", "captureSha256"):
            self.assertEqual(repaired[key], active[key])
        base = restored / repaired["basePath"]
        for health in (read_json(base / "health.json"), read_json(restored / VERSION / "health.json")):
            self.assertNotIn(str(DAY), health["missingDates"])
            for key in ("quality", "coverage", "targetDate", "receivedRows", "attemptedAt"):
                self.assertEqual(health[key], original[key])
            self.assertEqual(health["qualityReleaseId"], repaired["releaseId"])
        shard = read_json(base / "quotes/mp/maize.json")
        self.assertEqual(shard["quotes"], [])
        carried, = shard["carriedQuotes"]
        self.assertEqual((carried["arrivalDate"], carried["modal"]), (str(DAY), 1000))
        history = read_json(base / f"history/mp/maize/{carried['marketId']}.json")["series"][0]["days"]
        self.assertEqual([(row["date"], row["modal"]) for row in history[-2:]],
                         [(str(DAY), 1000), (str(latest_day), None)])
        self.assertEqual(run(DAY, maize, empty_archive, restored), repaired)

        # A later thin receipt on the restored runner must not block a subsequent historical correction.
        thin = read_json(wheat)
        thin["records"] = thin["records"][1:]
        thin["metadata"].update(total=1, fetched_at=f"{latest_day}T15:00:00Z")
        write_json(wheat, thin)
        self.assertEqual(run(latest_day, wheat, empty_archive, restored), repaired)
        correction = read_json(maize)
        correction["metadata"]["fetched_at"] = f"{DAY}T15:00:00Z"
        correction["records"][0]["modal_price"] = 1050
        write_json(maize, correction)
        corrected = run(DAY, maize, empty_archive, restored)
        self.assertNotEqual(corrected["releaseId"], repaired["releaseId"])
        self.assertEqual(corrected["captureSha256"], active["captureSha256"])
        base = restored / corrected["basePath"]
        self.assertEqual(read_json(base / "quotes/mp/maize.json")["carriedQuotes"][0]["modal"], 1050)
        health = read_json(restored / VERSION / "health.json")
        self.assertEqual(health["quality"], original["quality"])
        self.assertEqual((health["reason"], health["receivedRows"]), ("same_day_thinner_capture", 1))

    def test_history_and_failed_attempt_survive_fresh_runners(self):
        first = self.root / "first"
        site, archive, prior = first / "site", first / "archive", first / "prior"
        Releases().get_bundle(site, "")
        self.assertFalse(site.exists())
        seed = run(DAY, FIXTURES / "punjab-markets.json", archive, site, seed=True)
        shutil.copytree(site, prior)
        # Give the complete replay a later receipt while keeping the same raw rows.
        fixture = read_json(FIXTURES / "punjab-markets.json")
        fixture["metadata"]["fetched_at"] = "2026-11-29T16:00:00Z"
        replay = first / "replay.json"
        write_json(replay, fixture)
        live = run(DAY, replay, archive, site)
        self.assertNotIn("captureKind", live)
        first_bundle = "bundle-2026-11-100-1.zip"
        Releases().save(archive, site, prior, first_bundle)

        second = self.root / "second"
        site, archive, prior = second / "site", second / "archive", second / "prior"
        Releases().get_bundle(site, "")
        Releases().restore_archive(archive, site, DAY)
        report_shard = read_json(site / live["basePath"] / "market-crop-reports.json")
        self.assertEqual(report_shard["releaseId"], live["releaseId"])
        self.assertIn({"sourceTuple": ["Punjab", "Hoshiarpur", "Tanda Urmur APMC"],
                       "sourceCrop": "Raddish", "firstSeen": str(DAY), "lastSeen": str(DAY)},
                      report_shard["reports"])
        self.assertEqual(len(list(archive.rglob("*.json.gz"))), 1)
        self.assertEqual(len(list(archive.glob("*/captures/*.json"))), 2)
        shutil.copytree(site, prior)
        attempted_at = datetime(2026, 11, 29, 17, tzinfo=timezone.utc)
        with (patch.dict(os.environ, {"DATA_GOV_IN_API_KEY": ""}),
              patch("pipeline.__main__.utc_now", return_value=attempted_at)):
            with self.assertRaisesRegex(CaptureError, "missing_or_invalid_api_key"):
                run(DAY, None, archive, site)
        # An interrupted publish can leave an unreferenced directory beside the retained releases.
        (site / VERSION / "r" / ("a" * 64)).mkdir()
        Releases().save(archive, site, prior, "bundle-2026-11-101-1.zip")

        deployed = self.root / "deployed"
        Releases().get_bundle(deployed, "")
        self.assertEqual(read_json(deployed / VERSION / "latest.json"), live)
        health = read_json(deployed / VERSION / "health.json")
        self.assertEqual(health["status"], "failed")
        self.assertEqual(health["lastComplete"]["releaseId"], live["releaseId"])
        self.assertEqual({path.name for path in (deployed / VERSION / "r").iterdir()},
                         {seed["releaseId"], live["releaseId"]})
        self.assertEqual(len(self.assets["data-archive-2026-11"]), 5)

        rollback = self.root / "rollback"
        Releases().get_bundle(rollback, first_bundle)
        self.assertEqual(read_json(rollback / VERSION / "health.json")["deploymentNote"], "operator_rollback")

    def test_invalid_archive_path_cannot_escape_the_site(self):
        bundle = self.root / "malformed.zip"
        with ZipFile(bundle, "w") as output:
            output.writestr("../outside.json", "{}")
        with self.assertRaisesRegex(ValueError, "Unexpected file"):
            unpack(bundle, self.root / "site")
        self.assertFalse((self.root / "outside.json").exists())

    def test_role_assumption_failure_saves_health_before_failing_the_run(self):
        active = self.publish_bundle(500, fetched_at="2026-11-29T16:00:00Z")
        runner = self.root / "runner"
        site, archive, prior = (runner / name for name in ("site", "archive", "prior"))
        target = date(2026, 12, 31)
        storage = Releases()
        storage.get_bundle(site, "")
        shutil.copytree(site, prior)
        storage.restore_archive(archive, site, target)
        self.assertEqual(list(archive.iterdir()), [])  # No raw assets in the restored date window.

        workflow = (ROOT / ".github/workflows/capture.yml").read_text(encoding="utf-8")
        failure_step = workflow.split("        id: aws_failure\n", 1)[1].split("\n      - name:", 1)[0]
        failure_script = dedent(failure_step.split("        run: |\n", 1)[1])
        # Simulate the failed AWS step by running its failure branch. Allow only the offline CLI.
        guard = '''python3() {
            [[ "$1 $2 $3" == "-m scripts.ci.releases record-aws-failure" ]] || return 99
            command python3 "$@"
        }
        '''
        recorded = subprocess.run(
            ["bash", "-ec", guard + failure_script], cwd=ROOT,
            env={**os.environ, "SITE_DIR": str(site), "PRIOR_DIR": str(prior), "CAPTURE_DATE": str(target)},
            capture_output=True, text=True,
        )
        self.assertEqual(recorded.returncode, 0, recorded.stderr)
        storage.save(archive, site, prior, "bundle-2026-12-501-1.zip")

        deployed = self.root / "deployed"
        Releases().get_bundle(deployed, "")
        self.assertEqual((deployed / VERSION / "latest.json").read_bytes(),
                         (prior / VERSION / "latest.json").read_bytes())
        health = read_json(deployed / VERSION / "health.json")
        self.assertEqual((health["status"], health["reason"], health["targetDate"]),
                         ("failed", "aws_role_assumption_failed", str(target)))
        self.assertEqual(health["lastComplete"]["releaseId"], active["releaseId"])
        self.assertEqual((health["expectedRows"], health["receivedRows"]), (None, 0))
        self.assertIn(str(target), health["missingDates"])
        report_script = workflow.split("        id: result\n", 1)[1].split("        run: ", 1)[1].strip()
        self.assertEqual(subprocess.run(["bash", "-ec", report_script]).returncode, 1)

    def test_role_assumption_failure_for_a_past_target_preserves_newer_gaps(self):
        self.publish_bundle(502, fetched_at="2026-11-29T16:00:00Z")
        site, archive = self.root / "site", self.root / "archive"
        Releases().get_bundle(site, "")
        later_target = date(2026, 11, 30)
        with self.assertRaisesRegex(CaptureError, "no_rows"):
            run(later_target, FIXTURES / "empty-capture.json", archive, site)
        health_file = site / VERSION / "health.json"
        previous = read_json(health_file)
        with patch("sys.argv", ["releases", "record-aws-failure", str(site), str(DAY)]):
            main()
        health = read_json(health_file)
        self.assertEqual((health["status"], health["reason"], health["targetDate"]),
                         ("failed", "aws_role_assumption_failed", str(DAY)))
        self.assertIn(str(later_target), health["missingDates"])
        self.assertEqual(health["missingDates"], previous["missingDates"])


    def store_historical(self, archive, day, *, fetch_delay=0):
        update = "2026-12-02T00:00:00Z"
        fetched = parse_timestamp("2026-12-02T01:00:00Z") + timedelta(minutes=fetch_delay)
        rows = [{"Arrival_Date": day.strftime("%d/%m/%Y"), "Commodity_Code": "0012"}]
        probe = Probe("historical", day, 1, update, None, "2.0", day)
        receipt = Archive(archive).store_source(Capture(day, fetched, parse_timestamp(update), rows, 2, probe=probe))
        return receipt, probe

    def test_interrupted_raw_upload_recovers_before_bundle_and_keeps_pilot_pointer(self):
        pilot = self.publish_bundle(600, fetched_at="2026-11-29T12:00:00Z")
        runner = self.root / "600"
        site, archive, prior = (runner / name for name in ("site", "archive", "prior"))
        new_day = date(2026, 12, 1)
        before = {path.relative_to(site): path.read_bytes() for path in site.rglob("*") if path.is_file()}
        receipt, probe = self.store_historical(archive, new_day)
        self.assertEqual(run(DAY, runner / "replay.json", archive, site), pilot)
        self.assertEqual({path.relative_to(site): path.read_bytes() for path in site.rglob("*") if path.is_file()},
                         before)
        asset = f"{new_day}-capture-{receipt.receipt_sha256}.json"
        self.fail_bundle = asset
        with self.assertRaises(subprocess.CalledProcessError):
            Releases().save(archive, site, prior, "bundle-2026-12-601-1.zip")
        december = self.assets["data-archive-2026-12"]
        raw_asset = f"{new_day}-{receipt.raw_path.name}"
        self.assertEqual(list(december), [raw_asset])

        # A retry without the original volume restores the orphan and verifies it before writing a receipt.
        restored = self.root / "restored"
        retry_archive = self.root / "retry-archive"
        storage = Releases()
        storage.get_bundle(restored, "")
        before = (restored / VERSION / "latest.json").read_bytes()
        self.assertEqual(read_json(restored / VERSION / "latest.json"), pilot)
        with patch.object(storage, "download", wraps=storage.download) as download:
            storage.restore_archive(retry_archive, restored, new_day)
        transferred = [args[0]["name"] for args, _ in download.call_args_list]
        self.assertIn("-capture-", transferred[0])  # The November receipt precedes both raw transfers.
        self.assertEqual(Archive(retry_archive).complete_receipts(new_day), [])
        self.assertIsNone(Archive(retry_archive).check_unchanged(probe, receipt.fetched_at))
        raw = retry_archive / str(new_day) / receipt.raw_path.name
        self.assertEqual(raw.read_bytes(), december[raw_asset][1])
        # Gzip headers and compression level are independent of the canonical row hash.
        raw.write_bytes(gzip.compress(gzip.decompress(raw.read_bytes()), compresslevel=1, mtime=42))
        recovered, _ = self.store_historical(retry_archive, new_day, fetch_delay=1)
        self.assertEqual(recovered.raw_path, raw)
        self.fail_bundle = None
        storage.save(retry_archive, restored, restored, "bundle-2026-12-602-1.zip")
        self.assertEqual(list(december), [raw_asset, f"{new_day}-capture-{recovered.receipt_sha256}.json",
                                          "bundle-2026-12-602-1.zip"])
        self.assertEqual((restored / VERSION / "latest.json").read_bytes(), before)

        # A post-receipt retry crossing a month boundary reuses the committed source version.
        final_archive = self.root / "final-archive"
        Releases().restore_archive(final_archive, restored, new_day)
        self.assertEqual([r.source for r in Archive(final_archive).complete_receipts(DAY)], ["daily"])
        reused, _ = self.store_historical(final_archive, new_day, fetch_delay=2)
        self.assertEqual(reused.receipt_sha256, recovered.receipt_sha256)
        self.assertEqual(reused.fetched_at, recovered.fetched_at)
        self.assertEqual(encode(reused.read_records()), encode(receipt.read_records()))

    def test_restore_stages_inside_archive_with_read_only_parent(self):
        self.publish_bundle(610, fetched_at="2026-11-29T12:00:00Z")
        storage = Releases()
        site = self.root / "restored"
        storage.get_bundle(site, "")
        parent = self.root / "read-only"
        archive = parent / "archive"
        archive.mkdir(parents=True)
        parent.chmod(0o555)
        self.addCleanup(parent.chmod, 0o755)

        def temporary_directory(*, dir, **options):
            # Root can bypass chmod. Apply the same parent permission in privileged test runs.
            if dir == parent:
                raise PermissionError("archive parent is read-only")
            return TemporaryDirectory(dir=dir, **options)

        with patch("scripts.ci.releases.TemporaryDirectory", side_effect=temporary_directory):
            storage.restore_archive(archive, site, DAY)
        self.assertEqual(list(archive.iterdir()), [archive / str(DAY)])
        self.assertEqual(len(Archive(archive).complete_receipts(DAY)), 1)

    def test_restore_stops_without_pointer_when_a_newer_bundle_exists(self):
        newer = self.publish_bundle(611, fetched_at="2026-11-29T12:00:00Z")
        storage = Releases()
        site, archive = self.root / "restored", self.root / "archive"
        storage.get_bundle(site, "")
        (site / VERSION / "latest.json").unlink()
        with patch.object(storage, "download", wraps=storage.download) as download:
            with self.assertRaises(FileNotFoundError):
                storage.restore_archive(archive, site, DAY - timedelta(days=1))
        download.assert_not_called()
        self.assertFalse(archive.exists())
        storage.get_bundle(self.root / "still-current", "")
        self.assertEqual(read_json(self.root / "still-current" / VERSION / "latest.json"), newer)

    def test_restore_rejects_corrupt_hash_count_and_format_without_installing_receipt(self):
        day = date(2026, 12, 1)
        site = self.root / "site"
        write_json(site / VERSION / "latest.json", {"arrivalDate": str(DAY)})
        receipt, _ = self.store_historical(self.root / "source", day)
        release = "data-archive-2026-12"
        raw_name = f"{day}-{receipt.raw_path.name}"
        raw = receipt.raw_path.read_bytes()

        def asset(name, asset_id, body):
            return {"name": name, "id": asset_id, "state": "uploaded", "size": len(body),
                    "digest": "sha256:" + sha256(body).hexdigest()}, body

        scenarios = (
            ("raw hash", receipt.metadata, gzip.compress(encode([{"Arrival_Date": "01/12/2026"}])), "checksum"),
            ("count", {**receipt.metadata, "expectedTotal": 2, "receivedTotal": 2}, raw, "count"),
            ("format", {**receipt.metadata, "schemaVersion": 3}, raw, "format"),
        )
        for label, metadata, blob, message in scenarios:
            with self.subTest(label=label):
                name = f"{day}-capture-{digest(metadata)}.json"
                self.assets[release] = {raw_name: asset(raw_name, 1, blob), name: asset(name, 2, encode(metadata))}
                archive = self.root / label
                with self.assertRaisesRegex(ValueError, message):
                    Releases().restore_archive(archive, site, day)
                self.assertEqual(list(archive.iterdir()), [])


class DeployWorkflowTests(unittest.TestCase):
    def test_pages_checkout_stays_on_queued_workflow_sha(self):
        definition = (ROOT / ".github/workflows/deploy.yml").read_text(encoding="utf-8")
        checkout = definition.split("uses: actions/checkout@", 1)[1].split("      - ", 1)[0]
        self.assertRegex(checkout, r"(?m)^\s+ref: \$\{\{ github\.sha \}\}$")
        self.assertIn("if: needs.revision.outputs.current == 'true'", definition)
        step = definition.split("        id: check\n", 1)[1].split("\n      - ", 1)[0]
        check = dedent(step.split("        run: |\n", 1)[1])
        revision_a, revision_b = "a" * 40, "b" * 40
        for head, expected in ((revision_a, "true"), (revision_b, "false")):
            with self.subTest(head=head), TemporaryDirectory(dir=TEST_TMP) as directory:
                output = Path(directory) / "workflow-output"
                result = subprocess.run(
                    ["bash", "-ec", 'gh() { printf "%s\\n" "$MAIN_HEAD"; }\n' + check],
                    env={**os.environ, "GITHUB_REPOSITORY": "owner/mandi-pulse", "GITHUB_SHA": revision_a,
                         "MAIN_HEAD": head, "GITHUB_OUTPUT": str(output)},
                    capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(output.read_text(encoding="utf-8"), f"current={expected}\n")
