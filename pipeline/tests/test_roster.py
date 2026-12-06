"""MP-39. Exercise the opt-in registry using only frozen, aggregate evidence."""

import csv
import gzip
from hashlib import sha256
import socket
import tempfile
import unittest
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from pipeline.codec import ROOT, encode, read_json
from pipeline.coverage import COMPARABLE, PENDING, Coverage, Registry, load_coverage
from scripts.explore import roster_census as census


def setUpModule():
    for name in ("socket", "create_connection", "getaddrinfo", "gethostbyname",
                 "gethostbyname_ex", "gethostbyaddr", "getnameinfo"):
        guard = patch.object(socket, name, side_effect=AssertionError("Roster tests must stay offline"))
        guard.start()
        unittest.addModuleCleanup(guard.stop)


def sheet(name):
    with (census.REGISTRY / "census" / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


class ReviewedRoster(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = load_coverage(ROOT, use_registry=True)
        cls.scopes = sheet("scopes.csv")
        cls.labels = sheet("labels.csv")

    def test_seed_successor_and_all_pilot_ids(self):
        seed = Registry(census.REGISTRY / "fixtures/mp38")
        self.assertEqual(seed.revision, "6e0cafa018145d055d2e70f84daca68201fa8cddeefc9e3e8551f84741813c4d")
        self.registry.validate_successor(seed)
        self.assertIsInstance(load_coverage(ROOT), Coverage)
        pilot = read_json(ROOT / "config/coverage.json")
        self.assertEqual(len(pilot["crops"]), 15)
        identities = {row["label"]: row["id"] for row in self.labels}
        for crop in pilot["crops"]:
            self.assertEqual(identities[crop["sourceLabel"]], crop["id"])
        for state in pilot["states"]:
            self.assertEqual(self.registry.states[state["id"]]["fee"],
                             {key: state[key] for key in ("feePct", "feeAsOf", "feeSource")})

    def test_jurisdictions_and_exact_dated_aliases(self):
        states = self.registry.states
        self.assertEqual(Counter(s["kind"] for s in states.values()), {"state": 28, "ut": 8})
        self.assertEqual({s["lgdCode"] for s in states.values()}, set(range(1, 39)) - {25, 26})
        lgd_order = "jk hp pb ch uk hr dl rj up br sk ar nl mn mz tr ml as wb jh od cg mp gj mh ap ka ga ld kl tn py an ts la dh"
        for code, state_id in zip(sorted(set(range(1, 39)) - {25, 26}), lgd_order.split()):
            self.assertEqual((states[state_id]["lgdCode"], states[state_id]["adminCode"]),
                             (code, "IN-" + state_id.upper()))
        for s in states.values():
            self.assertTrue(s["locales"]["hi"]["reviewed"])
            if s["id"] not in {"mp", "pb", "up"}:
                self.assertIsNone(s["fee"]["feePct"])
        labels = {(r["feed"], r["state"], r["state_id"]) for r in self.scopes}
        bindings = read_json(census.REGISTRY / "aliases.json")
        self.assertCountEqual([(a["feed"], a["sourceTuple"][0], a["entityId"]) for a in bindings], labels)
        for alias in bindings:
            feed, label = alias["feed"], alias["sourceTuple"][0]
            dates = {d for r in self.scopes if (r["feed"], r["state"]) == (feed, label)
                     for d in census.DAYS if int(r[d])}
            self.assertEqual(alias["effectiveFrom"], min(dates))
            for day in dates:
                self.assertEqual(self.registry.resolve_state(label, feed=feed, on=date.fromisoformat(day)).entity_id,
                                 alias["entityId"])
        self.assertEqual(set(states) - {sid for _, _, sid in labels}, {"ar", "dh", "jh", "la", "ld", "mz", "sk"})
        self.assertTrue({("historical", raw, sid) for raw, sid in [
            ("Keralam", "kl"), ("Chattisgarh", "cg"), ("Pondicherry", "py"),
            ("NCT of Delhi", "dl"), ("Andaman and Nicobar", "an")]} <= labels)

    def test_every_observed_scope_resolves_on_every_audited_day(self):
        totals, counts = Counter(), Counter()
        expected = set()
        for r in self.scopes:
            key = r["commodity_id"], r["feed"], r["label"], r["code"], r["state_id"]
            self.assertNotIn(key, expected)
            expected.add(key)
            for day in census.DAYS:
                n = int(r[day])
                if n:
                    match = self.registry.resolve_commodity(r["label"], feed=r["feed"], code=r["code"] or None,
                                                            on=date.fromisoformat(day), state_id=r["state_id"])
                    self.assertIsNotNone(match.review, key)
                    self.assertEqual((match.entity_id, match.basis, match.review["reason"]),
                                     (r["commodity_id"], r["basis"], r["reason"]))
                    totals[r["feed"], day] += n
                    counts[r["label"], match.basis] += n
        self.assertEqual(totals, {("daily", "2026-11-29"): 7995, ("daily", "2026-12-06"): 7925,
                                  ("historical", "2026-11-29"): 12822, ("historical", "2026-12-04"): 21970})
        configured = [(crop["id"], source["feed"], source["label"], source["code"] or "", state)
                      for crop in self.registry.commodities.values() for source in crop["sources"]
                      for decision in source["decisions"] for state in decision["stateIds"]]
        self.assertCountEqual(configured, expected)
        self.assertEqual(len({r["label"] for r in self.labels}), 278)
        self.assertEqual(len(self.registry.commodities), 278)
        for r in self.labels:
            amounts = [counts[r["label"], b] for b in (COMPARABLE, "excluded", PENDING)]
            self.assertEqual(amounts, [int(r[k]) for k in ("admitted_rows", "excluded_rows", "pending_rows")])
            self.assertEqual(sum(amounts), int(r["rows"]))
        self.assertEqual(Counter(r["status"] for r in self.labels), {COMPARABLE: 119, "excluded": 41, PENDING: 118})

    def test_category_exclusions_include_high_quotes(self):
        excluded = {r["label"] for r in self.labels if r["status"] == "excluded"}
        self.assertTrue({"Cow", "Calf", "Bull", "Ox", "He Buffalo", "She Buffalo", "Goat", "Pigs", "Hen",
                         "Cock", "Egg", "Bamboo", "Wood", "Firewood", "Tender Coconut", "Betal Leaves",
                         "Gladiolus Cut Flower", "Jarbara", "Orchid", "Lotus", "Carnation", "Anthorium",
                         "Tube Rose(Double)", "Tube Rose(Loose)", "Tube Rose(Single)", "Mustard Oil",
                         "Broomstick(Flower Broom)"} <= excluded)
        for r in self.scopes:
            if r["label"] in excluded:
                self.assertEqual(r["basis"], "excluded")
        self.assertTrue(any(Decimal(r["maximum"]) >= 16000 and r["basis"] == "excluded"
                            for r in self.scopes if r["label"] == "Jarbara"))

    def test_all_admissions_have_independent_peer_and_no_cross_feed_conflict(self):
        peers = defaultdict(list)
        by_state = defaultdict(list)
        for r in self.scopes:
            by_state[r["label"], r["state_id"]].append(r)
            if r["basis"] == COMPARABLE:
                peers[r["label"], r["feed"]].append(r)
        for entries in peers.values():
            for r in entries:
                center, reference = Decimal(r["median"]), Decimal(r["peer_median"])
                self.assertGreaterEqual(int(r["markets"]), 2)
                self.assertGreaterEqual(min(center, reference), 100)
                for peer_center in (reference, Decimal(r["peer_state_median"])):
                    self.assertGreaterEqual(peer_center, 100)
                    self.assertLessEqual(max(center, peer_center), 3 * min(center, peer_center))
                self.assertTrue(any(p["state_id"] != r["state_id"] and
                                    int(p["rows"]) + int(r["rows"]) >= 5 and
                                    Decimal(p["median"]) <= center * 3 and center <= Decimal(p["median"]) * 3
                                    for p in entries), (r["label"], r["state_id"]))
                lot_center = Decimal(r["lot_median"])
                self.assertGreaterEqual(int(r["lot_markets"]), 2)
                for key in ("lot_peer_median", "lot_peer_state_median"):
                    ref = Decimal(r[key])
                    self.assertLessEqual(max(lot_center, ref), 3 * min(lot_center, ref))
                for other in by_state[r["label"], r["state_id"]]:
                    if int(other["markets"]) >= 2:
                        self.assertNotEqual(other["reason"], "state_price_divergence")
                        other_center = Decimal(other["median"])
                        self.assertLessEqual(max(center, other_center), 3 * min(center, other_center))

    def test_known_splits_and_rare_mass_crops(self):
        ranks = {r["label"]: i for i, r in enumerate(self.labels, 1)}
        for label, state in [("Ajwan", "mp"), ("Kulthi(Horse Gram)", "ka")]:
            self.assertGreater(ranks[label], 150)
            match = self.registry.resolve_commodity(label, feed="historical", state_id=state, on=date(2026, 12, 4))
            self.assertTrue(match.comparable)
        for label, state in [("Coconut", "ka"), ("Onion Green", "mh"), ("Onion Green", "gj"),
                             ("Onion Green", "rj"), ("Onion Green", "tn"), ("Potato", "tn")]:
            match = self.registry.resolve_commodity(label, feed="historical", state_id=state, on=date(2026, 12, 4))
            self.assertEqual((match.basis, match.review["reason"]), (PENDING, "state_price_divergence"))
        punjab = self.registry.resolve_commodity("Potato", feed="historical", state_id="pb", on=date(2026, 12, 4))
        self.assertEqual(punjab.review["reason"], "cross_feed_conflict")
        self.assertTrue(self.registry.resolve_commodity("Potato", feed="historical", state_id="mp",
                                                        on=date(2026, 12, 4)).comparable)
        unstable = self.registry.resolve_commodity("Indian Beans(Seam)", feed="historical", state_id="jk",
                                                   on=date(2026, 12, 4))
        self.assertEqual((unstable.basis, unstable.review["reason"]), (PENDING, "revision_sensitive"))
        daily = dict(on=date(2026, 12, 6), state_id="tn", feed="daily")
        self.assertIsNotNone(self.registry.resolve_commodity("Sweet Corn ", **daily).entity_id)
        self.assertIsNone(self.registry.resolve_commodity("Sweet Corn", **daily).entity_id)

    def test_owner_queue_and_summary_rebuild_from_frozen_measurements(self):
        measurements = []
        for row in self.scopes:
            r = dict(row)
            for key in ("state_id", "commodity_id", "category", "basis", "reason", "evidence_kinds"):
                del r[key]
            for key in ("rows", *census.DAYS):
                r[key] = int(r[key])
            measurements.append(r)
        with tempfile.TemporaryDirectory() as tmp:
            for name, rows in census.reports(measurements, self.registry).items():
                target = Path(tmp) / name
                census.write_csv(target, rows)
                self.assertEqual(target.read_bytes(), (census.REGISTRY / "census" / name).read_bytes())
        queue = sheet("owner-review.csv")
        self.assertEqual([int(r["rows"]) for r in queue], sorted((int(r["rows"]) for r in queue), reverse=True))
        names = [r for r in queue if r["task"] == "hindi"]
        self.assertEqual(len(names), 314)
        for r in names:
            entities = self.registry.states if r["state"] else self.registry.commodities
            hi = entities[r["id"]]["locales"]["hi"]
            self.assertEqual((r["hi"], r["review_needed"]), (hi["name"], str(not hi["reviewed"])))
            self.assertRegex(hi["name"], "[ऀ-ॿ]")
        self.assertCountEqual([(r["label"], r["feed"], r["state"], r["rows"]) for r in queue if r["task"] == "unit"],
                              [(r["label"], r["feed"], r["state_id"], r["rows"]) for r in self.scopes
                               if r["basis"] == PENDING])

    def test_peer_median_omits_self_and_single_market_duplicates(self):
        def sample(prices, markets):
            return census.Sample(list(map(Decimal, prices)), set(markets), Counter({"2026-11-29": len(prices)}))
        states = {"A": sample(["123.01"] * 30, ["a", "b"]), "B": sample(["300.01", "300.02"], ["a", "b"]),
                  "C": sample(["1"] * 51, ["a"])}
        rows = list(census.measurements({("Test ", "historical", "007"): states}))
        self.assertEqual((rows[0]["label"], rows[0]["code"]), ("Test ", "007"))
        self.assertEqual((rows[0]["peer_states"], rows[0]["peer_rows"], rows[0]["peer_median"]),
                         (1, 2, Decimal("300.015")))
        self.assertEqual(rows[0]["national_median"], 1)

    def test_conflicting_revisions_cannot_corroborate_units(self):
        row = dict(state="A", district="D", market="M", commodity="Grain", variety="Other", grade="FAQ",
                   arrival_date="29/11/2026", min_price=100, max_price=300, modal_price=200)
        separate = dict(row, variety="other")
        corrected = dict(row, modal_price=225)
        self.assertEqual(list(census.uncontested_lots([row, separate, corrected, row, separate])), [separate])

    def test_capture_decoding_exact_text_codes_dates_and_fingerprint(self):
        row = dict(Commodity="Test ", State="Original", District="D", Market="M", Arrival_Date="29/11/2026",
                   Commodity_Code="007", Modal_Price=Decimal("123.45678901234567891"))
        with tempfile.TemporaryDirectory() as tmp, patch.object(census, "ROOT", Path(tmp)):
            historical = Path(tmp) / "historical.json"
            daily = Path(tmp) / "daily.json.gz"
            historical.write_bytes(encode([row]))
            daily.write_bytes(gzip.compress(encode({"records": [
                {k.lower(): v for k, v in row.items() if k != "Commodity_Code"}]})))
            inputs = [(feed, "2026-11-29", p.name, sha256(p.read_bytes()).hexdigest())
                      for feed, p in (("daily", daily), ("historical", historical))]
            with patch.object(census, "INPUTS", inputs):
                actual = census.observations()
                self.assertEqual(set(actual), {("Test ", "daily", ""), ("Test ", "historical", "007")})
                self.assertEqual(actual["Test ", "historical", "007"]["Original"].prices, [row["Modal_Price"]])
                historical.write_bytes(encode([dict(row, Arrival_Date="11/29/2026")]))
                with self.assertRaisesRegex(ValueError, "Fingerprint mismatch"):
                    census.observations()
                inputs[1] = ("historical", "2026-11-29", historical.name, sha256(historical.read_bytes()).hexdigest())
                with self.assertRaises(ValueError):
                    census.observations()
