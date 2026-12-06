"""Offline history fixtures and the MP-45 shared wire goldens."""

from base64 import b64encode
from collections import Counter
from dataclasses import replace
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
import gzip
from pathlib import Path
import random
import socket
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pipeline.archive import Archive
from pipeline.codec import ROOT, decode, encode, parse_timestamp, read_json, timestamp
from pipeline.collect import LIMIT, Capture, Probe, SOURCES
from pipeline.coverage import Coverage, Registry
from pipeline.observations import Decision, MergedDay, MergedWindow, Reference, replay_window
from pipeline.v2.history import (
    MAX_GZIP_BYTES, MAX_PART_RAW_BYTES, TARGET_GZIP_BYTES, HistoryMarket, HistorySizeError,
    expand_part, pack_history, size_report,
)

THROUGH = date(2026, 12, 6)
FIRST = THROUGH - timedelta(days=29)
DAYS = tuple(FIRST + timedelta(days=offset) for offset in range(30))
FETCHED = "2026-12-06T20:00:00Z"
RELEASE = "a" * 64
WIRE = ROOT / "data/fixtures/v2/data/v2/r" / RELEASE
AUDIT = ROOT / "pipeline/tests/fixtures/mp36-audit-slice.json"
FULL_AUDIT = {
    (date(2026, 11, 29), "seed"): ROOT / "data/snapshots/2026-11-29.json",
    (date(2026, 11, 29), "historical"): ROOT / "pipeline/.tmp/audit/hist-2026-11-29.json",
    (date(2026, 12, 4), "historical"): ROOT / "pipeline/.tmp/audit/hist-2026-12-04.json",
    (THROUGH, "daily"): ROOT / "pipeline/.tmp/audit/daily-2026-12-06-1515ist.json.gz",
}


def setUpModule():
    for name in ("socket", "create_connection", "getaddrinfo"):
        guard = patch.object(socket, name, side_effect=AssertionError("offline history test"))
        guard.start()
        unittest.addModuleCleanup(guard.stop)


def decision(day, state, crop, market, variety, grade, prices, *, receipt=None, captured=None, source="daily"):
    lot = ((market,), crop, variety, grade)
    receipt = receipt or sha256(str(day).encode()).hexdigest()
    key = (state, "District", market, crop, variety, grade)
    ref = Reference(receipt, key)
    return Decision(lot, source, ref, day, captured or f"{day}T10:00:00Z", tuple(prices), (), (ref,), (), False)


def project(item):
    state, _, market, crop, _, _ = item.winner.key
    return HistoryMarket(state, crop, market)


def synthetic_window(items, final_days=None):
    days = {}
    for item in items:
        day = item.quote_date
        if day not in days:
            historical, finalized_at = (final_days or {}).get(day, (None, None))
            days[day] = MergedDay(day, "fixture-registry", "final" if historical else "so_far",
                                  historical, finalized_at, {}, {}, {}, {}, set(), {})
        days[day].lots[item.lot] = item
    return MergedWindow(THROUGH, days, {}, {}, "fixture-registry")


def pack(window, projection=project, fetched_at=FETCHED):
    return pack_history(window, release_id=RELEASE, fetched_at=fetched_at, project=projection)


def wire_fixture():
    # Independently specified projections from the same synthetic release as the web goldens.
    items = [
        decision(DAYS[28], "mp", "soybean", "mp-dewas-main", "Other", "FAQ", (3970, Decimal("4000.25"), 4088),
                 receipt="c" * 64, captured="2026-12-05T13:00:00Z"),
        decision(DAYS[28], "mp", "soybean", "mp-dewas-main", "Yellow", "FAQ", (4000, Decimal("4100.25"), 4199),
                 receipt="b" * 64, captured="2026-12-06T00:47:00Z", source="historical"),
        decision(THROUGH, "mp", "soybean", "mp-dewas-main", "Yellow", "FAQ",
                 tuple(map(Decimal, ("4130.25", "4200.5", "4288.75"))),
                 receipt="d" * 64, captured="2026-12-06T09:45:00Z"),
        decision(THROUGH, "mp", "soybean", "mp-indore-main", "Yellow", "FAQ", (4180, Decimal("4250.25"), 4400),
                 receipt="d" * 64, captured="2026-12-06T09:45:00Z"),
        decision(DAYS[15], "mp", "wheat", "mp-dewas-main", "Local", "FAQ", (2300, Decimal("2350.25"), 2390),
                 receipt="e" * 64, captured="2026-11-22T13:00:00Z"),
    ]
    return pack(synthetic_window(items, {DAYS[28]: ("b" * 64, "2026-12-06T00:50:00Z")}),
                fetched_at="2026-12-06T09:46:00Z")


