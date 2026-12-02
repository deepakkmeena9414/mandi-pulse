"""Check the reproducible Hindi registry and its published labels."""

import collections
import re
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from pipeline.__main__ import run
from pipeline.codec import ROOT, read_json
from scripts.geo.build_names import build


class HindiNamesTests(unittest.TestCase):
    def test_registry_can_be_rebuilt_offline(self):
        with patch("socket.socket", side_effect=AssertionError("Tests must stay offline")):
            names = build(ROOT)
        self.assertEqual(names, read_json(ROOT / "config/geo/names.json"))
        self.assertEqual(names["mp-indore"], {"hi": "इंदौर", "source": "osm_name_hi", "needsReview": False})
        self.assertEqual(names["mp-ujjain"]["hi"], "उज्जैन")
        self.assertEqual(names["pb-tanda-urmur"]["hi"], "उड़मुड़ टांडा")
        markets = read_json(ROOT / "config/geo/markets.json")["markets"]
        kukshi = next(row for row in markets if row["names"]["en"] == "Kukshi")
        self.assertEqual(names[kukshi["id"]], {"hi": "कुक्षी", "source": "transliterated", "needsReview": True})
        rupaidiha = next(row for row in markets if row["names"]["en"] == "Rupaidiha")
        self.assertEqual(names[rupaidiha["id"]], {"hi": "रुपईडीहा", "source": "transliterated", "needsReview": True})
        self.assertTrue(all(name["needsReview"] == (name["source"] == "transliterated") for name in names.values()))

    @patch("socket.socket", side_effect=AssertionError("Tests must stay offline"))
    def test_both_saved_days_publish_hindi_for_every_district_and_market(self, _socket):
        names = read_json(ROOT / "config/geo/names.json")
        coverage = read_json(ROOT / "config/coverage.json")
        english = {}
        for kind in ("districts", "markets"):
            english.update((row["id"], row["names"]["en"]) for row in coverage[kind])
            geo = read_json(ROOT / coverage["geographyRegistry"][kind])
            english.update((row["id"], row["names"]["en"]) for row in geo[kind])
        with tempfile.TemporaryDirectory() as folder:
            site, archive = Path(folder) / "site", Path(folder) / "archive"
            published_ids = set()
            for day in (date(2026, 11, 29), date(2026, 11, 30)):
                with self.subTest(day=day):
                    manifest = run(day, ROOT / f"data/snapshots/{day}.json", archive, site)
                    release = site / manifest["basePath"]
                    rows = read_json(release / "catalogue.json")["districts"]
                    for path in (release / "markets").glob("*.json"):
                        rows.extend(read_json(path)["markets"])
                    ids = collections.Counter(row["id"] for row in rows)
                    self.assertTrue(all(count == 1 for count in ids.values()))
                    self.assertLessEqual(ids.keys(), names.keys())
                    published_ids.update(ids)
                    for row in rows:
                        key = row["id"]
                        hindi = row["names"]["hi"]
                        self.assertEqual(hindi, names[key]["hi"], key)
                        self.assertRegex(hindi, r"[\u0900-\u097f]", key)
                        self.assertFalse(re.search(r"[a-z]", hindi, re.IGNORECASE), key)
                        expected_english = english[key] if key in english else row["sourceTuple"][2]
                        self.assertEqual(row["names"]["en"], expected_english, key)
            self.assertEqual(published_ids, names.keys())
