"""Offline publisher regressions and MP-45 shared wire-contract parity."""

from collections import Counter
from copy import deepcopy
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import gzip
from hashlib import sha256
import os
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pipeline.archive import Archive
from pipeline.codec import ROOT, decode, digest, encode, parse_timestamp, read_json, timestamp
from pipeline.collect import Capture, Probe
from pipeline.coverage import Coverage, Registry
from pipeline.geography import estimated_road_km
from pipeline.observations import replay_window
from pipeline.publish import publish_v2
from pipeline.v2.comparison import AttemptHealth, FeedCheck, build_bundle, stable_health_for, write_bundle
from pipeline.v2.projection import PublishingConfig
from pipeline.v2.state_index import pack_state_index, unpack_state_index
from pipeline.v2.validation import BundleError, FILE_LIMITS, LATEST, HEALTH, gzip_bytes, measure, validate_bundle


FIXTURES = ROOT / "data/fixtures/v2"
WIRE = FIXTURES / "data/v2/r" / ("a" * 64)
THROUGH = date(2026, 12, 6)
ZONE = timezone.utc
FIRST = "2026-10-29"


def setUpModule():
    for name in ("socket", "create_connection", "getaddrinfo"):
        guard = patch.object(socket, name, side_effect=AssertionError("offline publisher test"))
        guard.start()
        unittest.addModuleCleanup(guard.stop)


def source_receipt(archive, day, feed, rows, *, seed=False, checked=None):
    if checked is None:
        seen = day + timedelta(days=feed == "historical")
        checked = datetime(seen.year, seen.month, seen.day, 10, tzinfo=ZONE)
    probe = Probe(feed, day, len(rows), timestamp(checked), None, "1", day)
    pages = (len(rows) + 999) // 1000
    return archive.store_source(Capture(day, checked, checked, rows, pages, seed, probe)).receipt_sha256


def fixture_registry(path):
    states = read_json(ROOT / "config/registry/states.json")
    state = next(state for state in states if state["id"] == "mp")
    assert state["names"]["en"] == "Madhya Pradesh"
    comparison = read_json(WIRE / "districts/mp-ujjain.json")
    districts, anchors, markets, endpoints, commodities, aliases, pilot_markets = [], {}, [], {}, [], [], []

    def bind(kind, key, source):
        for feed in ("daily", "historical"):
            aliases.append({"id": f"{kind}-{key}-{feed}", "kind": kind, "entityId": key, "feed": feed,
                            "sourceTuple": source, "effectiveFrom": FIRST, "effectiveUntil": None,
                            "decision": "identity", "evidence": "Synthetic publisher scenario"})
    bind("state", "mp", ["Madhya Pradesh"])
    bind("state", "pb", ["Punjab"])
    districts.append({"id": "pb-fixture", "stateId": "pb", "succession": None,
                      "names": {"en": "Punjab fixture", "hi": None}})
    bind("district", "pb-fixture", ["Punjab", "Punjab fixture"])
    # Co-located anchors in different states must never be linked.
    anchors["pb-fixture"] = {"stateId": "pb", "anchor": {
        "coordinates": comparison["anchor"], "precision": "district_anchor", "date": "2026-12-05"}}
    bind("market", "pb-fixture-mandi", ["Punjab", "Punjab fixture", "Punjab mandi"])
    markets.append({"id": "pb-fixture-mandi", "stateId": "pb", "displayDistrictId": "pb-fixture",
                    "names": {"en": "Punjab mandi", "hi": None}, "channel": "wholesale", "succession": None})
    for item in read_json(WIRE / "geography/anchors.json")["districts"]:
        key = item["districtId"]
        districts.append({"id": key, "stateId": "mp", "names": item["names"], "succession": None})
        bind("district", key, ["Madhya Pradesh", item["names"]["en"]])
        anchors[key] = {"stateId": "mp", "anchor": {"precision": "district_anchor",
                        "coordinates": item["anchor"], "date": "2026-12-05"}}
    districts.append({"id": "mp-unanchored", "stateId": "mp", "succession": None,
                      "names": {"en": "District without anchor", "hi": None}})
    anchors["mp-unanchored"] = {"stateId": "mp", "anchor": None, "wikidataCandidate": {"coordinates": [76, 23]}}
    bind("district", "mp-unanchored", ["Madhya Pradesh", "District without anchor"])

    for item in comparison["markets"] + read_json(WIRE / "districts/mp-rewa.json")["markets"]:
        key = item["id"]
        bind("market", key, item["sourceTuple"])
        market = {"id": key, "stateId": "mp", "displayDistrictId": item["displayDistrictId"],
                  "channel": "wholesale", "names": item["names"], "succession": None}
        if key == "mp-indore-main":
            market["fee"] = {"feePct": None, "feeAsOf": None, "feeSource": None}
        markets.append(market)
        point = list(anchors[item["displayDistrictId"]]["anchor"]["coordinates"])
        # The unquoted Ujjain market is the nearest candidate from Ujjain.
        point[0] += Decimal("0.01")
        endpoints[key] = {"anchor": {"coordinates": point, "precision": "locality", "date": "2026-12-05"}}
        pilot_markets.append({"id": key, "cropIds": item["cropIds"] if key == "mp-ujjain-nearest" else []})
    gross = read_json(WIRE / "gross/mp/tur/001.json")["markets"]
    extra = [
        {"id": "mp-fallback", "names": {"en": "Unmapped endpoint", "hi": None}, "channel": "wholesale",
         "districtId": "mp-dewas", "sourceTuple": ["Madhya Pradesh", "Dewas", "Unmapped endpoint"]},
        {"id": "mp-unknown-anchor", "names": {"en": "Unanchored APMC", "hi": None}, "channel": "wholesale",
         "districtId": "mp-unanchored", "sourceTuple": ["Madhya Pradesh", "District without anchor", "Unanchored APMC"]},
    ]
    for item in gross + extra:
        bind("market", item["id"], item["sourceTuple"])
        markets.append({"id": item["id"], "stateId": "mp", "displayDistrictId": item["districtId"],
                        "names": item["names"], "channel": item["channel"], "succession": None})
    for item in (read_json(WIRE / "states/mp.json")["crops"] + [
            {"id": "tur", "names": {"en": "Tur", "hi": "अरहर"}, "sourceLabel": "Tur", "category": "pulse"},
            {"id": "egg", "names": {"en": "Egg", "hi": "अंडा"}, "sourceLabel": "Egg", "category": "egg"},
            {"id": "pending", "names": {"en": "Pending crop", "hi": "लंबित"}, "sourceLabel": "Pending crop",
             "category": "cut flower"}]):
        basis = {"egg": ("excluded", "unit_unverified"),
                 "pending": ("pending_review", None)}.get(item["id"], ("INR_per_quintal_comparable", None))
        sources = []
        for feed in ("daily", "historical"):
            sources.append({"feed": feed, "label": item["sourceLabel"], "code": "1" if feed == "historical" else None,
                            "effectiveFrom": FIRST, "effectiveUntil": None,
                            "decisions": [{"stateIds": ["mp", "pb"] if item["id"] == "soybean" else ["mp"],
                                           "marketId": None, "basis": basis[0],
                                           "reason": basis[1], "evidence": "Synthetic unit review",
                                           "reviewDate": "2026-12-06"}]})
        commodities.append({"id": item["id"], "names": item["names"], "category": item["category"], "sources": sources})

    path.mkdir()
    for family, rows in (("states", states), ("districts", districts), ("markets", markets),
                         ("commodities", commodities), ("aliases", aliases)):
        (path / f"{family}.json").write_bytes(encode(rows))
    pilot = read_json(ROOT / "config/coverage.json")
    pilot["markets"] = pilot_markets
    return Registry(path), PublishingConfig(anchors, endpoints, aliases, pilot)


