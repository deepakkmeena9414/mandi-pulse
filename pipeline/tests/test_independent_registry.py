"""Independent MP-41 roster and dated-binding contract checks."""
import re
import unittest
from datetime import date
import json
from pathlib import Path

from pipeline.coverage import Registry

ROOT = Path(__file__).parents[2]


class IndependentRegistry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = ROOT / "config/registry"
        cls.registry = Registry(cls.path)

    def test_pilot_ids_names_channels_and_stable_load(self):
        pilot_districts = json.loads((ROOT / "config/geo/districts.json").read_text())
        pilot_markets = json.loads((ROOT / "config/geo/markets.json").read_text())
        self.assertEqual(len(pilot_districts["districts"]), 125)
        self.assertEqual(len(pilot_markets["markets"]), 268)
        again = Registry(self.path)
        self.assertEqual(again.revision, self.registry.revision)
        self.assertEqual(set(again.districts), set(self.registry.districts))
        self.assertEqual(set(again.markets), set(self.registry.markets))
        for row in [*self.registry.districts.values(), *self.registry.markets.values()]:
            names = row["names"]
            if names.get("hi") is not None:
                self.assertNotEqual(names["hi"], names["en"])
                self.assertIsNone(re.search(r"[A-Za-z]", names["hi"]))
        self.assertLessEqual({row["channel"] for row in self.registry.markets.values()},
                             {"wholesale", "other", None})

    def test_every_committed_place_resolves_once_for_each_feed_audit_day(self):
        # The frozen four-file audit window named by ADR 0011.
        days = [date(2026, 11, 29), date(2026, 12, 1), date(2026, 12, 3), date(2026, 12, 4)]
        for day in days:
            for feed in ("daily", "historical"):
                for (kind, alias_feed, source), aliases in self.registry._aliases.items():
                    if alias_feed != feed or kind not in ("district", "market"):
                        continue
                    active = [a for a in aliases if a.window.contains(day) and a.decision != "pending"]
                    if not active:
                        continue
                    self.assertEqual(len(active), 1)
                    resolver = self.registry.resolve_district if kind == "district" else self.registry.resolve_market
                    got = resolver(source, feed=feed, on=day)
                    self.assertEqual(got.entity_id, active[0].entity_id)
