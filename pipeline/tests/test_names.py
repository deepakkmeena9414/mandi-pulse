"""Check the reproducible Hindi registry and its published labels."""

import collections
import json
import re
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from pipeline.__main__ import run
from pipeline.codec import ROOT, digest, read_json
from scripts.geo.build_names import build, snapshot_markets


class HindiNamesTests(unittest.TestCase):
    def test_registry_can_be_rebuilt_offline(self):
        with patch("socket.socket", side_effect=AssertionError("Tests must stay offline")):
            names = build(ROOT)
        self.assertEqual(names, read_json(ROOT / "config/geo/names.json"))
        self.assertEqual(names["mp-indore"], {
            "hi": "इंदौर", "source": "osm_name_hi", "needsReview": False, "searchAliases": ["इन्दौर ज़िला"],
        })
        self.assertEqual(names["mp-ujjain"]["hi"], "उज्जैन")
        self.assertEqual(names["pb-tanda-urmur"]["hi"], "उड़मुड़ टांडा")
        self.assertIn("टांडा उड़मुड़", names["pb-tanda-urmur"]["searchAliases"])
        markets = read_json(ROOT / "config/geo/markets.json")["markets"]
        kukshi = next(row for row in markets if row["names"]["en"] == "Kukshi")
        self.assertEqual(names[kukshi["id"]], {"hi": "कुक्षी", "source": "transliterated", "needsReview": True})
        rupaidiha = next(row for row in markets if row["names"]["en"] == "Rupaidiha")
        self.assertEqual(names[rupaidiha["id"]], {"hi": "रुपईडीहा", "source": "transliterated", "needsReview": True})
        self.assertTrue(all(name["needsReview"] == (name["source"] == "transliterated") for name in names.values()))

    @patch("socket.socket", side_effect=AssertionError("Tests must stay offline"))
    def test_both_saved_days_publish_hindi_for_every_district_and_market(self, _socket):
        coverage = read_json(ROOT / "config/coverage.json")
        english = {}
        for kind in ("districts", "markets"):
            english.update((row["id"], row["names"]["en"]) for row in coverage[kind])
            geo = read_json(ROOT / coverage["geographyRegistry"][kind])
            english.update((row["id"], row["names"]["en"]) for row in geo[kind])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            site, archive = root / "site", root / "archive"
            shutil.copytree(ROOT / "config", root / "config")
            snapshots = root / "data/snapshots"
            snapshots.mkdir(parents=True)
            (root / "data/geo").symlink_to(ROOT / "data/geo", target_is_directory=True)
            for path in (ROOT / "data/snapshots").glob("*.json"):
                (snapshots / path.name).symlink_to(path)
            future_source = ("Madhya Pradesh", "Synthetic district", "Kukshi")
            (snapshots / "2099-12-01.json").write_text(json.dumps({"records": [{
                **dict(zip(("state", "district", "market"), future_source)),
                "commodity": "Soyabean", "arrival_date": "01/12/2099",
            }]}), encoding="utf-8")
            names = build(root)
            future_id = f"mp-source-{digest(future_source)[:24]}"
            self.assertIn(future_id, names)
            (root / "config/geo/names.json").write_text(json.dumps(names), encoding="utf-8")
            for day in (date(2026, 11, 29), date(2026, 11, 30)):
                with self.subTest(day=day):
                    with patch("pipeline.__main__.ROOT", root):
                        manifest = run(day, snapshots / f"{day}.json", archive, site)
                    release = site / manifest["basePath"]
                    rows = read_json(release / "catalogue.json")["districts"]
                    for path in (release / "markets").glob("*.json"):
                        rows.extend(read_json(path)["markets"])
                    ids = collections.Counter(row["id"] for row in rows)
                    self.assertTrue(all(count == 1 for count in ids.values()))
                    self.assertLessEqual(ids.keys(), names.keys())
                    self.assertNotIn(future_id, ids)
                    for row in rows:
                        key = row["id"]
                        hindi = row["names"]["hi"]
                        self.assertEqual(hindi, names[key]["hi"], key)
                        self.assertRegex(hindi, r"[\u0900-\u097f]", key)
                        self.assertFalse(re.search(r"[a-z]", hindi, re.IGNORECASE), key)
                        expected_english = english[key] if key in english else row["sourceTuple"][2]
                        self.assertEqual(row["names"]["en"], expected_english, key)
                        self.assertTrue(set(names[key].get("searchAliases", [])) <= set(row.get("searchAliases", [])), key)
                    hoshiarpur = next(row for row in rows if row["id"] == "pb-hoshiarpur")
                    self.assertIn("टांडा उड़मुड़", hoshiarpur["searchAliases"])

                    ujjain = next(row for row in rows if row["id"] == "mp-ujjain")
                    local_districts = {"mp-ujjain", *ujjain["neighbourIds"]}
                    scoped = release / "comparison/mp-ujjain"
                    markets = read_json(scoped / "markets.json")["markets"]
                    expected = [row for row in read_json(release / "markets/mp.json")["markets"]
                                if row["displayDistrictId"] in local_districts]
                    self.assertEqual(markets, expected)
                    local_ids = {row["id"] for row in markets}
                    state_quotes = read_json(release / "quotes/mp/soybean.json")["quotes"]
                    self.assertEqual(read_json(scoped / "quotes/soybean.json")["quotes"],
                                     [quote for quote in state_quotes if quote["marketId"] in local_ids])

    def test_registry_discovery_skips_non_string_blank_and_non_exact_commodities(self):
        coverage = read_json(ROOT / "config/coverage.json")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            snapshots = root / "data/snapshots"
            snapshots.mkdir(parents=True)
            (snapshots / "2026-12-01.json").write_text(json.dumps({"records": [{
                "state": "Madhya Pradesh", "district": "Synthetic district", "market": f"Market {index}",
                "commodity": commodity, "arrival_date": "01/12/2026",
            } for index, commodity in enumerate(([], {}, None, 17, "", "  ", " Soyabean ", "Soyabean"))]}), encoding="utf-8")
            names = dict(snapshot_markets(root, coverage, {"Madhya Pradesh": "mp"}, {}))
            self.assertEqual([market["sourceTuple"][2] for market in names.values()], ["Market 7"])