def capacity_fixture():
    reporting_pairs = [(state, (state * 9 + column) % 254) for column in range(51) for state in range(29)]
    random_values = random.Random(43)
    for offset, day in enumerate(DAYS):
        for row in range(21_970):
            if row < 2_200:
                state, crop = 0, 0
                market = f"market-00-hot-{row // 5:04d}"
                variety = f"Lot {row % 5}"
            else:
                state, crop = reporting_pairs[(row - 2_200) % len(reporting_pairs)]
                market = f"market-{state:02d}-{(row - 2_200) // len(reporting_pairs):03d}"
                variety = f"Lot {offset:02d}" if row % 7 == 0 else "Local"
            min_price = random_values.randint(10_000, 90_000)
            prices = min_price, min_price + random_values.randint(1, 1000), min_price + 1000
            yield decision(day, f"state-{state:02d}", f"crop-{crop:03d}", market, variety, "FAQ", prices)


def oversized_market_fixture():
    generator = random.Random(43)
    items = []
    for lot in range(140):
        for day in DAYS:
            low = generator.randint(100_000_000, 200_000_000)
            modal = generator.randint(300_000_000, 400_000_000)
            high = generator.randint(500_000_000, 600_000_000)
            items.append(decision(day, "mp", "wheat", "market-2", f"Variety {lot:03d}", "FAQ", (low, modal, high)))
    for market in ("market-1", "market-3", "market-4"):
        items.append(decision(THROUGH, "mp", "wheat", market, "Local", "FAQ", (1200, 1250, 1300)))
    return items


def store(archive, day, source, rows, *, hour=10):
    updated_day = day + timedelta(days=(source == "historical"))
    update = datetime.combine(updated_day, time(hour), timezone.utc)
    fetched = update + timedelta(minutes=1)
    probe = Probe(source, day, len(rows), timestamp(update), None, "1", day)
    pages = (len(rows) + LIMIT - 1) // LIMIT
    return archive.store_source(Capture(day, fetched, update, rows, pages, False, probe)).receipt_sha256


def small_audit_projection(item, coverage):
    source = item.winner.key[:3]
    pair = coverage.pair(source[0], item.lot[1])
    if pair is not None:
        market = coverage.market(source, pair[0])
        if pair[1] in coverage.serving_crops(pair[0], market["id"], {pair[1]}):
            return HistoryMarket(*pair, market["id"])
    return None


def small_audit_history(audit):
    """Retain the committed small audit's replay reconciliation."""
    registry = Registry(ROOT / "config/registry")
    coverage = Coverage(ROOT)
    promoted = max(audit)
    through = date.fromisoformat(promoted)
    inventory = {through - timedelta(days=age): () for age in range(30)}
    with TemporaryDirectory() as directory:
        archive = Archive(Path(directory))
        for day_text, feeds in audit.items():
            day = date.fromisoformat(day_text)
            inventory[day] = [store(archive, day, source, rows) for source, rows in feeds.items()]
        window = replay_window(archive, through, registry, execution_day=through + timedelta(days=1),
                               inventory=inventory)
        merged = {
            str(day): sum(item.prices is not None for item in merged.lots.values())
            for day, merged in window.days.items() if merged.status is not None
        }
        return pack(window, lambda item: small_audit_projection(item, coverage)), merged


