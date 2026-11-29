import os
import shutil
import unittest
from contextlib import ExitStack
from datetime import date, datetime, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from pipeline.__main__ import run
from pipeline.archive import write_json
from pipeline.codec import ROOT, encode, read_json
from pipeline.collect import CaptureError
from scripts.ci.releases import VERSION, Releases, unpack

DAY = date(2026, 11, 29)
FIXTURES = ROOT / "data/fixtures"


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(TemporaryDirectory()))
        self.assets = {}
        stack.enter_context(patch.dict(os.environ, {"GITHUB_REPOSITORY": "owner/mandi-pulse"}))
        stack.enter_context(patch("scripts.ci.releases.gh", side_effect=self.github))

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
                self.assertNotIn(path.name, assets)
                data = path.read_bytes()
                asset_id = 1 + sum(map(len, self.assets.values()))
                assets[path.name] = ({
                    "name": path.name, "id": asset_id, "state": "uploaded", "size": len(data),
                    "created_at": "2026-11-29T21:00:00Z", "digest": "sha256:" + sha256(data).hexdigest(),
                }, data)
            return b""
        self.fail(f"Unexpected gh call {args}")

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
