"""Offline publisher regressions and MP-45 shared wire-contract parity."""

from collections import Counter
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pipeline.archive import Archive
from pipeline.codec import ROOT, decode, encode, read_json, timestamp
from pipeline.collect import Capture, Probe
from pipeline.coverage import Registry
from pipeline.observations import replay_window
from pipeline.publish import publish_v2
from pipeline.v2.comparison import AttemptHealth, FeedCheck, build_bundle, write_bundle
from pipeline.v2.projection import PublishingConfig
from pipeline.v2.validation import BundleError, FILE_LIMITS, LATEST, HEALTH, validate_bundle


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


def source_receipt(archive, day, feed, rows, *, seed=False):
    seen = day + timedelta(days=feed == "historical")
    checked = datetime(seen.year, seen.month, seen.day, 10, tzinfo=ZONE)
    probe = Probe(feed, day, len(rows), timestamp(checked), None, "1", day)
    return archive.store_source(Capture(day, checked, checked, rows, 1, seed, probe)).receipt_sha256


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
        return decode(self.files[self.base + path])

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
        validate_bundle(self.files)
        for path, mutate in (
            ("quotes/mp/soybean.json", lambda shard: shard["rows"][0].__setitem__(6, len(shard["receipts"]))),
            ("history/mp/soybean/001.json", lambda shard: shard["lots"][0]["points"][0].__setitem__(0, 30)),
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
        self.assertFalse(self.shard("districts/mp-unanchored.json")["markets"])
        self.assertNotIn("mp-unanchored", {item["districtId"] for item in self.shard("geography/anchors.json")["districts"]})

    def test_gross_only_unit_coverage_and_unreported_state(self):
        self.assertEqual(len(self.shard("catalogue.json")["states"]), 36)
        self.assertEqual(self.shard("states/ld.json")["crops"], [])
        self.assertEqual(self.shard("health/ld.json")["reportingMarkets"], 0)
        index = self.shard("gross/mp/index.json")["crops"]
        crop = next(item for item in index if item["id"] == "tur")
        self.assertEqual(crop["parts"], [{"id": "001", "marketIds": ["mp-source-only"]}])
        part = self.shard("gross/mp/tur/001.json")
        item, = part["markets"]
        self.assertEqual((item["districtId"], item["reason"], item["channel"]), (None, "district_unknown", "wholesale"))
        row, = part["rows"]
        self.assertEqual((row[4], part["receipts"][row[6]]["date"]), (Decimal("6750.25"), "2026-11-29"))
        other = self.shard("gross/mp/mustard/001.json")
        self.assertEqual({item["id"]: item["channel"] for item in other["markets"]},
                         {"mp-retail": "other", "mp-unknown-anchor": "wholesale", "mp-unreviewed": None})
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
        self.assertEqual({item["variety"] for item in history["lots"]}, {"Yellow", "Age eight", "Other"})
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
                             {"quotes/mp/lentil-masur-whole.json", "quotes/up/wheat.json"})
            self.assertEqual({p.relative_to(release).as_posix() for p in release.glob("gross/*/*/*.json")},
                             {"gross/gj/bottle-gourd/001.json", "gross/gj/tomato/001.json",
                              "gross/kl/cucumbar-kheera/001.json"})
            self.assertFalse((release / "quotes/mp/wheat.json").exists())
            self.assertFalse((release / "gross/mp/wheat").exists())
            self.assertFalse((release / "history/mp/wheat").exists())