class HistoryTests(unittest.TestCase):
    def assert_partition(self, result, expected):
        observed = {}
        for path, raw in result.parts.items():
            _, state, crop, filename = path.split("/")
            part_id = filename.removesuffix(".json")
            self.assertLessEqual(len(gzip.compress(raw, compresslevel=6, mtime=0)), MAX_GZIP_BYTES)
            for (market, variety, grade), days in expand_part(raw, THROUGH).items():
                key = state, crop, market, variety, grade
                self.assertNotIn(key, observed)
                observed[key] = days
                refs = [ref[2] for ref in result.indexes[state, crop]
                        if ref[0] <= market <= ref[1] and ref[3] in (None, (variety, grade))]
                self.assertEqual(refs, [part_id])
        self.assertEqual(observed, expected)

    def test_matches_shared_wire_fixtures(self):
        result = wire_fixture()
        files = {**result.parts, "history/mp/wheat/index.json": result.directory("mp", "wheat")}
        for path, raw in files.items():
            self.assertEqual(raw, encode(read_json(WIRE / path)), path)
        self.assertEqual(decode(encode(result.indexes["mp", "soybean"])),
                         read_json(WIRE / "quotes/mp/soybean.json")["history"])

    def test_sparse_dense_last_day_and_reversed_order(self):
        templates = [
            ("mp", "wheat", "market-1", "देसी", (0, 12, 29)),
            ("mp", "wheat", "market-1", "Other", range(30)),
            ("mp", "wheat", "market-3", "Other", (29,)),
            ("mp", "soybean", "market-1", "Other", (1, 20)),
            ("up", "wheat", "market-2", "Other", (22,)),
        ]
        items = []
        expected = {}
        for state, crop, market, variety, offsets in templates:
            days = dict.fromkeys(DAYS)
            for offset in offsets:
                prices = (Decimal("1234.12345678901234567890"), Decimal("1400.50"), 1600 + offset)
                days[DAYS[offset]] = prices
                items.append(decision(DAYS[offset], state, crop, market, variety, "FAQ", prices))
            expected[state, crop, market, variety, "FAQ"] = days
        result = pack(synthetic_window(items))
        self.assert_partition(result, expected)
        self.assertEqual(result, pack(synthetic_window(reversed(items))))
        raw = result.parts["history/mp/wheat/001.json"]
        self.assertIn(b"1234.12345678901234567890,1400.50", raw)
        self.assertIn("देसी".encode(), raw)
        self.assertEqual(result.indexes["mp", "wheat"], (("market-1", "market-3", "001", None),))
        with self.assertRaises(KeyError):
            result.directory("up", "soybean")

    def test_replayed_correction_replaces_only_its_date_and_carry_stays_null(self):
        old = DAYS[27]
        registry = Registry(ROOT / "config/registry")

        def rows(day, source, variety, price):
            logical = dict(state="Madhya Pradesh", district="Maihar", market="Maihar APMC", commodity="Wheat",
                           variety=variety, grade="FAQ", arrival_date=day.strftime("%d/%m/%Y"),
                           min_price=1000, modal_price=price, max_price=1700)
            return [{field: logical.get(name) for name, field in SOURCES[source].fields}]

        with TemporaryDirectory() as directory:
            archive = Archive(Path(directory))
            inventory = dict.fromkeys(DAYS, ())
            previous = store(archive, old, "daily", rows(old, "daily", "Local", "1250.50"))
            inventory[old] = (previous,)
            inventory[THROUGH] = (store(archive, THROUGH, "daily", rows(THROUGH, "daily", "Other", "1400.75")),)

            def replay():
                return replay_window(archive, THROUGH, registry, execution_day=THROUGH, inventory=inventory)

            projection = lambda _: HistoryMarket("mp", "wheat", "maihar")
            initial = pack(replay(), projection)
            corrected = store(archive, old, "historical", rows(old, "historical", "Local", "1300.25"))
            inventory[old] = (previous, corrected)
            window = replay()
            self.assertTrue(any(quote.carried for quote in window.current().values()))
            result = pack(window, projection)

        path = "history/mp/wheat/001.json"
        before = expand_part(initial.parts[path], THROUGH)
        after = expand_part(result.parts[path], THROUGH)
        lot = "maihar", "Local", "FAQ"
        self.assertEqual(before[lot][old], (1000, Decimal("1250.50"), 1700))
        before[lot][old] = (1000, Decimal("1300.25"), 1700)
        self.assertEqual(after, before)
        self.assertIsNone(after[lot][THROUGH])
        receipts = {receipt["id"] for receipt in decode(result.parts[path])["receipts"]}
        self.assertIn(corrected, receipts)
        self.assertNotIn(previous, receipts)

    def test_oversized_market_splits_only_between_lots(self):
        items = oversized_market_fixture()
        result = pack(synthetic_window(items))
        expected = {}
        for item in items:
            key = "mp", "wheat", item.lot[0][0], *item.lot[2:]
            expected.setdefault(key, dict.fromkeys(DAYS))[item.quote_date] = item.prices
        self.assert_partition(result, expected)
        refs = result.indexes["mp", "wheat"]
        split = [ref for ref in refs if ref[3] is not None]
        self.assertEqual(len(split), 140)
        self.assertEqual({(first, last) for first, last, _, _ in split}, {("market-2", "market-2")})
        self.assertGreater(len({ref[2] for ref in split}), 1)
        self.assertEqual(refs[-1][:2], ("market-3", "market-4"))
        self.assertTrue(all(size.gzip_bytes <= TARGET_GZIP_BYTES for _, size in size_report(result.parts).largest_parts))
        directory = result.directory("mp", "wheat")
        self.assertEqual(decode(directory)["parts"], decode(encode(refs)))
        self.assertEqual(pack(synthetic_window(reversed(items))), result)
        with patch("pipeline.v2.history.MAX_DIRECTORY_RAW_BYTES", len(directory) - 1):
            with self.assertRaisesRegex(HistorySizeError, "directory"):
                result.directory("mp", "wheat")

    def test_single_lot_at_limit_and_one_byte_overrun(self):
        from pipeline.v2 import history

        item = decision(THROUGH, "mp", "wheat", "market-1", "Local", "FAQ", (1200, 1234, 1300))
        sample = pack(synthetic_window([item]))
        part = decode(next(iter(sample.parts.values())))
        label = b64encode(random.Random(43).randbytes(100_000)).decode()

        def size(length):
            part["lots"][0]["variety"] = label[:length]
            return history._gzip_bytes(encode(part))

        lo, hi = 0, len(label)
        while hi - lo > 1:
            middle = (lo + hi) // 2
            if size(middle) <= MAX_GZIP_BYTES:
                lo = middle
            else:
                hi = middle
        lengths = {size(length): length for length in range(lo - 32, hi + 33)}
        for limit in (MAX_GZIP_BYTES, MAX_GZIP_BYTES + 1):
            self.assertIn(limit, lengths)
        for limit, length in ((value, lengths[value]) for value in (MAX_GZIP_BYTES, MAX_GZIP_BYTES + 1)):
            oversize = replace(item, lot=(item.lot[0], item.lot[1], label[:length], "FAQ"))
            window = synthetic_window([oversize])
            if limit == MAX_GZIP_BYTES:
                self.assertEqual(size_report(pack(window).parts).total.gzip_bytes, limit)
            else:
                with self.assertRaisesRegex(HistorySizeError, "65537 gzip bytes"):
                    pack(window)

    def test_rejects_raw_part_above_handset_cap(self):
        item = decision(THROUGH, "mp", "wheat", "market-1", "x" * MAX_PART_RAW_BYTES, "FAQ", (1200, 1234, 1300))
        with self.assertRaisesRegex(HistorySizeError, "raw bytes"):
            pack(synthetic_window([item]))

    def test_rejects_invalid_projection_and_receipt(self):
        item = decision(THROUGH, "mp", "wheat", "market-1", "Local", "FAQ", (1200, 1234, 1300))
        with self.assertRaisesRegex(ValueError, "publication ID"):
            pack(synthetic_window([item]), lambda _: HistoryMarket("mp", "../unsafe", "market-1"))
        with self.assertRaisesRegex(ValueError, "release provenance"):
            pack(synthetic_window([item]), fetched_at="2026-12-06T09:59:00Z")
        with self.assertRaisesRegex(ValueError, "promoted daily or historical"):
            pack(synthetic_window([replace(item, source="unknown")]))
        with self.assertRaisesRegex(ValueError, "promoted daily or historical"):
            pack(synthetic_window([replace(item, source="unknown")]), lambda _: None)
        with self.assertRaisesRegex(ValueError, "finite price triples"):
            pack(synthetic_window([replace(item, prices=(False, 1234, 1300))]))
        self.assertFalse(pack(synthetic_window([item]), lambda _: None).parts)
        with self.assertRaisesRegex(ValueError, "outside its window"):
            pack(synthetic_window([replace(item, quote_date=FIRST - timedelta(days=1))]))
        with self.assertRaisesRegex(ValueError, "Invalid history price range"):
            pack(synthetic_window([replace(item, prices=(1250, 1234, 1300))]))

    def test_seed_day_is_omitted_and_counted(self):
        seed_day = date(2026, 11, 29)
        prices = (1200, 1250, 1300)
        seed = decision(seed_day, "mp", "wheat", "market-1", "Local", "FAQ", prices, source="seed")
        daily = decision(THROUGH, "mp", "wheat", "market-1", "Local", "FAQ", prices)
        result = pack(synthetic_window([seed, daily]))
        path = "history/mp/wheat/001.json"
        days = expand_part(result.parts[path], THROUGH)["market-1", "Local", "FAQ"]
        self.assertIsNone(days[seed_day])
        self.assertEqual(days[THROUGH], prices)
        self.assertEqual([receipt["id"] for receipt in decode(result.parts[path])["receipts"]],
                         [daily.winner.receipt])
        self.assertEqual(size_report(result).skipped_by_reason, {"seed_example_only": 1})
        seed_only = pack(synthetic_window([seed]))
        self.assertEqual(seed_only.parts, {})
        self.assertEqual(seed_only.indexes, {})
        self.assertEqual(size_report(seed_only).skipped_by_reason, {"seed_example_only": 1})

    def test_projection_collision_quarantines_only_the_exact_lot_offset(self):
        prices = (1200, 1250, 1300)
        collisions = [
            decision(THROUGH, "mp", "wheat", market, "Local", "FAQ", prices,
                     receipt=sha256(market.encode()).hexdigest())
            for market in ("market-1", "market-2", "market-3")
        ]
        other_date = decision(DAYS[28], "mp", "wheat", "market-1", "Local", "FAQ", prices)
        other_grade = decision(THROUGH, "mp", "wheat", "market-1", "Local", "Other", prices)
        other_pair = decision(THROUGH, "up", "wheat", "market-4", "Local", "FAQ", prices)
        empty_pair = [
            decision(THROUGH, "up", "barley", market, "Local", "FAQ", prices)
            for market in ("market-1", "market-2")
        ]

        def projection(item):
            market = project(item)
            return market._replace(market_id="shared")

        for group in (collisions[:2], collisions):
            with self.subTest(sources=len(group)):
                items = [*group, other_date, other_grade, other_pair, *empty_pair]
                result = pack(synthetic_window(items), projection)
                self.assertEqual(result, pack(synthetic_window(reversed(items)), projection))
                self.assertEqual(len(result.quarantined), 2)
                collision, empty_collision = result.quarantined
                self.assertEqual(collision.market, HistoryMarket("mp", "wheat", "shared"))
                self.assertEqual((collision.variety, collision.grade, collision.offset), ("Local", "FAQ", 29))
                self.assertEqual(collision.source_keys, tuple(item.winner.key for item in group))
                self.assertEqual(empty_collision.source_keys, tuple(item.winner.key for item in empty_pair))
                self.assertNotIn(("up", "barley"), result.indexes)
                receipts = decode(result.parts["history/mp/wheat/001.json"])["receipts"]
                self.assertEqual({receipt["id"] for receipt in receipts},
                                 {other_date.winner.receipt, other_grade.winner.receipt})
                self.assert_partition(result, {
                    ("mp", "wheat", "shared", "Local", "FAQ"): dict.fromkeys(DAYS) | {DAYS[28]: prices},
                    ("mp", "wheat", "shared", "Local", "Other"): dict.fromkeys(DAYS) | {THROUGH: prices},
                    ("up", "wheat", "shared", "Local", "FAQ"): dict.fromkeys(DAYS) | {THROUGH: prices},
                })

    def test_weekday_density_stays_within_revision_gates(self):
        result = pack(synthetic_window(capacity_fixture()))
        directories = {f"history/{state}/{crop}/index.json": result.directory(state, crop)
                       for state, crop in result.indexes}
        report = size_report(result.parts | directories)
        self.assertEqual((len(report.by_pair), len({s for s, _ in report.by_pair}),
                          len({c for _, c in report.by_pair})), (1479, 29, 254))
        counts = Counter()
        for raw in result.parts.values():
            part = decode(raw)
            for lot in part["lots"]:
                counts.update(point[0] for point in lot["points"])
        self.assertEqual(counts, dict.fromkeys(range(30), 21_970))
        self.assertEqual(report.total.files, len(result.parts) + len(directories))
        self.assertLessEqual(report.largest_parts[0][1].gzip_bytes, TARGET_GZIP_BYTES)
        self.assertLessEqual(report.total.files, 12_000)
        self.assertLessEqual(report.total.raw_bytes, 150 * 1024**2)
        self.assertLessEqual(report.total.gzip_bytes, 40 * 1024**2)

    def test_committed_mp36_audit_slice(self):
        result, merged = small_audit_history(read_json(AUDIT))
        self.assertEqual(merged["2026-11-29"], 3)
        self.assertEqual(merged["2026-12-04"], 0)
        self.assertEqual(result.parts, {})
        self.assertEqual(result.indexes, {})

    def test_real_mp36_audit_slice(self):
        if not all(path.is_file() for path in FULL_AUDIT.values()):
            self.skipTest("Full offline MP-36 audit captures are unavailable")
        registry = Registry(ROOT / "config/registry")
        dropped = Counter()
        with TemporaryDirectory() as directory:
            archive = Archive(Path(directory))
            inventory = {day: [] for day in DAYS}
            for (day, source), path in FULL_AUDIT.items():
                data = decode(gzip.decompress(path.read_bytes())) if path.suffix == ".gz" else read_json(path)
                if source == "seed":
                    fetched_at = parse_timestamp(data["metadata"]["fetched_at"])
                    capture = Capture(day, fetched_at, None, data["records"], data["metadata"]["request_count"],
                                      seed=True)
                    receipt = archive.store(capture, Coverage(ROOT)).receipt_sha256
                else:
                    receipt = store(archive, day, source, data)
                inventory[day].append(receipt)
            window = replay_window(archive, THROUGH, registry, execution_day=THROUGH, inventory=inventory)

        def national_projection(item):
            day = item.quote_date
            ref = item.winner
            source = ref.key[:3]
            screened = window.days[day].receipts[ref.receipt]
            feed = screened.receipt.source
            state = registry.resolve_state(source[0], feed=feed, on=day)
            if state.entity_id is None:
                dropped[state.reason_code] += 1
                return None
            market_id = item.lot[0][0] if len(item.lot[0]) == 1 else None
            codes = sorted(screened.screen.lots[ref.key].commodity_codes) or [None]
            crops = [registry.resolve_commodity(ref.key[3], feed=feed, on=day, state_id=state.entity_id,
                                                market_id=market_id, code=code) for code in codes]
            for crop in crops:
                if not crop.comparable:
                    dropped[crop.reason_code] += 1
                    return None
            fixture_market = "market-" + sha256(encode(source)).hexdigest()[:20]
            return HistoryMarket(state.entity_id, crops[0].entity_id, fixture_market)

        result = pack(window, national_projection)
        report = size_report(result)
        points = sum(len(lot["points"]) for raw in result.parts.values() for lot in decode(raw)["lots"])
        # The 29 November historical receipt makes that day's legacy seed inactive in MP-36.
        self.assertEqual((len(result.parts), len(result.indexes), points), (1174, 1174, 31274))
        self.assertLess(report.largest_parts[0][1].gzip_bytes, TARGET_GZIP_BYTES)
        self.assertEqual(result.quarantined, ())
        self.assertEqual(report.skipped_by_reason, {})
        self.assertEqual(dropped, {"unit_pending_review": 5528, "commodity_excluded": 718})


if __name__ == "__main__":
    unittest.main()
