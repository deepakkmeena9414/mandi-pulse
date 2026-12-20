"""Exercise the Pages origin and monthly Releases independently on ephemeral runners."""

import io
import os
import shutil
import subprocess
import time
import unittest
from collections import Counter
from itertools import product
from urllib.parse import urlsplit
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

from pipeline.archive import write_json
from pipeline.codec import IST, decode, digest, encode, read_json
from pipeline.tests.test_v2_comparison import fixture_registry, fixture_window
from pipeline.v2.comparison import AttemptHealth, build_bundle
from scripts.ci import releases as bridge
from scripts.ci import test_releases as legacy


setUpModule = legacy.setUpModule


class BridgeTests(unittest.TestCase):
    github = legacy.ReleaseTests.github

    @classmethod
    def setUpClass(cls):
        temporary = TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        root = Path(temporary.name)
        registry, config = fixture_registry(root / "registry")
        cls.clock = datetime(2026, 12, 6, 16, tzinfo=IST)
        cls.national = {}
        # Only the fixture registry revision differs. Each family comes from the real writer.
        for label in ("a", "b", "c", "d"):
            registry.revision = label * 64
            window = fixture_window(root / f"archive-{label}", registry)
            pointer, files = build_bundle(window, registry, config, AttemptHealth(cls.clock, "pending"))
            cls.national[label] = (pointer["releaseId"], files)

    def setUp(self):
        legacy.ReleaseTests.setUp(self)
        self.live = None
        self.run = 0
        self.now = self.clock
        self.log = io.StringIO()
        capture = redirect_stdout(self.log)
        capture.__enter__()
        self.addCleanup(capture.__exit__, None, None, None)
        self.storage = bridge.Releases()

    def served(self, path):
        if self.live and (self.live / path).exists():
            raw = (self.live / path).read_bytes()
            return decode(raw) if path.parts[0] == "data" else raw

    def candidate(self, pilot, national=None, shell="pilot"):
        self.run += 1
        site = self.root / f"runner-{self.run}"
        # A tiny complete pilot with both recovery shards and a content-derived release ID.
        provenance = {"arrivalDate": "2026-12-06", "configRevision": pilot}
        complete = {"schemaVersion": 1, "coverage": []}
        bodies = {"catalogue.json": {"states": [], "districts": []}, "rules.json": {},
                  "boundaries.geojson": {"type": "FeatureCollection", "features": []},
                  "market-crop-reports.json": {"reports": []}, "quote-observations.json": {"days": {}}}
        rid = digest([1, provenance, complete, bodies])
        base = f"data/v1/r/{rid}/"
        header = {"schemaVersion": 1, "releaseId": rid}
        pointer = {**header, **provenance, "basePath": base, "cataloguePath": base + "catalogue.json"}
        health = {**complete, "lastComplete": {"releaseId": rid, "arrivalDate": provenance["arrivalDate"]}}
        for name, value in {**bodies, "manifest.json": pointer, "health.json": health}.items():
            write_json(site / base / name, {**header, **value})
        write_json(site / bridge.VERSION / "latest.json", pointer)
        write_json(site / bridge.VERSION / "health.json", health)
        if national:
            for name, raw in self.national[national][1].items():
                path = site / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
        asset = f"assets/app-{shell}.js"
        (site / "assets").mkdir()
        (site / asset).write_bytes(shell.encode())
        (site / "index.html").write_bytes(f'<script src="{asset}"></script>'.encode())
        files = bridge.inventory(site, [site / "index.html", site / asset])
        (site / "sw.js").write_bytes(b"const shell = " + encode(list(files)) +
                                     b"const digests = " + encode(list(files.values())))
        return site

    def prepare(self, site, **opts):
        return bridge.assemble(self.storage, site, self.served, now=self.now, require_shell=True, **opts)

    def deploy(self, pilot, national=None, shell="pilot", **options):
        site = self.candidate(pilot, national, shell)
        with patch.object(bridge, "cold_gate", autospec=True) as gate:
            changed = self.prepare(site, promote=bool(national), **options)
            if changed and national and not options.get("pin"):
                gate.assert_called_once_with(unittest.mock.ANY)
        self.live = site
        return self.served(bridge.RETENTION)

    def test_failed_repeated_and_racing_deploy_use_served_predecessor(self):
        self.deploy("pilot", "a")
        attempted = self.candidate("pilot", "b")
        with patch.object(bridge, "cold_gate"):
            self.assertTrue(self.prepare(attempted, promote=True))
        record = self.deploy("pilot", "c")  # The attempted site never reached the origin.
        ids = [self.national[key][0] for key in ("c", "a")]
        self.assertEqual([ref["id"] for ref in record["chains"]["v2"]], ids)
        repeat = self.candidate("pilot", "c")
        with patch.object(self.storage, "upload") as upload:
            self.assertFalse(self.prepare(repeat, promote=True))
            upload.assert_not_called()
        self.assertEqual(read_json(repeat / bridge.RETENTION), record)
        self.assertTrue((repeat / bridge.V2 / "r" / ids[1] / "catalogue.json").is_file())
        attempted = self.candidate("pilot", "d")
        race = iter([record, {**record, "pair": "concurrent"}])
        with (patch.object(bridge, "cold_gate"), patch.object(self.storage, "upload") as upload,
              self.assertRaisesRegex(ValueError, "Deployment race")):
            bridge.assemble(self.storage, attempted, lambda path: next(race) if path == bridge.RETENTION else self.served(path), promote=True, now=self.now)
        upload.assert_not_called()

    def test_pin_survives_automatic_job_and_old_tab_on_rollback(self):
        good = self.deploy("first", "a", "old")
        before = self.deploy("second", "b", "new")
        with patch.dict(os.environ, {"GITHUB_RUN_ID": "500", "GITHUB_RUN_ATTEMPT": "1"}):
            pin = self.storage.promotion_pin(good["pair"])
        record = self.deploy("unused", "c", pin=pin)
        self.assertEqual(record["pin"], pin)
        self.assertEqual(self.served(bridge.VERSION / "health.json")["deploymentNote"], "operator_rollback")
        self.assertEqual(self.served(bridge.V2 / "latest.json")["releaseId"], self.national["a"][0])
        self.assertTrue((self.live / "assets/app-new.js").is_file())
        self.assertTrue((self.live / "assets/app-old.js").is_file())
        for schema, chain in before["chains"].items():
            self.assertTrue((bridge.revision_root(self.live, schema, chain[0]["id"]) / "catalogue.json").is_file())
        with patch.object(self.storage, "upload") as upload:
            automatic = self.candidate("third", "c")
            self.assertFalse(self.prepare(automatic, pin=bridge.Releases().promotion_pin()))
            upload.assert_not_called()
        with patch.dict(os.environ, {"GITHUB_RUN_ID": "501", "GITHUB_RUN_ATTEMPT": "1"}):
            self.assertEqual(bridge.Releases().promotion_pin(clear=True), "")
        self.assertEqual(self.deploy("third", "c")["pin"], "")

    def region_art(self, site, raw):
        name = f"regions/art/mp-{bridge.sha256(raw).hexdigest()[:10]}.svg"
        (site / name).parent.mkdir(parents=True)
        (site / name).write_bytes(raw)
        write_json(site / bridge.REGIONAL_MANIFEST, {"mp": {"art": name}})
        self.advertise_optional(site, [name, bridge.REGIONAL_MANIFEST])
        return name

    def advertise_optional(self, site, names):
        hashes = bridge.inventory(site, (site / name for name in names))
        raw = encode({"version": 1, "files": hashes})
        (site / bridge.OPTIONAL_INVENTORY).write_bytes(raw)
        worker = site / "sw.js"
        body = bridge.OPTIONAL_MARKER.sub(b"", worker.read_bytes()).lstrip(b"\n")
        worker.write_bytes(f"// Optional assets SHA-256: {bridge.sha256(raw).hexdigest()}\n".encode() + body)

    def test_optional_assets_are_in_the_pair_and_retained_across_rollback(self):
        first = self.candidate("pilot")
        old_art = self.region_art(first, b"<svg>old</svg>")
        old_manifest = (first / bridge.REGIONAL_MANIFEST).read_bytes()
        self.assertTrue(self.prepare(first))
        self.live = first
        original = self.served(bridge.RETENTION)

        second = self.candidate("pilot")
        new_art = self.region_art(second, b"<svg>new</svg>")
        new_manifest = (second / bridge.REGIONAL_MANIFEST).read_bytes()
        self.assertTrue(self.prepare(second))
        self.live = second
        self.assertIn(old_art, self.served(bridge.RETENTION)["retainedRegionAssets"])
        self.assertEqual(self.served(Path(old_art)), b"<svg>old</svg>")
        self.assertEqual(self.served(Path(bridge.REGIONAL_MANIFEST)), new_manifest)
        self.assertNotIn(old_art, bridge.shell_inventory(second, True))

        rollback = self.candidate("unused")
        self.assertTrue(self.prepare(rollback, pin=original["pair"]))
        self.live = rollback
        self.assertEqual(self.served(Path(bridge.REGIONAL_MANIFEST)), old_manifest)
        self.assertEqual(self.served(Path(old_art)), b"<svg>old</svg>")
        self.assertEqual(self.served(Path(new_art)), b"<svg>new</svg>")
        self.assertIn(old_art, bridge.shell_inventory(rollback, True))
        self.assertNotIn(new_art, bridge.shell_inventory(rollback, True))

    def photo_pair(self, compact=False, compact_bytes=b"synthetic compact image"):
        site = self.candidate("pilot")
        art = self.region_art(site, b"<svg/>")
        raw = b"synthetic reviewed image"
        checksum = bridge.sha256(raw).hexdigest()
        photo = f"regions/photo/mp-{checksum[:10]}.jpg"
        (site / photo).parent.mkdir()
        (site / photo).write_bytes(raw)
        place = {"en": "Vedh Shala, Ujjain", "hi": "वेधशाला, उज्जैन"}
        entry = {
            "art": art, "place": place, "photo": photo, "title": "Original.jpg", "credit": "Example author",
            "licence": {"name": "CC BY 4.0", "url": "https://creativecommons.org/licenses/by/4.0/"},
            "source": "https://example.test/original", "width": 1280, "height": 850,
        }
        small = None
        if compact:
            small = f"regions/photo/mp-{bridge.sha256(compact_bytes).hexdigest()[:10]}.jpg"
            (site / small).write_bytes(compact_bytes)
            entry["photoSmall"] = {"path": small, "width": 640, "height": 425}
        write_json(site / bridge.REGIONAL_MANIFEST, {"mp": entry})
        with (site / "sw.js").open("ab") as worker:
            worker.write(b'const version = "0123456789abcdef"\n')
        self.advertise_optional(site, [art, photo, bridge.REGIONAL_MANIFEST] + ([small] if small else []))
        self.assertTrue(self.prepare(site))
        self.live = site
        return checksum, art, photo, place, small

    def test_withdrawn_photo_is_not_retained_when_redeploying(self):
        full_checksum, _, _, _, _ = self.photo_pair(compact=False)
        single_size_pair = self.served(bridge.RETENTION)["pair"]
        _, art, photo, place, small = self.photo_pair(compact=True)
        checksum = bridge.sha256(self.served(Path(small))).hexdigest()
        original = self.served(bridge.RETENTION)["pair"]
        withdrawn = {checksum, full_checksum}
        next_site = self.candidate("pilot", shell="after-withdrawal")
        self.assertEqual(self.region_art(next_site, b"<svg/>"), art)
        write_json(next_site / bridge.REGIONAL_MANIFEST, {"mp": {"art": art, "place": place}})
        self.advertise_optional(next_site, [art, bridge.REGIONAL_MANIFEST])
        policy = self.root / "withdrawn.json"
        write_json(policy, [checksum])
        with patch.object(bridge, "WITHDRAWAL_LIST", policy):
            self.assertTrue(self.prepare(next_site))
        self.live = next_site
        record = self.served(bridge.RETENTION)
        self.assertEqual(record["previousShell"], original)
        self.assertEqual(record["withdrawnPhotoHashes"], sorted(withdrawn))
        self.assertFalse((next_site / photo).exists())
        self.assertFalse((next_site / small).exists())
        self.assertNotIn(photo, record.get("retainedRegionAssets", {}))
        self.assertNotIn(small, record.get("retainedRegionAssets", {}))
        self.assertEqual(self.served(Path(bridge.REGIONAL_MANIFEST)), encode({"mp": {"art": art, "place": place}}))
        self.assertIn(art, bridge.shell_inventory(next_site, True))

        # A subsequent rollback can have no fresh build or local list; Pages has recorded the withdrawal.
        write_json(policy, [])
        for number, pin in enumerate((single_size_pair, original)):
            with self.subTest(pin=pin):
                rollback = self.root / f"rollback-{number}"
                rollback.mkdir()
                with patch.object(bridge, "WITHDRAWAL_LIST", policy):
                    self.assertTrue(self.prepare(rollback, pin=pin))
                self.assert_photo_removed_on_rollback(rollback, pin, withdrawn, art, photo, place)
                self.assertFalse((rollback / small).exists())
                self.assertNotIn(small, read_json(rollback / bridge.OPTIONAL_INVENTORY)["files"])

    def test_committed_withdrawal_also_applies_when_pin_skips_the_build(self):
        checksum, art, photo, place, _ = self.photo_pair()
        original = self.served(bridge.RETENTION)["pair"]
        policy = self.root / "withdrawn.json"
        write_json(policy, [checksum])
        rollback = self.root / "rollback"
        rollback.mkdir()
        with patch.object(bridge, "WITHDRAWAL_LIST", policy):
            self.assertTrue(self.prepare(rollback, pin=original))
        self.assert_photo_removed_on_rollback(rollback, original, {checksum}, art, photo, place)

    def test_new_withdrawal_ignores_truncated_expired_pair_without_photos(self):
        expired = self.deploy("pilot", shell="no-photos")["pair"]
        self.deploy("pilot", shell="intervening")
        full, _, photo, _, small = self.photo_pair(compact=True)
        photographed = self.served(bridge.RETENTION)["pair"]
        compact = bridge.sha256(self.served(Path(small))).hexdigest()
        self.assertEqual(self.served(bridge.RETENTION)["photoVariants"], {"mp": [[full, compact]]})
        self.now += bridge.ROLLOUT_WINDOW + bridge.SHELL_RETENTION + timedelta(minutes=1)
        archive = self.assets[f"data-archive-{bridge.PAIR_ASSET.fullmatch(expired)[1]}"]
        metadata, data = archive[expired]
        archive[expired] = metadata, data[:32]

        policy = self.root / "withdrawn.json"
        write_json(policy, [full, compact])
        with patch.object(bridge, "WITHDRAWAL_LIST", policy):
            for shell in ("withdrawal", "next"):
                record = self.deploy("pilot", shell=shell)
                retained = {row["asset"] for row in record["recentShells"]}
                self.assertNotIn(expired, retained)
                self.assertIn(photographed, retained)
                self.assertEqual(record["withdrawnPhotoGroups"], [sorted([full, compact])])
                for path in (photo, small):
                    self.assertFalse((self.live / path).exists())
                    self.assertNotIn(path, record.get("retainedRegionAssets", {}))

    def test_new_compact_withdrawal_uses_expired_association_on_single_size_rollback(self):
        self.check_compact_withdrawal_after_expiry(legacy=False)

    def test_replacement_deploys_backfill_legacy_variants_before_expiry(self):
        self.check_compact_withdrawal_after_expiry(legacy=True)

    def check_compact_withdrawal_after_expiry(self, *, legacy):
        full, art, photo, place, _ = self.photo_pair()
        original = self.served(bridge.RETENTION)["pair"]
        _, _, _, _, small = self.photo_pair(compact=True)
        compact = bridge.sha256(self.served(Path(small))).hexdigest()
        record = self.served(bridge.RETENTION)
        expired = record["pair"]
        if legacy:
            del record["photoVariants"]
            write_json(self.live / bridge.RETENTION, record)
        replacement = self.deploy("pilot", shell="replacement")
        current = self.deploy("pilot", shell="current")
        self.now += bridge.ROLLOUT_WINDOW + bridge.SHELL_RETENTION + timedelta(minutes=1)
        archive = self.assets[f"data-archive-{bridge.PAIR_ASSET.fullmatch(expired)[1]}"]
        metadata, data = archive[expired]
        archive[expired] = metadata, data[:32]
        policy = self.root / "withdrawn.json"
        write_json(policy, [compact])
        rollback = self.root / "rollback"
        rollback.mkdir()
        with (patch.object(bridge, "WITHDRAWAL_LIST", policy),
              patch.object(self.storage, "download", wraps=self.storage.download) as downloads):
            self.assertTrue(self.prepare(rollback, pin=original))
        self.assertNotIn(expired, [call.args[0]["name"] for call in downloads.call_args_list])
        self.assert_photo_removed_on_rollback(rollback, original, {full, compact}, art, photo, place)
        for deployment in (replacement, current):
            self.assertEqual(deployment["photoVariants"], {"mp": [[full, compact]]})

    def test_frozen_pilot_backfills_companion_at_retirement_before_single_size_rollback(self):
        full, art, photo, place, _ = self.photo_pair()
        original = self.served(bridge.RETENTION)["pair"]
        _, _, _, _, small = self.photo_pair(compact=True)
        compact = bridge.sha256(self.served(Path(small))).hexdigest()
        frozen = self.served(bridge.RETENTION)["pair"]
        replacement = self.deploy("pilot", "a", "replacement", freeze=True)
        record = self.deploy("pilot", "b", "current", freeze=True)
        del record["photoVariants"]
        write_json(self.live / bridge.RETENTION, record)

        self.now += timedelta(days=16)
        with patch.object(self.storage, "download", wraps=self.storage.download) as downloads:
            retired = self.deploy("pilot", "b", "current", freeze=True, retire=True)
        self.assertTrue(retired["bridge"]["retired"])
        self.assertEqual(retired["frozenPilotPair"], frozen)
        self.assertEqual(Counter(call.args[0]["name"] for call in downloads.call_args_list),
                         Counter([frozen, replacement["pair"]]))

        policy = self.root / "withdrawn.json"
        write_json(policy, [compact])
        with patch.object(bridge, "WITHDRAWAL_LIST", policy):
            self.deploy("unused", pin=original)
        self.assert_photo_removed_on_rollback(self.live, original, {full, compact}, art, photo, place)
        self.assertEqual(retired["photoVariants"], {"mp": [[full, compact]]})

    def test_backfill_records_associations_for_every_restored_pair(self):
        associations = {}
        for encoding in (b"first", b"second", b"third"):
            full, _, _, _, small = self.photo_pair(compact=True, compact_bytes=encoding)
            record = self.served(bridge.RETENTION)
            associations[record["pair"]] = [full, bridge.sha256(self.served(Path(small))).hexdigest()]
        del record["photoVariants"]
        write_json(self.live / bridge.RETENTION, record)

        with patch.object(self.storage, "download", wraps=self.storage.download) as downloads:
            updated = self.deploy("pilot", shell="replacement")
        restored = [call.args[0]["name"] for call in downloads.call_args_list]
        self.assertCountEqual(restored, associations.keys())
        self.assertEqual(updated["photoVariants"], {"mp": sorted(associations[name] for name in restored)})

    def test_legacy_record_discovers_companion_in_required_photographed_pair(self):
        full, _, photo, _, small = self.photo_pair(compact=True)
        compact = bridge.sha256(self.served(Path(small))).hexdigest()
        record = self.served(bridge.RETENTION)
        del record["photoVariants"]
        write_json(self.live / bridge.RETENTION, record)
        policy = self.root / "withdrawn.json"
        write_json(policy, [compact])
        with patch.object(bridge, "WITHDRAWAL_LIST", policy):
            self.photo_pair(compact=False)
        self.assertEqual(self.served(bridge.RETENTION)["photoVariants"], {"mp": [[full, compact]]})
        self.assertEqual(self.served(bridge.RETENTION)["withdrawnPhotoHashes"], sorted([full, compact]))
        self.assertFalse((self.live / photo).exists())
        self.assertFalse((self.live / small).exists())

    def test_unindexed_older_encoding_is_withdrawn_with_the_new_compact_variant(self):
        full, _, photo, _, older = self.photo_pair(compact=True)
        old_hash = bridge.sha256(self.served(Path(older))).hexdigest()
        record = self.served(bridge.RETENTION)
        del record["photoVariants"]
        write_json(self.live / bridge.RETENTION, record)
        replacement = b"re-encoded compact image"
        new_hash = bridge.sha256(replacement).hexdigest()
        policy = self.root / "withdrawn.json"
        write_json(policy, [new_hash])
        with patch.object(bridge, "WITHDRAWAL_LIST", policy):
            _, _, _, _, newer = self.photo_pair(compact=True, compact_bytes=replacement)
        self.assertEqual(self.served(bridge.RETENTION)["withdrawnPhotoHashes"], sorted([full, old_hash, new_hash]))
        for path in (photo, older, newer):
            self.assertFalse((self.live / path).exists())

    def test_recorded_withdrawal_survives_a_truncated_expired_pair(self):
        self.photo_pair(compact=False)
        expired = self.served(bridge.RETENTION)["pair"]
        full, art, photo, place, small = self.photo_pair(compact=True)
        intact = self.served(bridge.RETENTION)["pair"]
        compact = bridge.sha256(self.served(Path(small))).hexdigest()
        withdrawn = {full, compact}
        policy = self.root / "withdrawn.json"
        write_json(policy, [compact])
        with patch.object(bridge, "WITHDRAWAL_LIST", policy):
            record = self.deploy("pilot", shell="withdrawal")
        self.assertEqual(record["withdrawnPhotoGroups"], [sorted(withdrawn)])

        self.now += bridge.ROLLOUT_WINDOW + bridge.SHELL_RETENTION + timedelta(minutes=1)
        archive = self.assets[f"data-archive-{bridge.PAIR_ASSET.fullmatch(expired)[1]}"]
        metadata, data = archive[expired]
        archive[expired] = metadata, data[:32]
        write_json(policy, [])
        with patch.object(bridge, "WITHDRAWAL_LIST", policy):
            # The fresh candidate advertises the original photo again.
            self.photo_pair(compact=True)
            record = self.served(bridge.RETENTION)
            self.assertNotIn(expired, {row["asset"] for row in record["recentShells"]})
            self.assertEqual(record["withdrawnPhotoGroups"], [sorted(withdrawn)])
            self.assertFalse((self.live / photo).exists())
            self.assertFalse((self.live / small).exists())
            rollback = self.root / "rollback"
            rollback.mkdir()
            self.assertTrue(self.prepare(rollback, pin=intact))
        self.assert_photo_removed_on_rollback(rollback, intact, withdrawn, art, photo, place)
        self.assertEqual(self.served(bridge.RETENTION)["withdrawnPhotoGroups"], [sorted(withdrawn)])
        self.assertFalse((rollback / small).exists())

    def assert_photo_removed_on_rollback(self, rollback, original, withdrawn, art, photo, place):
        self.live = rollback
        record = self.served(bridge.RETENTION)
        self.assertEqual(record["pin"], original)
        self.assertEqual(record["withdrawnPhotoHashes"], sorted(withdrawn))
        self.assertFalse((rollback / photo).exists())
        self.assertEqual(decode(self.served(Path(bridge.REGIONAL_MANIFEST))), {"mp": {"art": art, "place": place}})
        self.assertNotIn(photo, read_json(rollback / bridge.OPTIONAL_INVENTORY)["files"])
        self.assertNotIn(b'const version = "0123456789abcdef"', (rollback / "sw.js").read_bytes())
        self.assertEqual(digest(bridge.shell_inventory(rollback, True)), record["shellDigest"])
        with TemporaryDirectory(dir=self.root) as directory:
            cache = bridge.BundleCache(self.storage, Path(directory), require_shell=True)
            restored = cache.restore(record["pair"])
            self.assertFalse((restored / photo).exists())
            self.assertEqual(bridge.shell_inventory(restored, True), bridge.shell_inventory(rollback, True))

    def test_shell_gate_rejects_unlisted_and_hash_mismatched_regional_files(self):
        site = self.candidate("pilot")
        art = self.region_art(site, b"listed")
        stray = site / f"regions/art/up-{bridge.sha256(b'unlisted').hexdigest()[:10]}.svg"
        stray.write_bytes(b"unlisted")
        with self.assertRaisesRegex(ValueError, "Unexpected object outside shell inventory"):
            bridge.shell_inventory(site, True)
        stray.unlink()

        (site / art).write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "Missing or incorrect shell object"):
            bridge.shell_inventory(site, True)
        self.advertise_optional(site, [art, bridge.REGIONAL_MANIFEST])
        with self.assertRaisesRegex(ValueError, "filename hash"):
            bridge.shell_inventory(site, True)

    def test_shell_gate_requires_the_compact_variant_in_the_optional_inventory(self):
        _, art, photo, _, small = self.photo_pair(compact=True)
        site = self.live
        self.advertise_optional(site, [art, photo, bridge.REGIONAL_MANIFEST])
        with self.assertRaisesRegex(ValueError, "differs from optional asset inventory"):
            bridge.shell_inventory(site, True)
        manifest = read_json(site / bridge.REGIONAL_MANIFEST)
        manifest["mp"]["photoSmall"]["height"] += 2
        write_json(site / bridge.REGIONAL_MANIFEST, manifest)
        self.advertise_optional(site, [art, photo, small, bridge.REGIONAL_MANIFEST])
        with self.assertRaisesRegex(ValueError, "Invalid regional photo variant"):
            bridge.shell_inventory(site, True)

    def test_candidate_build_gates_the_selected_shell(self):
        steps = decode(subprocess.check_output([
            "ruby", "-ryaml", "-rjson", "-e",
            'puts YAML.safe_load_file(".github/workflows/deploy.yml").dig("jobs","build","steps").to_json',
        ], cwd=bridge.ROOT))
        build = next(step for step in steps if "npm run build" in step.get("run", ""))
        prepare = next(step for step in steps if step.get("id") == "prepare")
        upload = next(step for step in steps if "upload-pages-artifact" in step.get("uses", ""))
        self.assertIn("prepare-deployment " + upload["with"]["path"], prepare["run"])
        self.assertEqual(Path(upload["with"]["path"]), Path(build["working-directory"]) / "dist")
        npm = self.root / "npm"
        npm.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$BUILD_LOG"\n')
        npm.chmod(0o755)
        for flag, mode in (("", "run build"), ("false", "run build"), ("true", "run build -- --mode national")):
            with self.subTest(flag=flag):
                log = self.root / ("build-" + flag)
                env = {**os.environ, "PATH": f"{self.root}:{os.environ['PATH']}", "BUILD_LOG": str(log)}
                for key, value in build.get("env", {}).items():
                    if value == "${{ vars.PAGES_PROMOTE_V2 }}":
                        env[key] = flag
                subprocess.run(["bash", "-ec", build["run"]], cwd=self.root, env=env, check=True)
                self.assertEqual(log.read_text().splitlines(), ["ci", mode])
        site = self.candidate("pilot", "a", "national")
        observed = {}

        def measure(staged):
            observed.update(bridge.inventory(staged, bridge.regular_files(staged)))

        with patch.object(bridge, "cold_gate", side_effect=measure):
            self.assertTrue(self.prepare(site, promote=True))
        self.assertEqual(observed, bridge.inventory(site, bridge.regular_files(site)))

    def test_pilot_pin_withdraws_v2_and_retains_displaced_revision(self):
        pilot = self.deploy("good", shell="old")
        dual = self.deploy("second", "a", "national")
        displaced = dual["chains"]["v2"][0]
        root = bridge.revision_root(self.live, "v2", displaced["id"])
        immutable = bridge.inventory(self.live, bridge.regular_files(root))
        for _ in range(2):
            record = self.deploy("unused", pin=pilot["pair"])
            self.assertNotIn("v2", record["chains"])
            self.assertIsNone(self.served(bridge.V2 / "latest.json"))
            self.assertIsNone(self.served(bridge.V2 / "health.json"))
            self.assertEqual(bridge.validate(self.live), pilot["chains"]["v1"][0]["id"])
            self.assertEqual(bridge.inventory(self.live, (self.live / name for name in immutable)), immutable)
        resumed = self.deploy("new", "b", "next")
        self.assertEqual(resumed["chains"]["v2"][1], displaced)

    def test_clear_pin_restores_cutover_pilot_and_health(self):
        pilot = self.deploy("older")
        self.deploy("cutover", "a")
        stable = [bridge.VERSION / name for name in ("latest.json", "health.json")]
        cutover = [(self.live / path).read_bytes() for path in stable]
        self.deploy("later", "b", freeze=True)
        self.deploy("unused", pin=pilot["pair"], freeze=True)
        self.assertEqual(self.served(stable[1])["deploymentNote"], "operator_rollback")
        resumed = self.deploy("even-later", "c", freeze=True)
        self.assertEqual(resumed["pin"], "")
        self.assertEqual([(self.live / path).read_bytes() for path in stable], cutover)

    def test_rerun_honours_newer_pin_and_clear_decisions(self):
        pair = self.deploy("pilot")["pair"]

        def decide(run, attempt, pin):
            with patch.dict(os.environ, {"GITHUB_RUN_ID": str(run), "GITHUB_RUN_ATTEMPT": str(attempt)}):
                return bridge.Releases().promotion_pin(pin, clear=not pin)

        self.assertEqual(decide(500, 1, pair), pair)
        self.assertEqual(decide(501, 1, ""), "")
        with patch.object(bridge, "utc_now", return_value=self.now + timedelta(days=40)):
            self.assertEqual(decide(500, 2, pair), "")
            self.assertEqual(decide(502, 1, pair), pair)
            self.assertEqual(decide(501, 2, ""), pair)
            self.assertEqual(decide(499, 2, ""), pair)
        names = [n for assets in self.assets.values() for n in assets if n.startswith("promotion-")]
        self.assertEqual(len(names), 3)

    def test_first_bridge_retains_verified_live_about_chunk(self):
        live = self.candidate("pilot", shell="live")
        prior = self.candidate("prior")
        prior_id = bridge.release_ids(prior)["v1"]
        rid = bridge.release_ids(live)["v1"]
        shutil.copytree(bridge.revision_root(prior, "v1", prior_id), bridge.revision_root(live, "v1", prior_id))
        archive = self.root / "bundle-2026-12-100-1.zip"
        with ZipFile(archive, "w", compression=ZIP_DEFLATED) as z:
            for path in bridge.regular_files(live / "data"):
                z.write(path, path.relative_to(live))
        self.storage.upload("data-archive-2026-12", [archive])
        releases = {r: sorted(p.relative_to(live).as_posix() for p in bridge.regular_files(
            bridge.revision_root(live, "v1", r))) for r in (rid, prior_id)}
        write_json(live / bridge.DEPLOYMENT_FILES, {"releaseId": rid, "releases": releases})
        chunk = "assets/About-D4dME6pN.js"
        files = ["index.html", "assets/app-live.js", chunk, "manifest.webmanifest"]
        (live / "assets/app-live.js").write_bytes(b"export const about = () => import('./About-D4dME6pN.js')")
        (live / chunk).write_bytes(b"export default 'about'")
        (live / "manifest.webmanifest").write_bytes(b'{"name":"Mandi Pulse"}')
        checksums = list(bridge.inventory(live, (live / name for name in files)).values())
        worker = (bridge.ROOT / "web/src/service-worker.js").read_bytes()
        (live / "sw.js").write_bytes(worker.replace(b"/* @shell */ []", encode(files).strip())
                                    .replace(b"/* @digests */ []", encode(checksums).strip())
                                    .replace(b"/* @version */ ''", b"'0102030405060708'"))

        def read_origin(request, *, timeout):
            path = live / urlsplit(request.full_url).path.removeprefix("/mandi-pulse/")
            self.assertNotIn("r", path.relative_to(live).parts)
            if not path.is_file():
                raise bridge.HTTPError(request.full_url, 404, "Not found", {}, None)
            return io.BytesIO(path.read_bytes())

        def first(candidate):
            shutil.rmtree(candidate / "data")
            with patch.object(bridge, "urlopen", side_effect=read_origin):
                return self.storage.prepare_deployment(candidate, "https://fixture.invalid/mandi-pulse",
                                                       require_shell=True, restore_capture=True, now=self.now)

        original = (live / chunk).read_bytes()
        (live / chunk).write_bytes(b"changed after precache")
        with patch.object(self.storage, "upload") as upload, self.assertRaisesRegex(ValueError, "shell"):
            first(self.candidate("pilot", shell="new"))
        upload.assert_not_called()
        (live / chunk).write_bytes(original)
        site = self.candidate("pilot", shell="new")
        self.assertTrue(first(site))
        self.assertEqual((site / chunk).read_bytes(), original)
        self.assertEqual(read_json(site / bridge.DEPLOYMENT_FILES)["releases"], releases)
        self.assertEqual((site / "index.html").read_bytes(), b'<script src="assets/app-new.js"></script>')
        self.live = site
        self.deploy("new-prices", shell="new")
        self.assertEqual((self.live / chunk).read_bytes(), original)

    def legacy_rollout(self):
        self.now = bridge.parse_timestamp("2026-12-07T01:19:00Z")
        self.live = self.candidate("pilot", shell="legacy")
        rid = bridge.release_ids(self.live)["v1"]
        root = bridge.revision_root(self.live, "v1", rid)
        indexed = [p.relative_to(self.live).as_posix() for p in bridge.regular_files(root)]
        write_json(self.live / bridge.DEPLOYMENT_FILES, {"releaseId": rid, "releases": {rid: indexed}})
        chunk = self.live / "assets/About-CIJIJVyd.js"
        (self.live / "assets/app-legacy.js").write_bytes(b"export const about = () => import('./About-CIJIJVyd.js')")
        chunk.write_bytes(b"export default 'about'")
        paths = [self.live / "index.html", *sorted(chunk.parent.iterdir())]
        hashes = bridge.inventory(self.live, paths)
        (self.live / "sw.js").write_bytes(b"const shell = " + encode(list(hashes)) +
                                          b"const digests = " + encode(list(hashes.values())))
        self.legacy_assets = {name: checksum for name, checksum in hashes.items() if name.startswith("assets/")}
        return self.deploy("pilot", shell="first")

    def assert_legacy_assets(self):
        for name, checksum in self.legacy_assets.items():
            self.assertTrue((self.live / name).is_file(), name)
            self.assertEqual(bridge.sha256((self.live / name).read_bytes()).hexdigest(), checksum)

    def test_legacy_chunks_survive_second_shell_and_data_only_deploy(self):
        self.legacy_rollout()
        self.assert_legacy_assets()
        self.now += timedelta(minutes=8)
        second = self.deploy("pilot", shell="second")
        self.assert_legacy_assets()
        self.now += timedelta(hours=2)
        data_only = self.deploy("prices", shell="second")
        self.assert_legacy_assets()
        self.assertEqual(data_only["recentShells"], second["recentShells"])

    def test_three_shell_changes_keep_all_recent_pairs(self):
        first = self.legacy_rollout()
        self.now += timedelta(minutes=8)
        second = self.deploy("pilot", shell="second")
        self.now += timedelta(hours=1)
        third = self.deploy("pilot", shell="third")
        self.assert_legacy_assets()
        for label in ("first", "second", "third"):
            self.assertEqual(self.served(Path(f"assets/app-{label}.js")), label.encode())
        self.assertCountEqual([entry["asset"] for entry in third["recentShells"]],
                              [first["previousShell"], first["pair"], second["pair"]])

    def test_window_expires_at_deadline_except_served_predecessor(self):
        first = self.legacy_rollout()
        deadline = bridge.parse_timestamp(first["legacyAt"]) + timedelta(hours=48)
        self.now += timedelta(minutes=8)
        second = self.deploy("pilot", shell="second")
        self.now = deadline - timedelta(seconds=1)
        repeat = self.deploy("pilot", shell="second")
        self.assert_legacy_assets()
        self.assertEqual(repeat, second)
        self.now = deadline
        clean = self.candidate("pilot", shell="second")
        self.assertTrue(self.prepare(clean))
        self.live = clean
        self.assertTrue(all(self.served(Path(name)) is None for name in self.legacy_assets))
        self.now += timedelta(days=3)
        kept = self.deploy("fresh-prices", shell="second")
        self.assertEqual([entry["asset"] for entry in kept["recentShells"]], [first["pair"]])
        self.assertEqual(self.served(Path("assets/app-first.js")), b"first")

    def test_previous_shell_migrates_on_unchanged_deployment(self):
        first = self.deploy("pilot", shell="first")
        old = self.deploy("pilot", shell="second")
        old.pop("recentShells", None)
        write_json(self.live / bridge.RETENTION, old)
        site = self.candidate("pilot", shell="second")
        self.assertTrue(self.prepare(site))
        self.live = site
        migrated = self.served(bridge.RETENTION)
        self.assertEqual([entry["asset"] for entry in migrated["recentShells"]], [first["pair"]])
        self.assertFalse(self.prepare(self.candidate("pilot", shell="second")))

    def old_format_incident(self, *, first_only=False, keep_first_link=False):
        # Recreate the old records and Release metadata. In the live incident
        # the first record contained no link to the legacy ZIP.
        upload = self.storage.upload

        def dated_upload(tag, paths):
            existing = set(self.assets.get(tag, {}))
            upload(tag, paths)
            for name in self.assets[tag].keys() - existing:
                self.assets[tag][name][0]["created_at"] = bridge.timestamp(self.now)

        self.enterContext(patch.object(self.storage, "upload", side_effect=dated_upload))
        first = self.legacy_rollout()
        monthly = self.assets["data-archive-2026-12"]
        legacy_pair, = (name for name in monthly if bridge.PAIR_ASSET.fullmatch(name) and name != first["pair"])

        def publish_old_record(record, first_deploy=False):
            meta, _ = monthly.pop(f"deployment-{digest(record)}.json")
            record.pop("recentShells", None)
            if first_deploy and not keep_first_link:
                record.pop("previousShell", None)
            raw = encode(record)
            name = f"deployment-{digest(record)}.json"
            monthly[name] = ({**meta, "name": name, "size": len(raw),
                              "digest": "sha256:" + bridge.sha256(raw).hexdigest()}, raw)
            write_json(self.live / bridge.RETENTION, record)
            self.storage.asset_lists.clear()

        publish_old_record(first, first_deploy=True)
        self.now += timedelta(minutes=8)
        if first_only:
            return legacy_pair, first, None
        second = self.deploy("pilot", shell="second")
        publish_old_record(second)
        for name in self.legacy_assets:
            (self.live / name).unlink(missing_ok=True)
        self.now += timedelta(minutes=5)
        return legacy_pair, first, second

    def test_migration_recovers_unlinked_first_bridge_pair(self):
        legacy_pair, first, second = self.old_format_incident()
        # gh can upload the new pair and its record in either order.
        monthly = self.assets["data-archive-2026-12"]
        record_meta = monthly[f"deployment-{digest(first)}.json"][0]
        pair_meta = monthly[first["pair"]][0]
        pair_meta["id"], record_meta["id"] = record_meta["id"], pair_meta["id"]
        self.storage.asset_lists.clear()
        recovered = self.deploy("pilot", shell="second")
        self.assert_legacy_assets()
        deadlines = {row["asset"]: row["until"] for row in recovered["recentShells"]}
        self.assertEqual(set(deadlines), {legacy_pair, second["previousShell"]})
        self.assertEqual(bridge.parse_timestamp(deadlines[legacy_pair]),
                         bridge.parse_timestamp(first["legacyAt"]) + timedelta(hours=48))

    def test_legacy_download_failure_retries_until_original_deadline(self):
        legacy_pair, first, second = self.old_format_incident()
        deadline = bridge.parse_timestamp(first["legacyAt"]) + timedelta(hours=48)
        download = self.storage.download

        def fail_legacy_zip(asset, path):
            if asset["name"] == legacy_pair:
                raise subprocess.CalledProcessError(1, ["gh", "api"])
            download(asset, path)

        with patch.object(self.storage, "download", side_effect=fail_legacy_zip):
            pending = self.deploy("pilot", shell="second")
        self.assertEqual(pending.get("legacyRecoveryUntil"), bridge.timestamp(deadline))
        self.assertEqual([row["asset"] for row in pending["recentShells"]], [second["previousShell"]])
        self.assertTrue(all(self.served(Path(name)) is None for name in self.legacy_assets))
        failed_site = self.live
        self.now += timedelta(hours=1)
        with patch.object(self.storage, "download", side_effect=fail_legacy_zip):
            still_pending = self.deploy("updated-prices", shell="second")
        self.assertEqual(still_pending["legacyRecoveryUntil"], pending["legacyRecoveryUntil"])
        self.assertEqual(still_pending["recentShells"], pending["recentShells"])
        self.now = deadline - timedelta(seconds=1)
        recovered = self.deploy("prices", shell="second")
        self.assert_legacy_assets()
        self.assertNotIn("legacyRecoveryUntil", recovered)
        self.assertIn({"asset": legacy_pair, "until": bridge.timestamp(deadline)}, recovered["recentShells"])

        # Replay from the same pending origin at expiry. Clearing only the marker
        # must publish the cleanup even when the shell and data are identical.
        self.live = failed_site
        self.now = deadline
        expired = self.candidate("pilot", shell="second")
        with patch.object(self.storage, "download", wraps=download) as downloads:
            self.assertTrue(self.prepare(expired))
        self.assertNotIn(legacy_pair, [call.args[0]["name"] for call in downloads.call_args_list])
        self.assertNotIn("legacyRecoveryUntil", read_json(expired / bridge.RETENTION))
        self.assertTrue(all(not (expired / name).exists() for name in self.legacy_assets))

    def test_missing_first_record_retries_after_restoration(self):
        legacy_pair, first, _ = self.old_format_incident()
        monthly = self.assets["data-archive-2026-12"]
        name = f"deployment-{digest(first)}.json"
        saved = monthly.pop(name)
        self.storage.asset_lists.clear()
        deadline = bridge.parse_timestamp(first["legacyAt"]) + timedelta(hours=48)
        pending = self.deploy("pilot", shell="second")
        self.assertEqual(pending.get("legacyRecoveryUntil"), bridge.timestamp(deadline))
        self.assertIsNone(self.served(Path("assets/About-CIJIJVyd.js")))

        monthly[name] = saved
        self.storage.asset_lists.clear()
        self.now = deadline - timedelta(seconds=1)
        recovered = self.deploy("pilot", shell="second")
        self.assert_legacy_assets()
        self.assertIn({"asset": legacy_pair, "until": bridge.timestamp(deadline)}, recovered["recentShells"])
        self.assertNotIn("legacyRecoveryUntil", recovered)

    def test_migration_prefers_successful_attempt_zip_over_abandoned_upload(self):
        legacy_pair, first, _ = self.old_format_incident()
        abandoned = self.candidate("pilot", shell="abandoned")
        hashes = bridge.inventory(abandoned, bridge.regular_files(abandoned))
        archive = self.root / f"pages-2026-12-{digest(hashes)}.zip"
        bridge.write_bundle(abandoned, archive, hashes)
        deployment_time = self.now
        self.now = bridge.parse_timestamp(first["trackedSince"]) - timedelta(hours=1)
        self.storage.upload("data-archive-2026-12", [archive])
        self.storage.asset_lists.clear()
        self.now = deployment_time
        recovered = self.deploy("pilot", shell="second")
        self.assert_legacy_assets()
        self.assertIn(legacy_pair, [row["asset"] for row in recovered["recentShells"]])
        self.assertIsNone(self.served(Path("assets/app-abandoned.js")))
        self.assertNotIn("legacyRecoveryUntil", recovered)

    def test_migration_recovers_reused_first_bridge_zips(self):
        legacy_pair, first, _ = self.old_format_incident()
        monthly = self.assets["data-archive-2026-12"]
        # A prior attempt uploaded both ZIPs. Only the successful attempt's
        # deployment record needed a fresh upload.
        earlier = bridge.parse_timestamp(first["trackedSince"]) - timedelta(hours=1)
        for name in (legacy_pair, first["pair"]):
            monthly[name][0]["created_at"] = bridge.timestamp(earlier)
        self.storage.asset_lists.clear()
        record = self.deploy("pilot", shell="second")
        self.assert_legacy_assets()
        self.assertIn(legacy_pair, [row["asset"] for row in record["recentShells"]])

    def test_migration_prefers_first_record_link_over_upload_order(self):
        legacy_pair, first, _ = self.old_format_incident(keep_first_link=True)
        monthly = self.assets["data-archive-2026-12"]
        earlier = bridge.parse_timestamp(first["trackedSince"]) - timedelta(hours=1)
        for name in (legacy_pair, first["pair"]):
            monthly[name][0]["created_at"] = bridge.timestamp(earlier)
        # A third, unrelated ZIP would make unlinked discovery ambiguous.
        meta, raw = monthly[legacy_pair]
        other = f"pages-2026-12-{'a' * 64}.zip"
        monthly[other] = ({**meta, "id": 0, "name": other}, raw)
        self.storage.asset_lists.clear()
        with patch.object(self.storage, "download", wraps=self.storage.download) as downloads:
            self.deploy("pilot", shell="second")
        self.assertNotIn(other, [call.args[0]["name"] for call in downloads.call_args_list])
        self.assert_legacy_assets()

    def test_migration_recovers_first_record_without_previous_shell(self):
        legacy_pair, first, _ = self.old_format_incident(first_only=True)
        self.assertNotIn("previousShell", first)
        self.assertNotIn("recentShells", first)
        record = self.deploy("pilot", shell="second")
        self.assert_legacy_assets()
        self.assertEqual(record["previousShell"], first["pair"])
        until = bridge.parse_timestamp(first["legacyAt"]) + timedelta(hours=48)
        self.assertIn({"asset": legacy_pair, "until": bridge.timestamp(until)}, record["recentShells"])

    def test_migration_logs_and_skips_tampered_legacy_pair(self):
        legacy_pair, _, second = self.old_format_incident()
        monthly = self.assets["data-archive-2026-12"]
        meta, raw = monthly.pop(legacy_pair)
        with ZipFile(io.BytesIO(raw)) as original:
            files = {name: original.read(name) for name in original.namelist()}
        name = next(iter(self.legacy_assets))
        files[name] = b"tampered"
        # First the object violates its ZIP inventory. Then the ZIP and its address
        # agree with the altered bytes, but the worker still advertises the old digest.
        old_site = self.live
        for readdress in (False, True):
            with self.subTest(readdress=readdress):
                pair = legacy_pair
                if readdress:
                    inventory = decode(files[bridge.INVENTORY])
                    inventory["files"][name] = bridge.sha256(files[name]).hexdigest()
                    pair = f"pages-2026-12-{digest(inventory['files'])}.zip"
                    files[bridge.INVENTORY] = encode(inventory)
                damaged = io.BytesIO()
                with ZipFile(damaged, "w") as changed:
                    for path, body in files.items():
                        changed.writestr(path, body)
                raw = damaged.getvalue()
                monthly[pair] = ({**meta, "name": pair, "size": len(raw),
                                  "digest": "sha256:" + bridge.sha256(raw).hexdigest()}, raw)
                self.storage.asset_lists.clear()
                self.live = old_site
                before = self.log.tell()
                recovered = self.deploy("prices", shell="second")
                self.assertIn("Skipping legacy shell recovery", self.log.getvalue()[before:])
                self.assertEqual([row["asset"] for row in recovered["recentShells"]], [second["previousShell"]])
                self.assertTrue(all(self.served(Path(path)) is None for path in self.legacy_assets))
                self.assertEqual(self.served(Path("assets/app-first.js")), b"first")
                del monthly[pair]

    def test_migration_skips_ambiguous_first_bridge_upload(self):
        legacy_pair, _, second = self.old_format_incident()
        monthly = self.assets["data-archive-2026-12"]
        meta, raw = monthly[legacy_pair]
        other = f"pages-2026-12-{'a' * 64}.zip"
        monthly[other] = ({**meta, "id": 0, "name": other}, raw)
        self.storage.asset_lists.clear()
        with patch.object(self.storage, "download", wraps=self.storage.download) as downloads:
            record = self.deploy("pilot", shell="second")
        self.assertIn("Skipping legacy shell recovery", self.log.getvalue())
        self.assertEqual([row["asset"] for row in record["recentShells"]], [second["previousShell"]])
        names = {call.args[0]["name"] for call in downloads.call_args_list}
        self.assertFalse({other, legacy_pair} & names)
        self.assertTrue(all(self.served(Path(path)) is None for path in self.legacy_assets))

    def test_pre_carry_seed_archive_restores_active_and_predecessor(self):
        # Rebuild the old writer's pre-stamp payload and its inventory-less ZIP from the Sunday seed.
        seed = bridge.ROOT / "data/snapshots/2026-11-29.json"
        site = self.root / "seed"
        archive = self.root / "receipts"
        pointer = legacy.run(legacy.DAY, seed, archive, site, seed=True)
        receipt = read_json(next(archive.glob("*/captures/*.json")))
        base = site / pointer["basePath"]
        provenance = {k: pointer[k] for k in ("arrivalDate", "fetchedAt", "sourceUpdatedAt", "captureSha256",
                                              "configRevision", "captureKind")}
        health = read_json(base / "health.json")
        complete = {k: v for k, v in health.items() if k not in (
            "releaseId", "lastComplete", "qualityReleaseId", "coverageReleaseId", "carriedForwardQuotes")}
        shards = {}
        for path in bridge.regular_files(base):
            name = path.relative_to(base).as_posix()
            if name in ("health.json", "manifest.json", "quote-observations.json"):
                continue
            body = read_json(path)
            for key in ("releaseId", "schemaVersion", "availableCropIds", "lastQuoteDate"):
                body.pop(key, None)
            shards[name] = body
        shards["catalogue.json"]["defaults"] = bridge.Coverage(bridge.ROOT).defaults
        rid = digest([1, provenance, [receipt], complete, shards])
        prefix = f"data/v1/r/{rid}/"
        header = {"schemaVersion": 1, "releaseId": rid}
        manifest = {**provenance, **header, "basePath": prefix, "cataloguePath": prefix + "catalogue.json"}
        report = {**complete, "lastComplete": {**health["lastComplete"], "releaseId": rid},
                  "qualityReleaseId": rid, "coverageReleaseId": rid}
        shards.update({"health.json": report, "manifest.json": manifest})
        bundle = self.root / "bundle-2026-11-100-1.zip"
        with ZipFile(bundle, "w", compression=ZIP_DEFLATED) as z:
            z.writestr("data/v1/latest.json", encode(manifest))
            z.writestr("data/v1/health.json", encode(report))
            for name, body in shards.items():
                z.writestr(prefix + name, encode({**header, **body}))
        restored = self.root / "restored"
        tag = "data-archive-2026-11"
        self.storage.upload(tag, [bundle])
        asset = self.storage.assets(tag)[bundle.name]
        self.storage.restore_bundle(restored, asset)
        self.assertEqual(bridge.validate(restored), rid)
        for checksum in (None, "sha256:" + "0" * 64):
            with self.subTest(checksum=checksum), self.assertRaisesRegex(ValueError, "checksum|verification"):
                self.storage.restore_bundle(restored, {**asset, "digest": checksum})
        current = self.candidate("current")
        shutil.copytree(restored / prefix, current / prefix)
        bridge.pack(current, restored, bundle)
        bridge.unpack(bundle, restored)
        self.assertTrue((restored / prefix / "market-crop-reports.json").is_file())
        active = read_json(restored / bridge.VERSION / "latest.json")
        write_json(restored / active["basePath"] / "rules.json",
                   {"schemaVersion": 1, "releaseId": active["releaseId"], "changed": True})
        with self.assertRaisesRegex(ValueError, "immutable content"):
            bridge.validate(restored)
        (base / "quote-observations.json").unlink()
        with self.assertRaisesRegex(ValueError, "immutable content"):
            bridge.validate(site)

    def test_unindexed_v2_pointer_rejects_mixed_origin(self):
        self.deploy("pilot")
        write_json(self.live / bridge.V2 / "latest.json", decode(self.national["a"][1][bridge.v2.LATEST]))
        with patch.object(self.storage, "upload") as upload, patch.object(bridge, "cold_gate"):
            with self.assertRaisesRegex(ValueError, "pointer"):
                self.prepare(self.candidate("pilot", "b"), promote=True)
            upload.assert_not_called()

    def test_transition_pins_bulk_restore_once_and_expire_only_at_rehearsed_sunset(self):
        first = self.deploy("p1", shell="one")
        self.now += timedelta(hours=23)
        second = self.deploy("p2", shell="two")
        self.now += timedelta(hours=24)
        third = self.deploy("p3", "a", "three")
        for label in ("b", "c", "d"):
            self.now += timedelta(minutes=1)
            with patch.object(self.storage, "download", wraps=self.storage.download) as downloads:
                current = self.deploy("p4", label, "four")
            names = [args[0]["name"] for args, _ in downloads.call_args_list]
            required = set(current["bridge"]["pins"]) | {
                ref["asset"] for chain in current["chains"].values() for ref in chain} | {current["previousShell"]}
            self.assertEqual(Counter(names), Counter(required - {current["pair"]}))
        for record in (first, second, third):
            pilot = record["chains"]["v1"][0]["id"]
            self.assertTrue((bridge.revision_root(self.live, "v1", pilot) / "quote-observations.json").is_file())
        self.assertTrue((self.live / "assets/app-one.js").is_file())
        self.assertEqual(len(self.served(bridge.DEPLOYMENT_FILES)["releases"]), 2)
        current = self.deploy("p4", "d", "four", freeze=True)
        self.now = datetime.fromisoformat(current["bridge"]["sunset"]).replace(tzinfo=IST) - timedelta(seconds=1)
        self.assertFalse(self.deploy("p4", "d", "four", freeze=True, retire=True)["bridge"]["retired"])
        self.now += timedelta(seconds=1)
        self.assertFalse(self.deploy("p4", "d", "four", freeze=True)["bridge"]["retired"])
        self.assertTrue(self.deploy("p4", "d", "four", freeze=True, retire=True)["bridge"]["retired"])
        self.assertFalse((self.live / "assets/app-one.js").exists())
        self.assertTrue((self.live / bridge.VERSION / "latest.json").is_file())

    def test_verified_zip_rejects_wrong_scope_missing_object_and_unsafe_paths(self):
        site = self.candidate("p", "a")
        good = self.root / "good.zip"
        stage = self.root / "mp42-stage"
        (stage / "data").mkdir(parents=True)
        shutil.move(site / bridge.V2, stage / bridge.V2)
        bridge.pack(site, site, good, v2_stage=stage)
        with ZipFile(good) as z:
            entries = {name: z.read(name) for name in z.namelist()}
        restored = self.root / "restored"
        bridge.unpack(good, restored)
        self.assertEqual(read_json(restored / bridge.V2 / "latest.json"), read_json(stage / bridge.V2 / "latest.json"))
        quote = next(k for k in entries if "/quotes/mp/" in k)
        for error, path, mutation in (
            ("digest mismatch", quote, b"changed"), ("missing object", quote, None),
            ("Unexpected file", "../out.json", b"{}"), ("Unexpected file", "/outside.json", b"{}"),
            ("Unexpected file", quote.replace("/quotes/", "/private/"), b"{}"),
            ("wrong release or scope", quote, encode({**decode(entries[quote]), "releaseId": "f" * 64})),
            ("wrong release or scope", quote, encode({**decode(entries[quote]), "stateId": "pb"})),
        ):
            with self.subTest(error=error, path=path):
                files = dict(entries)
                if mutation is None:
                    del files[path]
                else:
                    files[path] = mutation
                if error == "wrong release or scope":
                    meta = decode(files[bridge.INVENTORY])
                    meta["files"][quote] = bridge.sha256(mutation).hexdigest()
                    files[bridge.INVENTORY] = encode(meta)
                bad = self.root / "bad.zip"
                with ZipFile(bad, "w") as z:
                    for name, raw in files.items():
                        z.writestr(name, raw)
                with self.assertRaisesRegex(ValueError, error):
                    bridge.unpack(bad, self.root / "rejected")
                self.assertFalse((self.root / "rejected").exists())

    def test_missing_release_missing_shell_and_missing_shard_block_upload(self):
        old = self.deploy("old", "a")
        for missing in ("bundle", "shell", "shard"):
            with self.subTest(missing=missing), patch.object(self.storage, "upload") as upload:
                site = self.candidate("new", "b")
                if missing == "shell":
                    (site / "assets/app-pilot.js").unlink()
                elif missing == "shard":
                    (site / bridge.V2 / "r" / self.national["b"][0] / "geography/anchors.json").unlink()
                else:
                    assets = self.storage.assets("data-archive-2026-12")
                    del assets[old["pair"]]
                with self.assertRaisesRegex(ValueError, "Missing|missing"):
                    self.prepare(site, promote=True)
                upload.assert_not_called()
                self.assertEqual(self.served(bridge.RETENTION), old)

    def test_one_byte_and_one_file_breach_block_upload(self):
        record = self.deploy("a", "a")
        rehearsal = self.candidate("b", "b")
        with patch.object(bridge, "cold_gate"), patch.object(self.storage, "upload", wraps=self.storage.upload) as upload:
            self.assertTrue(self.prepare(rehearsal, promote=True))
            upload.assert_called_once()
        total = bridge.site_budget(rehearsal)
        candidate = self.candidate("b", "b")
        revision = bridge.v2.measure(self.national["b"][1]).revision
        for limit in (
            patch.object(bridge, "SITE_LIMIT", total.raw_bytes - 1),
            patch.object(bridge.v2, "REVISION_LIMIT", bridge.ByteTotals(
                revision.files - 1, revision.raw_bytes, revision.gzip_bytes)),
            patch.object(bridge.v2, "REVISION_LIMIT", bridge.ByteTotals(
                revision.files, revision.raw_bytes - 1, revision.gzip_bytes)),
            patch.object(bridge.v2, "REVISION_LIMIT", bridge.ByteTotals(
                revision.files, revision.raw_bytes, revision.gzip_bytes - 1)),
        ):
            with limit, patch.object(self.storage, "upload") as upload, self.assertRaisesRegex(ValueError, "exceed"):
                self.prepare(candidate, promote=True)
            upload.assert_not_called()
            self.assertEqual(self.served(bridge.RETENTION), record)
        self.assertNotEqual(read_json(rehearsal / bridge.RETENTION)["pair"], record["pair"])

    def test_opt_in_requires_actual_cold_gate_and_default_serves_only_pilot(self):
        site = self.candidate("p", "a")
        with (patch.object(self.storage, "upload") as upload, patch.object(bridge, "ROOT", self.root),
              self.assertRaisesRegex(ValueError, "cold")):
            self.prepare(site, promote=True)
        upload.assert_not_called()
        self.assertTrue(self.prepare(site))
        self.assertFalse((site / bridge.V2).exists())
        self.assertEqual(read_json(site / bridge.VERSION / "latest.json")["schemaVersion"], 1)

    def test_cold_waterfalls_allow_system_fonts_and_keep_the_data_budget(self):
        site = self.candidate("p", "a")
        base = read_json(site / bridge.V2 / "latest.json")["basePath"]
        quote_shard = base + "quotes/mp/maize.json"
        paths = ["index.html", "assets/app-pilot.js", bridge.v2.LATEST, bridge.v2.HEALTH,
                 base + "catalogue.json", base + "states/mp.json", base + "districts/mp-dewas.json", quote_shard]
        scenarios = [{"language": lang, "width": width, "selection": selection, "user": user, "requests": paths,
                      "state": "mp", "district": "mp-dewas", "crop": "maize"}
                     for lang, width, selection, user in product(
                         ("en", "hi"), (320, 430), ("typical", "largest"), ("new", "saved"))]
        bridge.check_waterfalls(site, scenarios)
        with self.assertRaisesRegex(ValueError, "Incomplete or unexpected"):
            bridge.check_waterfalls(site, [{**row, "requests": paths[:-1]} for row in scenarios])

        # Only the data cap fails; the full font-free waterfall is still below 150,000 B.
        (site / quote_shard).write_bytes(Random(0).randbytes(bridge.v2.MAX_FIRST_COMPARISON))
        self.assertLess(sum(bridge.v2.gzip_bytes((site / path).read_bytes()) for path in paths), 150_000)
        with self.assertRaisesRegex(ValueError, "gzip data bytes exceed 40960"):
            bridge.check_waterfalls(site, scenarios)

    def test_cold_waterfalls_measure_actual_shell_fonts_and_data_at_the_boundary(self):
        site = self.candidate("p", "a")
        base = read_json(site / bridge.V2 / "latest.json")["basePath"]
        font = "assets/font-latin.woff2"
        names = ["index.html", "assets/app-pilot.js", font, bridge.v2.LATEST, bridge.v2.HEALTH,
                 base + "catalogue.json", base + "states/mp.json", base + "districts/mp-dewas.json",
                 base + "quotes/mp/maize.json"]
        (site / font).write_bytes(b"")
        size = sum(bridge.v2.gzip_bytes((site / name).read_bytes()) for name in names if name != font)
        (site / font).write_bytes(b"x" * (150_000 - size))
        scenarios = [{"language": lang, "width": width, "selection": selection, "user": user, "requests": names,
                      "state": "mp", "district": "mp-dewas", "crop": "maize"}
                     for lang, width, selection, user in product(
                         ("en", "hi"), (320, 430), ("typical", "largest"), ("new", "saved"))]
        bridge.check_waterfalls(site, scenarios)
        with (site / font).open("ab") as stream:
            stream.write(b"x")
        with self.assertRaisesRegex(ValueError, "150001 bytes"):
            bridge.check_waterfalls(site, scenarios)
        (site / font).write_bytes(b"x")
        with self.assertRaisesRegex(ValueError, "21 requests"):
            bridge.check_waterfalls(site, [{**r, "requests": names + ["index.html"] * 12} for r in scenarios])
        with self.assertRaisesRegex(ValueError, "missing scenarios"):
            bridge.check_waterfalls(site, scenarios[:-1])

    def test_cold_waterfalls_charge_regional_images_to_the_budget(self):
        site = self.candidate("p", "a")
        base = read_json(site / bridge.V2 / "latest.json")["basePath"]
        regular = ["index.html", "assets/app-pilot.js", bridge.v2.LATEST, bridge.v2.HEALTH,
                   base + "catalogue.json", base + "states/mp.json", base + "districts/mp-dewas.json",
                   base + "quotes/mp/maize.json"]
        art = self.region_art(site, b"<svg/>")
        used = sum(bridge.v2.gzip_bytes((site / name).read_bytes()) for name in [*regular, art])
        photo = f"regions/photo/mp-{'a' * 10}.jpg"
        (site / photo).parent.mkdir()
        (site / photo).write_bytes(b"x" * (150_001 - used))
        scenarios = [{"language": lang, "width": width, "selection": selection, "user": user,
                      "requests": [*regular, art, photo], "state": "mp", "district": "mp-dewas", "crop": "maize"}
                     for lang, width, selection, user in product(
                         ("en", "hi"), (320, 430), ("typical", "largest"), ("new", "saved"))]
        with self.assertRaisesRegex(ValueError, "150001 bytes"):
            bridge.check_waterfalls(site, scenarios)

    def test_health_changes_coalesce_with_prices_and_freeze_preserves_pilot_bytes(self):
        self.deploy("pilot", "a")
        old = [(self.live / bridge.VERSION / name).read_bytes() for name in ("latest.json", "health.json")]
        site = self.candidate("updated", "b")
        health = site / bridge.V2 / "health.json"
        write_json(health, {**read_json(health), "incidents": ["late_feed"]})
        with patch.object(bridge, "cold_gate"), patch.object(self.storage, "upload", wraps=self.storage.upload) as upload:
            self.assertTrue(self.prepare(site, promote=True, freeze=True))
        upload.assert_called_once()
        self.assertEqual(old, [(site / bridge.VERSION / name).read_bytes() for name in ("latest.json", "health.json")])
        self.assertEqual(read_json(site / bridge.V2 / "health.json")["incidents"], ["late_feed"])
        self.assertEqual(read_json(site / bridge.V2 / "latest.json")["releaseId"], self.national["b"][0])
        self.live = site
        original_sunset = self.served(bridge.RETENTION)["bridge"]["sunset"]
        self.now += timedelta(days=4)
        record = self.deploy("updated", "b", "new-shell", freeze=True)
        self.assertGreater(record["bridge"]["sunset"], original_sunset)
        self.assertTrue((self.live / "assets/app-pilot.js").is_file())

    def test_v1_legacy_zip_and_wrong_served_pointer(self):
        pilot = self.candidate("legacy")
        archive = self.root / "legacy.zip"
        # A capture created before MP-44 has no interior inventory.
        with ZipFile(archive, "w") as z:
            for p in bridge.regular_files(pilot / "data"):
                z.write(p, p.relative_to(pilot))
        target = self.root / "legacy-restore"
        bridge.unpack(archive, target)
        self.assertEqual(bridge.validate(pilot), bridge.validate(target))
        self.deploy("current", "a")
        self.live.joinpath("data/v2/latest.json").write_bytes((self.live / bridge.VERSION / "latest.json").read_bytes())
        with patch.object(self.storage, "upload") as upload, self.assertRaisesRegex(ValueError, "pointer"):
            self.prepare(self.candidate("next", "b"), promote=True)
        upload.assert_not_called()

    def test_legacy_directory_lookup_downloads_only_the_selected_bulk_asset(self):
        sites = [self.candidate(label) for label in ("a", "b", "c")]
        for sequence, site in enumerate(sites):
            path = self.root / f"bundle-2026-12-{sequence}-1.zip"
            bridge.pack(site, site, path)
            self.storage.upload("data-archive-2026-12", [path])

        def range_read(request, *, timeout):
            filename = Path(urlsplit(request.full_url).path).name
            _, raw = self.assets["data-archive-2026-12"][filename]
            low, high = map(int, request.get_header("Range").removeprefix("bytes=").split("-"))
            self.assertLess(high - low + 1, len(raw))
            response = io.BytesIO(raw[low:high + 1])
            response.status = 206
            response.headers = {"Content-Range": f"bytes {low}-{high}/{len(raw)}"}
            return response

        wanted = bridge.release_ids(sites[0])["v1"]
        index = {str(p.relative_to(sites[0])) for p in bridge.regular_files(bridge.revision_root(sites[0], "v1", wanted))}
        with (patch.object(bridge, "urlopen", side_effect=range_read),
              patch.object(self.storage, "download", wraps=self.storage.download) as downloads):
            cache = bridge.BundleCache(self.storage, self.root / "cache")
            ref = cache.legacy_ref(wanted, index)
            cache.restore(ref["asset"])
        self.assertEqual([c.args[0]["name"] for c in downloads.call_args_list], ["bundle-2026-12-0-1.zip"])

    def test_entering_dual_requires_full_legacy_advertisement_history(self):
        legacy_site = self.candidate("legacy")
        self.live = legacy_site
        rid = bridge.release_ids(legacy_site)["v1"]
        prefix = bridge.revision_root(legacy_site, "v1", rid)
        paths = sorted(str(p.relative_to(legacy_site)) for p in bridge.regular_files(prefix))
        write_json(legacy_site / bridge.DEPLOYMENT_FILES, {"releaseId": rid, "releases": {rid: paths}})
        self.deploy("legacy")
        self.now += timedelta(hours=48)
        with patch.object(self.storage, "upload") as upload, self.assertRaisesRegex(ValueError, "48 hours"):
            self.prepare(self.candidate("legacy", "a"), promote=True)
        upload.assert_not_called()
        self.now += bridge.ROLLOUT_WINDOW
        record = self.deploy("legacy", "a")
        self.assertIn(rid, record["bridge"]["pins"].values())

    def test_missing_capture_cannot_bootstrap_over_live_pilot(self):
        served = self.deploy("live")
        with patch.object(self.storage, "upload") as upload, self.assertRaisesRegex(ValueError, "bootstrap blocked"):
            self.prepare(self.candidate("seed"), restore_capture=True)
        upload.assert_not_called()
        self.assertEqual(self.served(bridge.RETENTION), served)

    def test_workflow_assembly_restores_latest_capture_once_after_shell_build(self):
        capture = self.candidate("first", "a")
        archive = self.root / "bundle-2026-12-123-1.zip"
        bridge.pack(capture, capture, archive)
        self.storage.upload("data-archive-2026-12", [archive])
        shell = self.candidate("unused", shell="built")
        shutil.rmtree(shell / "data")
        with patch.object(self.storage, "download", wraps=self.storage.download) as download:
            self.assertTrue(self.prepare(shell, restore_capture=True))
        self.assertEqual([c.args[0]["name"] for c in download.call_args_list], [archive.name])
        self.assertEqual(bridge.release_ids(shell), {"v1": bridge.release_ids(capture)["v1"]})
        self.assertTrue((shell / "assets/app-built.js").is_file())

    def test_workflow_rechecks_origin_and_rollout_window_before_pages(self):
        script = subprocess.check_output([
            "ruby", "-ryaml", "-e",
            'puts YAML.safe_load_file(".github/workflows/deploy.yml").dig("jobs","deploy","steps").first.fetch("run")',
        ], cwd=bridge.ROOT, text=True)
        mock = self.root / "curl"
        mock.write_text('#!/bin/bash\nprintf "%s" "$MOCK_BODY" > "$RUNNER_TEMP/base"\nprintf "%s" "$MOCK_STATUS"\n')
        mock.chmod(0o755)
        checksum = bridge.sha256(b"served").hexdigest()
        for case, status, body, expected, seconds, code in (
            ("same", 200, "served", checksum, 1800, 0), ("race", 200, "different", checksum, 1800, 1),
            ("first", 404, "", "missing", 1800, 0), ("missing", 404, "", checksum, 1800, 1),
            ("expired", 200, "served", checksum, 30, 1),
        ):
            with self.subTest(case=case):
                env = {**os.environ, "PATH": f"{self.root}:{os.environ['PATH']}", "RUNNER_TEMP": str(self.root),
                       "ROLLOUT_BY": str(int(time.time()) + seconds), "ORIGIN": "https://fixture.invalid",
                       "BASE_PATH": str(bridge.RETENTION), "BASE_DIGEST": expected, "MOCK_STATUS": str(status),
                       "MOCK_BODY": body, "GITHUB_RUN_ID": "1", "GITHUB_RUN_ATTEMPT": "1"}
                result = subprocess.run(["bash", "-ec", script], env=env, capture_output=True)
                self.assertEqual(result.returncode, code)