def fixture_window(path, registry):
    archive = Archive(path)
    inventory = {THROUGH - timedelta(days=age): [] for age in range(30)}
    for day, entries in read_json(FIXTURES / "publisher-scenarios.json").items():
        arrival = date.fromisoformat(day)
        records = [
            {"state": "Punjab" if district == "Punjab fixture" else "Madhya Pradesh",
             "district": district, "market": market, "commodity": crop,
             "variety": variety, "grade": "FAQ", "arrival_date": arrival.strftime("%d/%m/%Y"),
             "min_price": price, "modal_price": price, "max_price": price}
            for district, market, crop, variety, price in entries
        ]
        inventory[arrival] = [source_receipt(archive, arrival, "daily", records, seed=day == "2026-11-29")]
    historical_day = date(2026, 12, 5)
    historical = [
        {"State": "Madhya Pradesh", "District": "Dewas", "Market": "Dewas mandi",
         "Commodity": label, "Commodity_Code": code, "Arrival_Date": "05/12/2026", "Variety": "Local",
         "Grade": "FAQ", "Min_Price": 2200, "Modal_Price": 2300, "Max_Price": 2400}
        for label, code in (("Maize", 1), ("Sesame", 999))
    ]
    inventory[historical_day] = [source_receipt(archive, historical_day, "historical", historical)]
    return replay_window(archive, THROUGH, registry, execution_day=THROUGH, inventory=inventory)


def reverse_window(window):
    for day in window.days.values():
        for field in ("lots", "receipts", "roles", "withdrawn"):
            data = getattr(day, field)
            setattr(day, field, dict(reversed(list(data.items()))))
        for receipt in day.receipts.values():
            receipt.screen.lots = dict(reversed(list(receipt.screen.lots.items())))
    window.days = dict(reversed(list(window.days.items())))


class RealReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = Registry(ROOT / "config/registry")
        cls.config = PublishingConfig.load(ROOT, cls.registry)
        cls.audit = ROOT / "pipeline/.tmp/audit"

    def audit_input(self, name, checksum):
        path = self.audit / name
        if not path.is_file():
            self.skipTest(f"Optional full-volume input {name} is absent")
        raw = path.read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), checksum)
        return raw

    def replay(self, through, sources):
        with TemporaryDirectory() as directory:
            archive = Archive(Path(directory))
            inventory = {through - timedelta(days=age): [] for age in range(30)}
            for day, feed, data in sources:
                if feed == "seed":
                    clock = parse_timestamp(data["metadata"]["fetched_at"])
                    capture = Capture(day, clock, None, data["records"], data["metadata"]["request_count"], seed=True)
                    receipt = archive.store(capture, Coverage(ROOT)).receipt_sha256
                else:
                    rows = data["records"] if isinstance(data, dict) else data
                    receipt = source_receipt(archive, day, feed, rows)
                inventory[day].append(receipt)
            window = replay_window(archive, through, self.registry, execution_day=THROUGH, inventory=inventory)
            health = AttemptHealth(datetime.combine(through, datetime.min.time(), ZONE), "pending")
            return build_bundle(window, self.registry, self.config, health)

    def check_gross_replay(self, through, sources):
        pointer, files = self.replay(through, sources)
        path = pointer["basePath"] + "gross/tn/index.json"
        self.assertLessEqual(len(files[path]), 65_536, "Tamil Nadu gross index decoded byte gate")
        validate_bundle(files)

    def test_sunday_seed_gross_byte_gate(self):
        day = date(2026, 11, 29)
        self.check_gross_replay(day, [(day, "seed", read_json(ROOT / "data/snapshots/2026-11-29.json"))])

    def test_four_december_gross_byte_gate(self):
        day = date(2026, 12, 4)
        raw = self.audit_input("hist-2026-12-04.json", "f0d6d06badbe8deba86a580ebc6d48003148e1ccaeb8fbbe9612f33eeb2f202b")
        self.check_gross_replay(day, [(day, "historical", decode(raw))])

    def test_real_rolling_comparisons_fit_hindi_cold_gate(self):
        measured_shell = os.environ.get("V2_HINDI_COLD_SHELL_BYTES")
        if measured_shell is None:
            self.skipTest("Full cold acceptance needs measured Hindi shell and active-font bytes")
        shell_bytes = int(measured_shell)
        self.assertGreater(shell_bytes, 0)
        nov_29, dec_4 = date(2026, 11, 29), date(2026, 12, 4)
        older = self.audit_input("hist-2026-11-29.json", "755521bb2c90c772b486ab501e3a1eb8a7f84ce5ade23fd8bbe801cb533fca3d")
        friday = self.audit_input("hist-2026-12-04.json", "f0d6d06badbe8deba86a580ebc6d48003148e1ccaeb8fbbe9612f33eeb2f202b")
        latest = self.audit_input("daily-2026-12-06-1515ist.json.gz", "5506611c18ebaa6f88b40614f3a1d858c0623117bd5d24a333d6a53ffe8794cd")
        pointer, files = self.replay(THROUGH, [(nov_29, "historical", decode(older)),
                                               (dec_4, "historical", decode(friday)),
                                               (THROUGH, "daily", decode(gzip.decompress(latest)))])
        base = pointer["basePath"]
        report = measure(files)
        journeys = []
        for path, raw in files.items():
            if path.startswith(base + "districts/"):
                district = decode(raw)
                journeys.extend(report.first_comparison(base, district["stateId"], district["districtId"], crop["cropId"])
                                for crop in district["availability"] if crop["fresh"] + crop["carried"])
        self.assertTrue(journeys)
        peak = max(journeys, key=lambda journey: journey.sizes.gzip_bytes)
        self.assertLessEqual(shell_bytes + peak.sizes.gzip_bytes, 150_000,
                             f"{peak.state_id}/{peak.district_id}/{peak.crop_id} Hindi cold comparison")


class ComparisonPublisherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.root = Path(temporary.name)
        cls.registry, cls.config = fixture_registry(cls.root / "registry")
        cls.window = fixture_window(cls.root / "archive", cls.registry)
        cls.health = AttemptHealth(datetime(2026, 12, 6, 9, 45, tzinfo=ZONE), "late", (
            FeedCheck("historical", date(2026, 12, 5), datetime(2026, 12, 6, 1, 45, tzinfo=ZONE), "partial"),
        ), ("historical_late",))
        cls.pointer, cls.files = build_bundle(cls.window, cls.registry, cls.config, cls.health)
        cls.base = cls.pointer["basePath"]

    def shard(self, path):
        value = decode(self.files[self.base + path])
        if path.startswith("states/"):
            return unpack_state_index(value, roster_limit=FILE_LIMITS["states"][0])
        return value

    def test_district_shard_preserves_osm_anchor_provenance(self):
        district_id = "mp-ujjain"
        original = self.config.district_geo[district_id]
        reviewed = {**original, "anchor": {**original["anchor"], "source": "nominatim"}}
        config = replace(self.config, district_geo={**self.config.district_geo, district_id: reviewed})
        pointer, files = build_bundle(self.window, self.registry, config, self.health)
        validate_bundle(files)
        district = decode(files[f"{pointer['basePath']}districts/{district_id}.json"])
        self.assertEqual(district["anchorSource"], "nominatim")
        self.assertNotIn("anchorSource", self.shard(f"districts/{district_id}.json"))

    def test_alias_unit_admission_checks_every_applicable_reference(self):
        day = date(2026, 12, 5)
        for code, rename_code in ((1, 999), (999, 1), (1, 1)):
            with self.subTest(code=code, rename_code=rename_code):
                case = self.root / f"alias-unit-{code}-{rename_code}"
                case.mkdir()
                path = case / "registry"
                _, config = fixture_registry(path)
                alias = next(row for row in config.aliases if row["id"] == "market-mp-dewas-main-historical")
                rename = "Dewas renamed mandi"
                config.aliases.append({**alias, "id": alias["id"] + "-rename", "decision": "rename",
                                       "sourceTuple": [*alias["sourceTuple"][:2], rename]})
                (path / "aliases.json").write_bytes(encode(config.aliases))
                registry = Registry(path)
                archive = Archive(case / "archive")
                rows = [
                    {"State": "Madhya Pradesh", "District": "Dewas", "Market": market, "Commodity": "Maize",
                     "Commodity_Code": market_code, "Arrival_Date": "05/12/2026", "Variety": "Local",
                     "Grade": "FAQ", "Min_Price": 2200, "Modal_Price": 2300, "Max_Price": 2400}
                    for market, market_code in (("Dewas mandi", code), (rename, rename_code))
                ]
                source = source_receipt(archive, day, "historical", rows)
                inventory = {day - timedelta(days=age): [] for age in range(30)}
                inventory[day] = [source]
                window = replay_window(archive, day, registry, execution_day=THROUGH, inventory=inventory)
                decision, = window.days[day].lots.values()
                self.assertEqual(len(decision.applicable), 2)
                pointer, files = build_bundle(window, registry, config, self.health)
                base = pointer["basePath"]
                validate_bundle(files)
                comparable = code == rename_code == 1
                self.assertEqual(decode(files[base + "health/mp.json"])["exclusions"], [] if comparable else [
                    {"sourceLabel": "Maize", "reason": "commodity_code_unreviewed", "rows": 1}])
                self.assertEqual(base + "quotes/mp/maize.json" in files, comparable)
                self.assertEqual(base + "history/mp/maize/001.json" in files, comparable)

    def test_seed_examples_are_labelled_and_excluded_from_history(self):
        mixed = self.shard("history/mp/soybean/001.json")
        self.assertEqual({item["variety"] for item in mixed["lots"]}, {"Yellow", "Age eight"})
        quotes = self.shard("quotes/mp/soybean.json")
        flags = {row[1]: row[7] for row in quotes["rows"]}
        self.assertIn("seed_example_only", flags["Other"])
        self.assertNotIn("seed_example_only", flags["Yellow"])
        self.assertIn("seed_example_only", self.shard("gross/mp/tur/001.json")["rows"][0][7])

        archive = Archive(self.root / "seed-only-archive")
        day = date(2026, 11, 29)
        rows = [{"state": "Madhya Pradesh", "district": "Dewas", "market": "Dewas mandi", "commodity": "Soybean",
                 "variety": "Other", "grade": "FAQ", "arrival_date": "29/11/2026",
                 "min_price": 4000, "modal_price": 4000, "max_price": 4000}]
        source = source_receipt(archive, day, "daily", rows, seed=True)
        inventory = {day - timedelta(days=age): [] for age in range(30)}
        inventory[day] = [source]
        window = replay_window(archive, day, self.registry, execution_day=day, inventory=inventory)
        pointer, files = build_bundle(window, self.registry, self.config, self.health)
        validate_bundle(files)
        base = pointer["basePath"]
        self.assertEqual(decode(files[base + "quotes/mp/soybean.json"])["history"], [])
        self.assertFalse(any(path.startswith(base + "history/") for path in files))

    def test_carry_selects_by_dated_commodity_identity(self):
        path = self.root / "reassigned-registry"
        _, config = fixture_registry(path)
        commodities = read_json(path / "commodities.json")
        soybean = next(row for row in commodities if row["id"] == "soybean")
        daily = next(source for source in soybean["sources"] if source["feed"] == "daily")
        next_source = {**daily, "effectiveFrom": str(THROUGH)}
        daily["effectiveUntil"] = str(THROUGH)
        commodities.append({**soybean, "id": "soybean-reassigned", "sources": [next_source]})
        (path / "commodities.json").write_bytes(encode(commodities))
        registry = Registry(path)
        archive = Archive(self.root / "reassigned-archive")
        inventory = {THROUGH - timedelta(days=age): [] for age in range(30)}
        for day, modal in ((THROUGH - timedelta(days=1), 4100), (THROUGH, 4200)):
            rows = [{"state": "Madhya Pradesh", "district": "Dewas", "market": "Dewas mandi",
                     "commodity": "Soybean", "variety": "Yellow", "grade": "FAQ",
                     "arrival_date": day.strftime("%d/%m/%Y"),
                     "min_price": modal, "modal_price": modal, "max_price": modal}]
            inventory[day] = [source_receipt(archive, day, "daily", rows)]
        window = replay_window(archive, THROUGH, registry, execution_day=THROUGH, inventory=inventory)
        pointer, files = build_bundle(window, registry, config, self.health)
        base = pointer["basePath"]
        self.assertIn(base + "history/mp/soybean/001.json", files)
        for crop, modal, day in (("soybean", 4100, "2026-12-05"), ("soybean-reassigned", 4200, "2026-12-06")):
            with self.subTest(crop=crop):
                self.assertIn(base + f"quotes/mp/{crop}.json", files)
                quotes = decode(files[base + f"quotes/mp/{crop}.json"])
                row, = quotes["rows"]
                self.assertEqual((row[:5], quotes["receipts"][row[6]]["date"]),
                                 (["mp-dewas-main", "Yellow", "FAQ", modal, modal], day))
        validate_bundle(files)

    def test_invalid_surveyed_gates_are_dropped_before_staging(self):
        for index, (coordinates, verified_on, reason) in enumerate((
            ([181, 23], "2026-12-06", "surveyed_gate_invalid_coordinates"),
            ([76, "23"], "2026-12-06", "surveyed_gate_invalid_coordinates"),
            ([76, 23], "2026-02-30", "surveyed_gate_invalid_date"),
            ([76, 23], None, "surveyed_gate_invalid_date"),
        )):
            with self.subTest(reason=reason):
                config = deepcopy(self.config)
                config.market_geo["mp-dewas-main"]["gate"] = {"precision": "surveyed_gate",
                    "coordinates": coordinates, "date": verified_on, "source": "reviewed_override"}
                stage = self.root / f"invalid-gate-{index}"
                result = write_bundle(self.window, stage, self.registry, config, self.health)
                base = stage / result.manifest["basePath"]
                district = read_json(base / "districts/mp-dewas.json")
                market = next(item for item in district["markets"] if item["id"] == "mp-dewas-main")
                self.assertEqual((market["gate"], market["verifiedOn"], market["reviewReason"]), (None, None, reason))
                routes = {item["marketId"]: item for item in district["routes"]}
                self.assertEqual(routes["mp-dewas-main"]["destinationMethod"], "osm_town")
                self.assertIn("mp-indore-main", routes)
                self.assertEqual(read_json(base / "health/mp.json")["droppedGates"], 1)
                self.assertEqual(read_json(base / "health.json")["incidents"], [])

    def test_unanchored_district_keeps_its_verified_local_price(self):
        district = self.shard("districts/mp-unanchored.json")
        self.assertIsNone(district["anchor"])
        self.assertEqual(district["neighbourIds"], [])
        self.assertEqual([item["id"] for item in district["markets"]], ["mp-unknown-anchor"])
        self.assertEqual(district["availability"], [
            {"cropId": "mustard", "lastQuoteDate": "2026-12-06", "fresh": 1, "carried": 0, "comparableLots": 0}])
        route, = district["routes"]
        self.assertEqual((route["marketId"], route["oneWayKm"], route["method"], route["reason"]),
                         ("mp-unknown-anchor", None, "unknown", "origin_anchor_missing"))
        self.assertEqual(district["validatedRoutes"], [])
        self.assertNotIn("mp-unknown-anchor", {item["id"] for item in self.shard("districts/mp-dewas.json")["markets"]})
        quotes = self.shard("quotes/mp/mustard.json")
        row, = [row for row in quotes["rows"] if row[0] == "mp-unknown-anchor"]
        self.assertEqual((row[4], quotes["receipts"][row[6]]["date"]), (6600, "2026-12-06"))
        validate_bundle(self.files)

    def test_pending_market_transition_keeps_both_scopes(self):
        _, config = fixture_registry(self.root / "transition")
        for alias in config.aliases[:]:
            if alias["kind"] == "market" and alias["sourceTuple"][-1] == "Dewas mandi":
                alias["effectiveFrom"] = "2026-12-05"
                config.aliases.append({**alias, "id": alias["id"] + "-pending", "decision": "pending",
                                       "effectiveFrom": FIRST, "effectiveUntil": "2026-12-05"})
        (self.root / "transition/aliases.json").write_bytes(encode(config.aliases))
        registry = Registry(self.root / "transition")
        window = fixture_window(self.root / "transition-archive", registry)
        pointer, files = build_bundle(window, registry, config, self.health)
        base = pointer["basePath"]
        validate_bundle(files)
        gross = decode(files[base + "gross/mp/soybean/001.json"])
        pending, = gross["markets"]
        self.assertNotEqual(pending["id"], "mp-dewas-main")
        self.assertEqual((pending["channel"], pending["reason"]), (None, "channel_unverified"))
        row, = gross["rows"]
        self.assertEqual((row[0], row[4], gross["receipts"][row[6]]["date"]),
                         (pending["id"], Decimal("4000.25"), "2026-11-29"))
        quotes = decode(files[base + "quotes/mp/soybean.json"])
        self.assertIn("mp-dewas-main", {row[0] for row in quotes["rows"]})
        self.assertNotIn(pending["id"], {row[0] for row in quotes["rows"]})

    def test_unbound_market_cannot_take_a_dated_registered_source_id(self):
        path = self.root / "source-id"
        _, config = fixture_registry(path)
        registered = "mp-source-" + digest(("Madhya Pradesh", "Dewas", "Dewas mandi"))[:24]
        for alias in config.aliases:
            if alias["entityId"] == "mp-dewas-main":
                alias.update(entityId=registered, effectiveFrom="2026-12-05")
        (path / "aliases.json").write_bytes(encode(config.aliases))
        markets = read_json(path / "markets.json")
        next(market for market in markets if market["id"] == "mp-dewas-main")["id"] = registered
        (path / "markets.json").write_bytes(encode(markets))
        registry = Registry(path)
        window = fixture_window(self.root / "source-id-archive", registry)
        pointer, files = build_bundle(window, registry, config, self.health)
        base = pointer["basePath"]
        gross = decode(files[base + "gross/mp/soybean/001.json"])
        self.assertNotEqual(gross["rows"][0][0], registered)
        self.assertIn(registered, {row[0] for row in decode(files[base + "quotes/mp/soybean.json"])["rows"]})

    def test_surveyed_gate_fills_market_and_routes(self):
        config = deepcopy(self.config)
        geo = config.market_geo["mp-dewas-main"]
        # The surveyed gate takes precedence over the existing locality anchor.
        geo["gate"] = {"precision": "surveyed_gate", "coordinates": [76, 23],
                       "date": "2026-12-06", "source": "reviewed_override"}
        pointer, files = build_bundle(self.window, self.registry, config, self.health)
        district = decode(files[pointer["basePath"] + "districts/mp-dewas.json"])
        market = next(item for item in district["markets"] if item["id"] == "mp-dewas-main")
        route = next(item for item in district["routes"] if item["marketId"] == market["id"])
        self.assertEqual((market["gate"], market["verifiedOn"]), ([76, 23], "2026-12-06"))
        self.assertEqual((route["destinationMethod"], route["asOf"]), ("field_verified", "2026-12-06"))
        self.assertEqual(route["oneWayKm"], estimated_road_km(district["anchor"], market["gate"]))
        validate_bundle(files)

    def test_attempt_only_keeps_every_immutable_byte(self):
        failed = replace(self.health, status="failed")
        pointer, files = build_bundle(self.window, self.registry, self.config, failed)
        self.assertEqual(pointer["releaseId"], self.pointer["releaseId"])
        self.assertEqual({path: body for path, body in files.items() if path != HEALTH},
                         {path: body for path, body in self.files.items() if path != HEALTH})
        stable = decode(files[HEALTH])
        self.assertEqual(stable["dueSlot"]["status"], "failed")
        self.assertEqual(stable["lastComplete"]["releaseId"], self.pointer["releaseId"])
        self.assertEqual(stable, stable_health_for(self.pointer, self.shard("health.json"), failed))
        with self.assertRaisesRegex(ValueError, "does not match"):
            stable_health_for({**self.pointer, "releaseId": "f" * 64}, self.shard("health.json"), failed)
        validate_bundle(files)

    def test_earlier_correction_keeps_expected_final_feed_check(self):
        archive = Archive(self.root / "correction-archive")
        earlier, final = date(2026, 12, 4), date(2026, 12, 5)

        def row(day):
            return {"State": "Madhya Pradesh", "District": "Dewas", "Market": "Dewas mandi",
                    "Commodity": "Maize", "Commodity_Code": 1, "Arrival_Date": day.strftime("%d/%m/%Y"),
                    "Variety": "Local", "Grade": "FAQ", "Min_Price": 2200, "Modal_Price": 2300, "Max_Price": 2400}

        inventory = {final - timedelta(days=age): [] for age in range(30)}
        inventory[earlier] = [source_receipt(archive, earlier, "historical", [row(earlier)],
                                            checked=datetime(2026, 12, 6, 11, tzinfo=ZONE))]
        inventory[final] = [source_receipt(archive, final, "historical", [row(final)])]
        window = replay_window(archive, final, self.registry, execution_day=THROUGH, inventory=inventory)
        _, files = build_bundle(window, self.registry, self.config, replace(self.health, feeds=()))
        self.assertEqual([(item["source"], item["targetDate"], item["status"]) for item in decode(files[HEALTH])["feeds"]],
                         [("historical", "2026-12-04", "ok"), ("historical", "2026-12-05", "ok")])

    def test_route_credits_the_endpoint_source(self):
        config = deepcopy(self.config)
        config.market_geo["mp-dewas-main"]["anchor"]["source"] = "wikidata"
        pointer, files = build_bundle(self.window, self.registry, config, self.health)
        district = decode(files[pointer["basePath"] + "districts/mp-ujjain.json"])
        route = next(item for item in district["routes"] if item["marketId"] == "mp-dewas-main")
        self.assertEqual(route["destinationMethod"], "osm_town")
        self.assertIn("Wikidata", route["source"])
        self.assertNotIn("OpenStreetMap", route["source"])

    def test_shape_against_shared_wire_fixtures_and_bounds(self):
        comparisons = {
            "manifest.json": "manifest.json", "catalogue.json": "catalogue.json",
            "states/mp.json": "states/mp.json", "states/ld.json": "states/ld.json",
            "districts/mp-ujjain.json": "districts/mp-ujjain.json",
            "quotes/mp/soybean.json": "quotes/mp/soybean.json",
            "history/mp/wheat/index.json": "history/mp/wheat/index.json",
            "history/mp/wheat/001.json": "history/mp/wheat/001.json",
            "history/mp/soybean/001.json": "history/mp/soybean/001.json",
            "gross/mp/index.json": "gross/mp/index.json",
            "gross/mp/tur/001.json": "gross/mp/tur/001.json",
            "geography/anchors.json": "geography/anchors.json",
            "health.json": "health.json", "health/mp.json": "health/mp.json", "health/ld.json": "health/ld.json",
        }

        def compare_shape(actual, exemplar, path):
            if isinstance(exemplar, dict):
                self.assertIsInstance(actual, dict, path)
                self.assertEqual(actual.keys(), exemplar.keys(), path)
                for key in exemplar:
                    compare_shape(actual[key], exemplar[key], f"{path}.{key}")
            elif isinstance(exemplar, list):
                self.assertIsInstance(actual, list, path)
                if exemplar and not isinstance(exemplar[0], (list, dict)) and path.endswith(
                        ("sourceTuple", "anchor", "[]", "points[]")):
                    self.assertEqual(len(actual), len(exemplar), path)
                if exemplar and isinstance(exemplar[0], dict):
                    for item in actual:
                        compare_shape(item, exemplar[0], path + "[]")
                if exemplar and isinstance(exemplar[0], list):
                    for item in actual:
                        self.assertEqual(len(item), len(exemplar[0]), path)
                        for index, value in enumerate(item):
                            compare_shape(value, exemplar[0][index], f"{path}[{index}]")
            elif actual is not None and exemplar is not None:
                expected = (int, Decimal) if type(exemplar) in (int, Decimal) else type(exemplar)
                self.assertIsInstance(actual, expected, path)

        for file, golden in comparisons.items():
            with self.subTest(file=file):
                compare_shape(self.shard(file), read_json(WIRE / golden), file)
        compare_shape(decode(self.files[LATEST]), read_json(FIXTURES / LATEST), LATEST)
        compare_shape(decode(self.files[HEALTH]), read_json(FIXTURES / HEALTH), HEALTH)
        expanded = read_json(WIRE / "states/mp.json")
        expanded["marketIds"].sort()
        packed = read_json(FIXTURES / "state-index-mp-packed.json")
        self.assertEqual({**expanded, **pack_state_index(expanded["districts"], expanded["marketIds"], expanded["crops"])},
                         packed)
        self.assertEqual(unpack_state_index(packed, roster_limit=FILE_LIMITS["states"][0]), expanded)
        self.assertLess(gzip_bytes(encode(packed)), gzip_bytes(encode(expanded)))
        validate_bundle(self.files)
        for path, mutate in (
            ("quotes/mp/soybean.json", lambda shard: shard["rows"][0].__setitem__(6, len(shard["receipts"]))),
            ("history/mp/soybean/001.json", lambda shard: shard["lots"][0]["points"][0].__setitem__(0, 30)),
            ("gross/mp/index.json", lambda shard: shard["crops"][0]["parts"][0]["marketRefs"].__setitem__(0, -1)),
        ):
            with self.subTest(bounds=path):
                invalid = dict(self.files)
                document = self.shard(path)
                mutate(document)
                invalid[self.base + path] = encode(document)
                with self.assertRaisesRegex(BundleError, "reference"):
                    validate_bundle(invalid)

    def test_two_neighbours_restore_nearest_and_exclude_far_market(self):
        district = self.shard("districts/mp-ujjain.json")
        self.assertEqual(district["neighbourIds"], ["mp-dewas", "mp-indore"])
        for neighbour in district["neighbourIds"]:
            self.assertIn("mp-ujjain", self.shard(f"districts/{neighbour}.json")["neighbourIds"])
        soybean = {item["id"] for item in district["markets"] if "soybean" in item["cropIds"]}
        available = next(item for item in district["availability"] if item["cropId"] == "soybean")
        self.assertEqual(available, {"cropId": "soybean", "lastQuoteDate": "2026-12-06",
                                     "fresh": 2, "carried": 1, "comparableLots": 1})
        rows = self.shard("quotes/mp/soybean.json")["rows"]
        self.assertIn("mp-rewa-main", {row[0] for row in rows})
        self.assertNotIn("mp-rewa-main", soybean)
        self.assertNotIn("pb-fixture-mandi", {row[0] for row in rows} | soybean)
        self.assertEqual(self.shard("quotes/pb/soybean.json")["rows"][0][0], "pb-fixture-mandi")
        nearest = min((route for route in district["routes"] if route["marketId"] in soybean),
                      key=lambda route: (route["oneWayKm"], route["marketId"]))
        self.assertEqual(nearest["marketId"], "mp-ujjain-nearest")
        self.assertNotIn("mp-ujjain-nearest", {row[0] for row in rows})
        self.assertIsNone(next(item["feePct"] for item in district["markets"] if item["id"] == "mp-indore-main"))

    def test_unknown_distance_and_unanchored_district(self):
        unknown = next(item for item in self.shard("districts/mp-dewas.json")["routes"] if item["marketId"] == "mp-fallback")
        self.assertEqual((unknown["method"], unknown["oneWayKm"], unknown["reason"]),
                         ("unknown", None, "district_fallback_too_close_to_origin"))
        route = next(item for item in self.shard("districts/mp-ujjain.json")["routes"] if item["marketId"] == "mp-fallback")
        self.assertEqual(route["destinationMethod"], "district_fallback")
        self.assertEqual(self.shard("districts/mp-unanchored.json")["neighbourIds"], [])
        self.assertEqual([item["id"] for item in self.shard("districts/mp-unanchored.json")["markets"]],
                         ["mp-unknown-anchor"])
        self.assertNotIn("mp-unanchored", {item["districtId"] for item in self.shard("geography/anchors.json")["districts"]})

    def test_gross_only_unit_coverage_and_unreported_state(self):
        self.assertEqual(len(self.shard("catalogue.json")["states"]), 36)
        self.assertEqual(self.shard("states/ld.json")["crops"], [])
        self.assertEqual(self.shard("health/ld.json")["reportingMarkets"], 0)
        index = self.shard("gross/mp/index.json")
        crop = next(item for item in index["crops"] if item["id"] == "tur")
        self.assertEqual([{"id": part["id"], "marketIds": [index["marketIds"][ref] for ref in part["marketRefs"]]}
                          for part in crop["parts"]], [{"id": "001", "marketIds": ["mp-source-only"]}])
        part = self.shard("gross/mp/tur/001.json")
        item, = part["markets"]
        self.assertEqual((item["districtId"], item["reason"], item["channel"]), (None, "district_unknown", "wholesale"))
        row, = part["rows"]
        self.assertEqual((row[4], part["receipts"][row[6]]["date"]), (Decimal("6750.25"), "2026-11-29"))
        other = self.shard("gross/mp/mustard/001.json")
        self.assertEqual({item["id"]: item["channel"] for item in other["markets"]},
                         {"mp-retail": "other", "mp-unreviewed": None})
        local, = self.shard("districts/mp-unanchored.json")["markets"]
        self.assertEqual((local["id"], local["channel"]), ("mp-unknown-anchor", "wholesale"))
        self.assertNotIn(self.base + "quotes/mp/tur.json", self.files)
        self.assertNotIn("tur", {item["cropId"] for item in self.shard("districts/mp-ujjain.json")["availability"]})
        exclusions = self.shard("health/mp.json")["exclusions"]
        self.assertEqual({(item["sourceLabel"], item["reason"]): item["rows"] for item in exclusions},
                         {("Egg", "unit_unverified"): 1, ("Pending crop", "unit_pending_review"): 1,
                          ("Sesame", "commodity_code_unreviewed"): 1})
        self.assertFalse(any("/egg/" in key or "/pending/" in key or key.endswith(("/egg.json", "/pending.json"))
                             for key in self.files))
        self.assertEqual(self.shard("health/mp.json")["reportingMarkets"], 8)

    def test_seed_carry_age_seven_age_eight_and_older_context(self):
        quotes = self.shard("quotes/mp/soybean.json")
        by_variety = {item[1]: item for item in quotes["rows"]}
        age_seven = by_variety["Other"]
        receipt = quotes["receipts"][age_seven[6]]
        self.assertEqual((receipt["source"], receipt["date"], age_seven[4]), ("daily", "2026-11-29", Decimal("4000.25")))
        self.assertNotIn("Age eight", by_variety)
        self.assertNotIn("Blocked lot", by_variety)
        history = self.shard("history/mp/soybean/001.json")
        self.assertEqual({item["variety"] for item in history["lots"]}, {"Yellow", "Age eight"})
        self.assertIn("seed_example_only", age_seven[7])
        availability = {item["cropId"]: item for item in self.shard("districts/mp-dewas.json")["availability"]}
        self.assertEqual(availability["barley"]["lastQuoteDate"], "2026-10-30")
        self.assertEqual(availability["wheat"]["lastQuoteDate"], "2026-11-22")
        self.assertEqual(decode(self.files[HEALTH])["dueSlot"]["status"], "late")
        final = next(day for day in self.pointer["days"] if day["date"] == "2026-12-05")
        history = self.shard("quotes/mp/maize.json")
        receipt = history["receipts"][history["rows"][0][6]]
        self.assertEqual((final["dayStatus"], receipt["source"], receipt["date"], receipt["id"]),
                         ("final", "historical", "2026-12-05", final["historicalReceiptId"]))

    def test_advertised_wrong_reference_and_one_byte_overrun_fail(self):
        bad = dict(self.files)
        path = "quotes/mp/soybean.json"
        quote = self.shard(path)
        quote["history"][0][2] = "999"
        bad[self.base + path] = encode(quote)
        with self.assertRaisesRegex(BundleError, r"history/mp/soybean/999.json: advertised file missing"):
            validate_bundle(bad)
        max_raw, _ = FILE_LIMITS["catalogue.json"]
        path = self.base + "catalogue.json"
        bad = dict(self.files)
        bad[path] += b" " * (max_raw - len(bad[path]))
        validate_bundle(bad)
        bad[path] += b" "
        with self.assertRaisesRegex(BundleError, "24577 raw.*24576 raw"):
            validate_bundle(bad)
        blocked_stage = self.root / "over-budget"
        with patch.dict(FILE_LIMITS, {"catalogue.json": (len(self.files[path]) - 1, None)}):
            with self.assertRaisesRegex(BundleError, "family: files / raw bytes / gzip bytes"):
                write_bundle(self.window, blocked_stage, self.registry, self.config, self.health)
        self.assertFalse(blocked_stage.exists())

    def test_reversed_input_same_bytes_and_every_path_written_once(self):
        window = deepcopy(self.window)
        reverse_window(window)
        _, reversed_files = build_bundle(window, self.registry, self.config, self.health)
        self.assertEqual(reversed_files, self.files)
        stage = self.root / "shadow"
        calls = Counter()
        write = Path.write_bytes

        def track(path, data):
            calls[path] += 1
            return write(path, data)

        with patch.object(Path, "write_bytes", track):
            candidate = write_bundle(window, stage, self.registry, self.config, self.health)
        self.assertEqual(set(calls.values()), {1})
        self.assertEqual(len(calls), len(self.files))
        self.assertEqual(candidate.manifest, self.pointer)
        self.assertEqual({path.relative_to(stage).as_posix(): path.read_bytes() for path in stage.rglob("*.json")},
                         self.files)
        self.assertFalse((stage / "data/v1").exists())
        with self.assertRaises(FileExistsError):
            write_bundle(window, stage, self.registry, self.config, self.health)

    def test_four_december_occupancy_slice(self):
        day = date(2026, 12, 4)
        registry = Registry(ROOT / "config/registry")
        inventory = {day - timedelta(days=age): [] for age in range(30)}
        source = read_json(ROOT / "data/fixtures/transport-historical-2026-12-04.json")
        with TemporaryDirectory() as directory:
            archive = Archive(Path(directory) / "archive")
            inventory[day] = [source_receipt(archive, day, "historical", source)]
            window = replay_window(archive, day, registry, execution_day=day + timedelta(days=1), inventory=inventory)
            self.assertEqual(len(window.days[day].lots), 12)
            self.assertEqual(window.days[day].counts["blockedLots"], 1)
            stage = Path(directory) / "shadow"
            result = publish_v2(window, stage, registry, health=self.health)
            self.assertEqual(result.manifest["days"][0]["dayStatus"], "final")
            release = stage / result.manifest["basePath"]
            self.assertEqual({p.relative_to(release).as_posix() for p in release.glob("quotes/*/*.json")},
                             {"quotes/gj/bottle-gourd.json", "quotes/gj/tomato.json",
                              "quotes/mp/lentil-masur-whole.json", "quotes/up/wheat.json"})
            self.assertEqual({p.relative_to(release).as_posix() for p in release.glob("gross/*/*/*.json")},
                             {"gross/kl/cucumbar-kheera/001.json"})
            self.assertFalse((release / "quotes/mp/wheat.json").exists())
            self.assertFalse((release / "gross/mp/wheat").exists())
            self.assertFalse((release / "history/mp/wheat").exists())
