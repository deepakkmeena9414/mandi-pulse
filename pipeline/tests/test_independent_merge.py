"""Independent MP-36 contract checks using synthetic, archived receipts."""
import itertools
import gzip
import json
import unittest
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from pipeline.archive import Archive
from pipeline.codec import decode, encode, timestamp
from pipeline.collect import Capture, Probe, SOURCES
from pipeline.coverage import Registry
from pipeline.observations import merge_day, replay_window

DAY = date(2026, 11, 29)
PLACE = ("Madhya Pradesh", "Maihar", "Maihar APMC")


class IndependentMerge(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.archive = Archive(root / "archive")
        self.registry = Registry(Path(__file__).parents[2] / "config/registry/fixtures/mp38")
        self.ids = {}

    def row(self, variety="v", price="1234.50", place=PLACE):
        return dict(state=place[0], district=place[1], market=place[2], commodity="Wheat",
                    variety=variety, grade="FAQ", min_price="100", modal_price=price, max_price="9000")

    def store(self, rows, source="daily", day=DAY, update=None):
        update = update or datetime.combine(day + timedelta(days=1), datetime.min.time(), timezone.utc)
        fields = dict(SOURCES[source].fields)
        adapted = []
        for row in rows:
            item = {field: row.get(name) for name, field in fields.items()}
            item[fields["arrival_date"]] = day.strftime("%d/%m/%Y")
            adapted.append(item)
        probe = Probe(source, day, len(adapted), timestamp(update), None, "1", day)
        receipt = self.archive.store_source(Capture(day, update + timedelta(minutes=1), update, adapted, 1, False, probe))
        self.ids.setdefault(day, set()).add(receipt.receipt_sha256)
        return receipt.receipt_sha256

    def test_receipt_order_duplicate_and_decimal_equivalence(self):
        receipts = [self.store([self.row("a", price)], "daily", update=datetime(2026,11,29,h,tzinfo=timezone.utc))
                    for h, price in [(8,"1234.50"),(9,"1234.5"),(10,"1234.50")]]
        expected = None
        for ordering in itertools.permutations(receipts):
            merged = merge_day(self.archive, DAY, self.registry, execution_day=DAY + timedelta(days=1), receipt_ids=ordering)
            actual = [(x.lot, x.prices, x.source) for x in merged.lots.values()]
            if expected is None: expected = actual
            self.assertEqual(actual, expected)
        doubled = merge_day(self.archive, DAY, self.registry, execution_day=DAY + timedelta(days=1), receipt_ids=receipts + [receipts[0]])
        self.assertEqual([(x.lot,x.prices) for x in doubled.lots.values()], [(x.lot,x.prices) for x in merge_day(self.archive, DAY, self.registry, execution_day=DAY+timedelta(days=1), receipt_ids=receipts).lots.values()])
        self.assertEqual(len(doubled.lots), 1)

    def test_historical_finalization_requires_next_midnight_and_not_execution_day(self):
        self.store([self.row()], "historical", update=datetime(2026,11,29,17,tzinfo=timezone.utc))
        self.assertNotEqual(merge_day(self.archive, DAY, self.registry, execution_day=DAY+timedelta(days=1)).status, "final")
        self.store([self.row()], "historical", update=datetime(2026,11,29,18,30,tzinfo=timezone.utc))
        self.assertEqual(merge_day(self.archive, DAY, self.registry, execution_day=DAY+timedelta(days=1)).status, "final")
        execution_row = DAY + timedelta(days=1)
        self.store([self.row()], "historical", day=execution_row,
                   update=datetime(2026,11,30,0,tzinfo=timezone.utc))
        self.assertNotEqual(merge_day(self.archive, execution_row, self.registry,
                                      execution_day=execution_row).status, "final")

    def test_replay_checkpoint_missing_receipt_and_carry_history(self):
        through = DAY + timedelta(days=29)
        day29 = through - timedelta(days=7)
        rid = self.store([self.row()], day=day29)
        latest_id = self.store([self.row("latest", "1500")], day=through)
        age8 = self.store([self.row("age8", "1600")], day=through-timedelta(days=8))
        age29 = self.store([self.row("age29", "1700")], day=through-timedelta(days=29))
        age30 = self.store([self.row("age30", "1800")], day=through-timedelta(days=30))
        inventory = {through-timedelta(days=n): () for n in range(30)}
        inventory[day29] = (rid,)
        inventory[through] = (latest_id,)
        inventory[through-timedelta(days=8)] = (age8,)
        inventory[through-timedelta(days=29)] = (age29,)
        inventory[through-timedelta(days=30)] = (age30,)
        raw = replay_window(self.archive, through, self.registry, execution_day=through, inventory=inventory)
        cp = raw.checkpoint(); pin = (sha256(cp).hexdigest(), cp)
        cached = replay_window(self.archive, through, self.registry, execution_day=through, inventory=inventory, checkpoint=pin)
        self.assertEqual(raw.checkpoint(), cached.checkpoint())
        carried = next(q for q in raw.current().values() if q.observation.quote_date == day29)
        self.assertEqual(carried.through_date - carried.observation.quote_date, timedelta(days=7))
        self.assertEqual(set(raw.history()[carried.observation.lot]), {day29})
        varieties = {decision.observation.lot[2]: decision for decision in raw.current().values()}
        self.assertNotIn("age8", varieties)
        history_varieties = {lot[2] for lot in raw.history()}
        self.assertIn("age29", history_varieties)
        self.assertNotIn("age30", history_varieties)
        self.assertEqual(next(day for (market, crop), day in raw.older_last_quotes().items()
                              if market == PLACE and crop == "Wheat"), through-timedelta(days=30))
        bad = decode(cp); bad["algorithmRevision"] = "obsolete"
        rebuilt = replay_window(self.archive, through, self.registry, execution_day=through, inventory=inventory,
                                checkpoint=(sha256(encode(bad)).hexdigest(), encode(bad)))
        self.assertEqual(raw.checkpoint(), rebuilt.checkpoint())
        bad = decode(cp); bad["schemaVersion"] = 1
        rebuilt = replay_window(self.archive, through, self.registry, execution_day=through, inventory=inventory,
                                checkpoint=(sha256(encode(bad)).hexdigest(), encode(bad)))
        self.assertEqual(raw.checkpoint(), rebuilt.checkpoint())
        inventory[day29] = ("0"*64,)
        with self.assertRaises(ValueError):
            replay_window(self.archive, through, self.registry, execution_day=through, inventory=inventory)

    def test_saved_november_29_union_when_both_audit_receipts_exist(self):
        audit = Path(__file__).parents[1] / ".tmp/audit"
        daily_candidates = (audit / "daily-2026-11-29.json", audit / "daily-2026-11-29.json.gz")
        historical = audit / "hist-2026-11-29.json"
        daily = next((p for p in daily_candidates if p.exists()), None)
        if not audit.exists() or daily is None or not historical.exists():
            self.skipTest("complete 29 November daily and historical audit receipts are unavailable")
        def rows(path):
            content = gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes()
            value = json.loads(content)
            return value["records"] if isinstance(value, dict) else value
        daily_rows, historical_rows = rows(daily), rows(historical)
        def key(row, historical_feed):
            names = (("State", "District", "Market", "Commodity", "Variety", "Grade", "Arrival_Date")
                     if historical_feed else
                     ("state", "district", "market", "commodity", "variety", "grade", "arrival_date"))
            return tuple(row.get(name) for name in names)
        union = {key(row, False) for row in daily_rows} | {key(row, True) for row in historical_rows}
        self.assertEqual(len(union), 12408)
        self.assertEqual(len({key(row, False) for row in daily_rows}), 7995)
        self.assertEqual(len({key(row, True) for row in historical_rows}), 11025)
        self.assertEqual(len(historical_rows), 12822)

