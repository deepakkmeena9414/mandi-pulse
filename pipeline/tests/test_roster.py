"""MP-39. Exercise the opt-in registry using only frozen, aggregate evidence."""

import csv
import json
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
from scripts.geo.import_geography import frozen_registry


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

    def test_market_conflict_withholds_haryana_onion(self):
        row = self.scope("Onion", "historical", "hr")
        self.assertEqual(row["basis"], PENDING)
        for market in ("Rania(Jiwan nagar) APMC", "Rania APMC"):
            self.assertIn(market, row["reason"])
            self.assertTrue(any(r["market"] == market and r["label"] == "Onion"
                                for r in sheet("market-conflicts.csv")))

    def scope(self, label, feed, state):
        return next(r for r in self.scopes if (r["label"], r["feed"], r["state_id"]) == (label, feed, state))

    def test_quarantined_garlic_cannot_replicate(self):
        row = self.scope("Garlic", "daily", "pb")
        self.assertEqual(int(row["lot_markets"]), 1)
        self.assertEqual((row["basis"], row["reason"]), (PENDING, "unresolved_market_replication"))
        self.assertEqual((int(row["rows"]), int(row["lot_rows"]), Decimal(row["lot_median"])),
                         (3, 2, Decimal(16000)))

    def test_pooled_tamil_nadu_rows_cannot_veto_up_potato(self):
        row = self.scope("Potato", "daily", "up")
        self.assertEqual(row["basis"], COMPARABLE)
        self.assertGreater(Decimal(row["peer_median"]), 3 * Decimal(row["lot_median"]))
        self.assertLessEqual(Decimal(row["peer_state_median"]), 3 * Decimal(row["lot_median"]))

    def test_policy_and_breadth_extend_to_sparse_observed_states(self):
        self.assertEqual(self.scope("Wheat", "historical", "pb")["reason"], "national_price_policy")
        self.assertEqual(self.scope("Potato", "daily", "ch")["reason"], "replicated_breadth")
        self.assertEqual(self.scope("Paddy(Fine/Superfine/Grade A)", "daily", "ap")["reason"], "national_price_policy")
        for r in self.scopes:
            if r["reason"] == "national_price_policy":
                self.assertNotIn(r["label"], {"Mustard Oil", "Cotton Seed", "Maida Atta", "Masur Dal"})

    def test_pilot_decisions_have_documented_exceptions(self):
        pilot = load_coverage(ROOT)
        readme = (census.REGISTRY / "census/README.md").read_text()
        observed = [r for r in self.scopes if (r["state_id"], r["commodity_id"]) in pilot.pairs]
        self.assertEqual((len(observed), sum(int(r["rows"]) for r in observed)), (73, 4254))
        for r in observed:
            if r["basis"] != COMPARABLE:
                self.assertIn(f'| {r["label"]} | {r["state"]} | {r["feed"]} | {r["reason"]} |', readme)

    def test_picker_names_preserve_pilot_and_source_spellings(self):
        self.assertEqual(self.registry.states["dl"]["names"]["en"], "Delhi")
        long_names = {s["id"]: len(s["names"]["en"]) for s in self.registry.states.values()
                      if len(s["names"]["en"]) > 20}
        self.assertEqual(long_names, {"an": 27, "dh": 40})
        by_label = {s["label"]: crop["names"]["en"] for crop in self.registry.commodities.values()
                    for s in crop["sources"]}
        for label, name in {"Bhindi(Ladies Finger)": "Bhindi (lady finger)", "Chow Chow": "Chow chow",
                            "Tapioca": "Tapioca", "Colacasia": "Arbi (colocasia)",
                            "Chikoos(Sapota)": "Chikoo (sapota)", "Knool Khol": "Knol khol"}.items():
            self.assertEqual(by_label[label], name)
        for c in read_json(ROOT / "config/coverage.json")["crops"]:
            self.assertEqual(self.registry.commodities[c["id"]]["names"], c["names"])

    def test_each_public_source_has_dated_read_receipt(self):
        lines = (census.REGISTRY / "census/README.md").read_text().splitlines()
        urls = [line for line in lines if "](https://" in line]
        self.assertTrue(urls)
        for line in urls:
            self.assertRegex(line, r"2026-12-06.*HTTP 200")
            self.assertEqual(line.count("](https://"), 1)
        self.assertNotIn("dilrmpold/dashboard/state-list-dashboard", "\n".join(lines))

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
        baseline = frozen_registry()
        self.registry.validate_successor(baseline)
        bindings = [row for row in baseline._alias_log if row.get("kind") == "state"]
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
        expected = {(feed, label, state) for _, label, state in labels for feed in ("daily", "historical")}
        active = [row for row in read_json(census.REGISTRY / "aliases.json") if row.get("kind") == "state"]
        for day in census.DAYS:
            self.assertCountEqual(
                [(a["feed"], a["sourceTuple"][0], a["entityId"]) for a in active
                 if a["effectiveFrom"] <= day and (a["effectiveUntil"] is None or day < a["effectiveUntil"])],
                expected,
            )
            for feed, label, state in expected:
                self.assertEqual(self.registry.resolve_state(label, feed=feed, on=date.fromisoformat(day)).entity_id,
                                 state)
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
        self.assertEqual(Counter(r["status"] for r in self.labels), {COMPARABLE: 110, "excluded": 41, PENDING: 127})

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
        rules = census.review_rules(self.registry)
        by_label = defaultdict(list)
        by_state = defaultdict(list)
        for r in self.scopes:
            by_label[r["label"]].append(r)
            by_state[r["label"], r["state"]].append(r)

        for label, entries in by_label.items():
            for r in entries:
                if r["basis"] != COMPARABLE:
                    continue
                self.assertFalse(r["market_hold"])
                self.assertGreater(int(r["lot_rows"]), 0)
                reference = Decimal(r["reference"])
                self.assertGreaterEqual(reference, 100)
                if r["evidence_class"] == "national_price_policy":
                    self.assertEqual(int(r["policy_price"]), rules["policy_prices"][label])
                else:
                    self.assertEqual(r["evidence_class"], "replicated_breadth")
                    witnesses = r["breadth_states"].split("|")
                    self.assertEqual(len(witnesses), len(set(witnesses)))
                    self.assertGreaterEqual(len(witnesses), 3)
                    centers = []
                    for state in witnesses:
                        replicated = [p for p in by_state[label, state] if int(p["lot_markets"]) >= 2
                                      and not p["market_hold"]]
                        best = max(replicated, key=lambda p: (int(p["lot_markets"]), int(p["lot_rows"]), p["feed"]))
                        centers.append(Decimal(best["lot_median"]))
                    self.assertLessEqual(max(centers), 3 * min(centers))
                prices = ["lot_median"]
                if int(r["lot_rows"]) < 3 or int(r["lot_markets"]) < 2:
                    prices = ["lot_minimum", "lot_maximum"]
                references = [reference] + ([Decimal(r["policy_price"])] if r["policy_price"] else [])
                for field in prices:
                    price = Decimal(r[field])
                    self.assertGreaterEqual(price, 100)
                    for ref in references:
                        self.assertLessEqual(max(price, ref), 3 * min(price, ref))
                for other in by_state[label, r["state"]]:
                    if int(other["lot_markets"]) >= 2 and not other["market_hold"]:
                        a, b = Decimal(other["lot_median"]), Decimal(r["lot_median"])
                        self.assertLessEqual(max(a, b), 3 * min(a, b))

    def test_known_splits_and_rare_mass_crops(self):
        ranks = {r["label"]: i for i, r in enumerate(self.labels, 1)}
        for label, state in [("Groundnut pods(raw)", "ts"), ("Indian Colza(Sarson)", "hp")]:
            self.assertGreater(ranks[label], 150)
            self.assertTrue(self.registry.resolve_commodity(label, feed="historical", state_id=state,
                                                            on=date(2026, 12, 4)).comparable)
        for label, state in [("Ajwan", "mp"), ("Kulthi(Horse Gram)", "ka")]:
            self.assertGreater(ranks[label], 150)
            self.assertEqual(self.scope(label, "historical", state)["reason"], "insufficient_replicated_breadth")
        for label, state, reason in [
            ("Coconut", "ka", "count_or_weight_unresolved"), ("Onion Green", "rj", "market_unit_conflict: Jalore APMC"),
            ("Onion Green", "tn", "state_price_divergence"), ("Potato", "tn", "state_price_divergence"),
            ("Indian Beans(Seam)", "jk", "state_price_divergence"),
        ]:
            match = self.registry.resolve_commodity(label, feed="historical", state_id=state, on=date(2026, 12, 4))
            self.assertEqual((match.basis, match.review["reason"]), (PENDING, reason))
        for label, state in [("Onion Green", "mh"), ("Onion Green", "gj"), ("Potato", "mp"), ("Potato", "pb")]:
            self.assertTrue(self.registry.resolve_commodity(label, feed="historical", state_id=state,
                                                            on=date(2026, 12, 4)).comparable)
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
            values = list(map(Decimal, prices))
            sample = census.Sample(values, set(markets), Counter({"2026-11-29": len(prices)}))
            for i, value in enumerate(values):
                if value >= 100:
                    sample.screened.append(value)
                    sample.by_market[markets[i % len(markets)]].append(value)
            return sample
        states = {"A": sample(["123.01"] * 30, ["a", "b"]), "B": sample(["300.01", "300.02"], ["a", "b"]),
                  "C": sample(["1"] * 51, ["a"])}
        rows = list(census.measurements({("Test ", "historical", "007"): states}))
        self.assertEqual((rows[0]["label"], rows[0]["code"]), ("Test ", "007"))
        self.assertEqual((rows[0]["peer_states"], rows[0]["peer_rows"], rows[0]["peer_median"]),
                         (1, 2, Decimal("300.015")))
        self.assertEqual(rows[0]["national_median"], Decimal("123.01"))
        self.assertEqual(rows[2]["lot_rows"], 0)

    def test_conflicting_revisions_cannot_corroborate_units(self):
        row = dict(state="A", district="D", market="M", commodity="Grain", variety="Other", grade="FAQ",
                   arrival_date="29/11/2026", min_price=100, max_price=300, modal_price=200)
        separate = dict(row, variety="other")
        corrected = dict(row, modal_price=225)
        self.assertEqual(list(census.uncontested_lots([row, separate, corrected, row, separate])), [separate])

    def test_capture_decoding_exact_text_codes_dates_and_fingerprint(self):
        row = dict(Commodity="Test ", State="Original", District="D", Market="M", Arrival_Date="29/11/2026",
                   Variety="Other", Grade="FAQ", Min_Price=100, Max_Price=150,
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

    def test_only_screened_lots_contribute_to_market_votes(self):
        row = dict(state="A", district="D", market="One", commodity="Grain", variety="Other", grade="FAQ",
                   arrival_date="29/11/2026", min_price=100, modal_price=200, max_price=300)
        rows = [row, row, dict(row, district="E", modal_price=Decimal("200.0")),
                dict(row, market="Negative", min_price=-1), dict(row, market="Inverted", max_price=125),
                dict(row, market="Floor", min_price=0, modal_price=1), dict(row, market="Conflict"),
                dict(row, market="Conflict", modal_price=225), dict(row, market="Malformed", modal_price="bad")]
        with patch.object(census, "captures", return_value=[("daily", "2026-11-29", rows)]):
            scope, = census.measurements(census.observations())
        self.assertEqual((scope["rows"], scope["markets"], scope["lot_rows"], scope["lot_markets"]), (9, 7, 2, 2))
        self.assertEqual((scope["lot_minimum"], scope["lot_median"], scope["lot_maximum"]), (200, 200, 200))

    def test_scaled_partners_and_outliers_come_from_actual_triples(self):
        hits = sheet("market-conflicts.csv")
        self.assertEqual(len(hits), 194)
        for r in hits:
            triple = [Decimal(r[k]) for k in ("min_price", "modal_price", "max_price")]
            partners = json.loads(r["scaled_partners"])
            self.assertEqual(bool(partners), "power_of_ten_triple" in r["reason"])
            for _, state, district, market, *other in partners:
                self.assertNotEqual((state, district, market), (r["state"], r["district"], r["market"]))
                ratio = Decimal(other[1]) / triple[1]
                self.assertNotEqual(ratio, 1)
                self.assertEqual(ratio.normalize().as_tuple().digits, (1,))
                self.assertEqual([v * ratio for v in triple], list(map(Decimal, other)))
            if "over_tenfold" in r["reason"]:
                center = Decimal(r["state_median"])
                self.assertGreater(max(triple[1], center), 10 * min(triple[1], center))
            if r["action"] == "hold_scope":
                local = next(s for s in self.scopes if (s["state"], s["feed"], s["label"]) ==
                             (r["state"], r["feed"], r["label"]))
                self.assertNotEqual(local["basis"], COMPARABLE)
                self.assertIn(r["market"], local["market_hold"])


    def test_rule_recreates_every_decision_from_frozen_screened_measurements(self):
        rows = [r.copy() for r in self.scopes]
        for r in rows:
            for key in ("lot_rows", "lot_markets"):
                r[key] = int(r[key])
            for key in ("lot_minimum", "lot_median", "lot_maximum"):
                r[key] = Decimal(r[key]) if r[key] else None
            r["quarantined_market_signal"] = r["quarantined_market_signal"] == "True"
        for r, basis, reason, evidence in census.decisions(rows, census.review_rules(self.registry)):
            self.assertEqual((basis, reason, evidence), (r["basis"], r["reason"], r["evidence_class"]),
                             (r["label"], r["feed"], r["state"]))

    @unittest.skipUnless(all((ROOT / f).exists() for _, _, f, _ in census.INPUTS), "local audit captures required")
    def test_raw_audit_rebuilds_all_four_files_byte_for_byte(self):
        rows, conflicts = census.audit_measurements()
        for row, _, _, evidence in census.decisions(rows, census.review_rules(self.registry)):
            row["evidence_class"] = evidence
        files = census.reports(rows, self.registry)
        files["market-conflicts.csv"] = conflicts
        with tempfile.TemporaryDirectory() as temp:
            for name, records in files.items():
                target = Path(temp) / name
                census.write_csv(target, records)
                self.assertEqual(target.read_bytes(), (census.REGISTRY / "census" / name).read_bytes(), name)
