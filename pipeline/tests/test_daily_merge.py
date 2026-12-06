"""Shadow merge contract. Receipt clocks are synthetic, including the audit row slices."""

import socket
import unittest
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pipeline.__main__ import run
from pipeline.archive import Archive, write_json
from pipeline.codec import ROOT, decode, digest, encode, read_json, timestamp
from pipeline.collect import SOURCES, Capture, Probe
from pipeline.coverage import Coverage, Registry
from pipeline.observations import merge_day, replay_window

DAY = date(2026, 11, 29)
NEXT = timedelta(days=1)
PLACE = ("Madhya Pradesh", "Maihar", "Maihar APMC")
FIXTURES = Path(__file__).parent / "fixtures"
AUDIT = FIXTURES / "mp36-audit-slice.json"


def setUpModule():
    for name in ("socket", "create_connection", "getaddrinfo"):
        guard = patch.object(socket, name, side_effect=AssertionError("offline merge test"))
        guard.start()
        unittest.addModuleCleanup(guard.stop)


def row(variety="local", price=1200, place=PLACE, **changes):
    return dict(state=place[0], district=place[1], market=place[2], commodity="Wheat",
                grade="FAQ", variety=variety, min_price=100, modal_price=price, max_price=9000) | changes


def lot(variety="local", place=PLACE):
    return place, "Wheat", variety, "FAQ"


def pinned(content):
    return sha256(content).hexdigest(), content


class DailyMergeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pilot = Registry(FIXTURES / "merge-rules-registry")
        cls.coverage = Coverage(ROOT)

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.archive = Archive(self.root / "raw")
        self.registry = self.pilot
        self.ids = {}

    def store(self, rows, source="daily", day=DAY, update=None, fetch=None, seed=False, raw=False):
        if update is None:
            update_day = day + NEXT if source == "historical" else day
            update = datetime.combine(update_day, time(10), timezone.utc)
        fetch = fetch or update + timedelta(minutes=1)
        if not raw:
            fields = dict(SOURCES[source].fields)
            converted = []
            for record in rows:
                source_row = {field: record.get(name) for name, field in fields.items()}
                source_row[fields["arrival_date"]] = day.strftime("%d/%m/%Y")
                if "Commodity_Code" in record:
                    source_row["Commodity_Code"] = record["Commodity_Code"]
                converted.append(source_row)
            rows = converted
        probe = Probe(source, day, len(rows), timestamp(update), None, "1", day)
        receipt = self.archive.store_source(Capture(day, fetch, update, rows, 1, seed, probe))
        self.ids.setdefault(day, set()).add(receipt.receipt_sha256)
        return receipt.receipt_sha256

    def merge(self, day=DAY, execution_day=None):
        return merge_day(self.archive, day, self.registry, execution_day=execution_day or day + NEXT)

    def window(self, through=DAY, checkpoint=None, inventory=None):
        if inventory is None:
            inventory = {through - i * NEXT: () for i in range(30)} | self.ids
        return replay_window(self.archive, through, self.registry, execution_day=through + NEXT,
                             inventory=inventory, checkpoint=checkpoint)

    def comparable_wheat(self, observation):
        provenance = observation.provenance
        day = observation.quote_date
        market, crop = observation.market_crop
        state = self.registry.resolve_state(provenance.source_market[0], feed=provenance.feed, on=day)
        return all(self.registry.resolve_commodity(
            crop, feed=provenance.feed, on=day, state_id=state.entity_id,
            market_id=market[0] if len(market) == 1 else None, code=code,
        ).comparable for code in provenance.commodity_codes or (None,))

    def aliases(self):
        base = ROOT / "config/registry/fixtures/mp38"
        for path in base.glob("*.json"):
            rows = read_json(path)
            if path.stem == "markets":
                rows.append(dict(id="one-market", stateId="mp", displayDistrictId=None, channel=None,
                                 succession=None, names={"en": "Maihar", "hi": None}))
            if path.stem == "aliases":
                state = next(a for a in rows if a["entityId"] == "mp")
                rows.append(state | {"id": "historical-mp", "feed": "historical"})
                for feed, label, kind in [("daily", "Maihar APMC", "identity"),
                                          ("historical", "Reviewed spelling", "rename")]:
                    rows.append(dict(id="market-" + feed, kind="market", entityId="one-market",
                                     feed=feed, sourceTuple=[*PLACE[:2], label],
                                     effectiveFrom=str(DAY), effectiveUntil=None, decision=kind,
                                     evidence="Synthetic dated merge fixture"))
            write_json(self.root / path.name, rows)
        self.registry = Registry(self.root)

    def test_merge_rules_registry_keeps_raw_market_keys(self):
        self.store([row()])
        self.assertEqual(set(self.merge().lots), {lot()})

    def test_national_registry_merges_canonical_market_keys_on_both_feeds(self):
        self.registry = Registry(ROOT / "config/registry")
        moonak = ("Punjab", "Sangrur", "Moonak APMC")
        places = {PLACE: "mp-source-0343a473108cf20f4c98ac0a",
                  moonak: "pb-source-4063d356aa0b1b0c44de8d2d"}
        daily = self.store([row("daily-only", place=place) for place in places])
        historical = self.store([row("historical-only", place=place) for place in places], "historical")
        merged = self.merge()
        self.assertEqual({key: item.winner.receipt for key, item in merged.lots.items()}, {
            lot(variety, (identifier,)): receipt
            for identifier in places.values()
            for variety, receipt in (("daily-only", daily), ("historical-only", historical))
        })

    def test_conflict_permutations_and_duplicate_rows(self):
        for sequence in ("ABB", "AAB", "ABA"):
            with self.subTest(sequence=sequence):
                ref = self.store([row(sequence, 200 if char == "A" else 300) for char in sequence])
                merged = self.merge()
                decision = merged.lots[lot(sequence)]
                self.assertIsNone(decision.prices)
                self.assertEqual(decision.reasons, ("conflicting_business_key",))
                entry = merged.receipts[ref].screen.lots[decision.winner.key]
                self.assertEqual((entry.rows, entry.copies), (3, 1))
        self.assertEqual(merged.counts["blockedConflictRows"], 9)

    def test_numeric_equivalence_and_incomplete_identity(self):
        first = row(price="1234.50")
        ref = self.store([first, row(price="1234.5"), first, row("bad", price=None),
                          row("bounds", price=400, max_price=200), row("negative", price=-1),
                          row("small", price=99, min_price=1), row(grade=None)])
        day = self.merge()
        self.assertEqual(day.lots[lot()].prices[1].as_tuple(), Decimal("1234.50").as_tuple())
        screened = day.receipts[ref].screen
        key = day.lots[lot()].winner.key
        self.assertEqual((screened.lots[key].equivalents, screened.lots[key].copies), (1, 1))
        self.assertEqual(next(iter(screened.incomplete.values())).reasons, {"missing_identity"})
        self.assertEqual(day.counts["invalidPriceRows"], 4)
        self.assertEqual(day.counts["incompleteRows"], 1)
        for name, reason in [("bad", "invalid_price"), ("bounds", "impossible_range"),
                             ("negative", "negative_price"), ("small", "modal_below_100")]:
            self.assertIn(reason, day.lots[lot(name)].reasons)

    def test_daily_fallback_and_invalid_historical_priority(self):
        old = self.store([row(), row("only")])
        new = self.store([row(price=1300)], update=datetime(2026, 11, 29, 12, tzinfo=timezone.utc))
        self.assertEqual(self.merge().lots[lot()].winner.receipt, new)
        final = self.store([row(price="bad")], "historical")
        day = self.merge()
        bad = day.lots[lot()]
        self.assertEqual((day.status, day.historical, day.finalized_at),
                         ("final", final, day.receipts[final].receipt.metadata["fetchedAt"]))
        self.assertEqual((bad.reasons, bad.winner.receipt), (("invalid_price",), final))
        self.assertEqual([ref.receipt for ref in bad.superseded], [new, old])
        only = day.lots[lot("only")]
        self.assertEqual((only.daily_only, only.source, only.winner.receipt), (True, "daily", old))
        self.assertEqual(only.fetched_at, day.receipts[old].receipt.metadata["fetchedAt"])

    def test_alias_block_coalescence_and_competing_triples(self):
        self.aliases()
        other = (*PLACE[:2], "Reviewed spelling")
        daily = self.store([row(), row("equal", price="1234.5"), row("differ"), row("other")])
        hist = self.store([row(price=10, place=other), row("equal", price="1234.50", place=other),
                           row("differ", price=1500, place=other)], "historical")
        day = self.merge()
        for variety in ["local", "equal", "differ"]:
            d = day.lots[lot(variety, ("one-market",))]
            self.assertEqual({ref.receipt for ref in d.applicable}, {daily, hist})
            self.assertEqual({ref.key[:3] for ref in d.applicable}, {other, PLACE})
            self.assertEqual(d.winner.receipt, hist)
            if variety == "local":
                self.assertIsNone(d.prices)
                self.assertIn("modal_below_100", d.reasons)
            elif variety == "equal":
                self.assertEqual(d.prices[1], Decimal("1234.50"))
            else:
                self.assertEqual(d.reasons, ("conflicting_market_alias",))
                self.assertIsNone(d.prices)
        self.assertEqual(day.counts["blockedKeys"], 4)
        self.assertEqual(day.counts["blockedLots"], 2)
        self.assertEqual(day.counts["dailyOnlyKeys"], 1)
        self.assertEqual(day.counts["bySource"]["daily"]["blockedRows"], 2)
        with patch.dict(self.coverage.market_crop_overrides, {"one-market": ({"soybean"}, {"wheat"})}):
            self.assertEqual(self.window().pilot_serving_crops(self.coverage)["one-market"], ["soybean"])
        checkpoint = self.window().checkpoint()
        restored = self.window(checkpoint=pinned(checkpoint)).days[DAY]
        self.assertEqual(digest(restored.record()), digest(day.record()))
        self.store([row(place=other)], "historical", day=DAY - NEXT)
        self.store([row()], day=DAY - NEXT)
        self.assertEqual(len(self.merge(DAY - NEXT).lots), 2)

    def test_withdrawal_replay_and_delayed_version(self):
        newer = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
        old = self.store([row("withdraw"), row("fallback"), row(price=1111)], "historical",
                         update=newer - timedelta(hours=1), fetch=newer + timedelta(hours=2))
        daily = self.store([row("fallback")])
        before = self.window().checkpoint()
        new = self.store([row(price=2222)], "historical", update=newer)
        expected = self.window()
        self.assertEqual(expected.checkpoint(), self.window(checkpoint=pinned(before)).checkpoint())
        day = expected.days[DAY]
        self.assertNotIn(lot("withdraw"), day.lots)
        self.assertEqual(next(iter(day.withdrawn.values()))[0].receipt, old)
        self.assertEqual(day.lots[lot("fallback")].winner.receipt, daily)
        self.assertEqual(day.lots[lot()].winner.receipt, new)
        self.assertEqual(len(expected.history()[lot()]), 1)
        self.assertEqual(day.lots[lot()].prices[1], 2222)
        self.assertEqual(day.receipts[old].receipt.total, len(day.receipts[old].receipt.read_records()))

    def test_checkpoint_replay_reads_only_new_receipt_on_cached_day(self):
        daily = self.store([row(), row("daily fallback")])
        before = self.window().checkpoint()
        historical = self.store([row(price=2222)], "historical")
        expected = self.window()
        expected.days[DAY].receipts[daily].receipt.raw_path.unlink()

        restored = self.window(checkpoint=pinned(before))
        self.assertEqual(restored.checkpoint(), expected.checkpoint())
        self.assertEqual(restored.history(), expected.history())
        self.assertEqual(restored.current(), expected.current())
        self.assertEqual(restored.days[DAY].lots[lot("daily fallback")].winner.receipt, daily)

        receipt = expected.days[DAY].receipts[historical].receipt
        raw = receipt.raw_path.read_bytes()
        receipt.raw_path.unlink()
        with self.assertRaises(FileNotFoundError) as caught:
            self.window(checkpoint=pinned(before))
        self.assertEqual(Path(caught.exception.filename), receipt.raw_path)

        receipt.raw_path.write_bytes(raw[:-1])
        with self.assertRaisesRegex(ValueError, "gzip"):
            self.window(checkpoint=pinned(before))
        (receipt.directory / "captures" / f"{historical}.json").unlink()
        with self.assertRaisesRegex(ValueError, "Incomplete receipt restore"):
            self.window(checkpoint=pinned(before))

    def test_seed_loses_whole_day_even_to_pre_refresh_live_receipt(self):
        seeded = self.store([row("example")], seed=True)
        self.assertEqual(self.merge().lots[lot("example")].source, "seed")
        self.store([row("early")], "historical", update=datetime(2026, 11, 29, 10, tzinfo=timezone.utc))
        day = self.merge()
        self.assertIsNone(day.status)
        self.assertEqual(day.roles[seeded], "inactive_seed")
        self.store([row("live")])
        day = self.merge()
        self.assertEqual((day.status, set(day.lots)), ("so_far", {lot("live")}))

    def test_legacy_seed_and_missing_token_order(self):
        first = datetime(2026, 11, 29, 15, tzinfo=timezone.utc)
        input_row = row() | {"arrival_date": "29/11/2026"}
        seed = self.archive.store(Capture(DAY, first, None, [input_row], 0, True), self.coverage)
        self.assertEqual(self.merge().lots[lot()].winner.receipt, seed.receipt_sha256)
        self.store([row(price=2000)], update=first - timedelta(hours=1), fetch=first + NEXT)
        legacy = self.archive.store(Capture(DAY, first, None, [input_row], 0), self.coverage)
        self.assertEqual(self.merge().lots[lot()].winner.receipt, legacy.receipt_sha256)

    def test_newer_daily_block_and_held_revision(self):
        a = self.store([row(), row("earlier")])
        b = self.store([row(price=None)], update=datetime(2026, 11, 29, 13, tzinfo=timezone.utc))
        historical = self.store([row(price=2000)], "historical")
        day = merge_day(self.archive, DAY, self.registry, execution_day=DAY + NEXT, receipt_ids={a, b})
        self.assertEqual(day.lots[lot()].reasons, ("invalid_price",))
        self.assertEqual(day.lots[lot()].winner.receipt, b)
        self.assertEqual(day.lots[lot("earlier")].winner.receipt, a)
        self.assertEqual(day.status, "so_far")
        self.assertEqual(self.merge().lots[lot()].winner.receipt, historical)
        counts = day.counts["bySource"]["daily"]
        self.assertEqual((counts["supersededKeys"], counts["supersededOnlyKeys"]), (1, 0))

    def test_post_refresh_midnight_and_execution_day(self):
        midnight = datetime(2026, 11, 29, 18, 30, tzinfo=timezone.utc)
        self.store([row()], "historical", update=midnight - timedelta(microseconds=1), fetch=midnight)
        self.store([row()])
        self.assertEqual(self.merge().status, "so_far")
        self.store([row()], "historical", update=midnight)
        self.assertEqual(self.merge(execution_day=DAY).status, "so_far")
        self.assertEqual(self.merge(execution_day=DAY + NEXT).status, "final")

    def test_duplicate_delivery_and_reversed_enumeration_hashes(self):
        a = self.store([row(price=1200)])
        self.assertEqual(self.store([row(price=1200)]), a)
        b = self.store([row(price=1500)])
        c = self.store([row("other")], "historical")
        day = self.merge()
        self.assertEqual(day.lots[lot()].winner.receipt, max(a, b))
        self.assertEqual(day.counts["rawRows"], 3)
        self.assertEqual(day.historical, c)
        raw = list(self.archive.iter_complete_receipts(DAY))
        before = self.window().checkpoint()
        with patch.object(self.archive, "iter_complete_receipts", return_value=list(reversed(raw))):
            self.assertEqual(digest(day.record()), digest(self.merge().record()))
            self.assertEqual(before, self.window().checkpoint())

    def test_window_carry_reporting_and_month_boundary(self):
        through = date(2026, 12, 6)
        for age in (30, 29, 8, 7):
            self.store([row(str(age), place=(*PLACE[:2], str(age)))], day=through - age * NEXT)
        self.store([row(place=("Punjab", "Hoshiarpur", "Hoshiarpur APMC"), commodity="Raddish",
                        grade=None, price=0), row("other")], day=through)
        region = (*PLACE[:2], "7")
        self.store([row("7", price=0, place=region)], "historical", day=through)
        window = self.window(through)
        history = window.history()
        inside, outside = lot("29", (*PLACE[:2], "29")), lot("30", (*PLACE[:2], "30"))
        self.assertEqual(list(history[inside]), [through - 29 * NEXT])
        self.assertNotIn(outside, history)
        self.assertEqual(window.older_last_quotes()[outside[:2]], through - 30 * NEXT)
        points = history[lot("7", region)]
        self.assertEqual(sum(points.get(d) is None for d in window.days), 29)
        current = window.current()
        self.assertNotIn(lot("8", (*PLACE[:2], "8")), current)
        carried = current[lot("7", region)]
        self.assertTrue(carried.carried)
        self.assertEqual((carried.through_date, carried.observation.quote_date, carried.observation.source),
                         (through, through - 7 * NEXT, "daily"))
        self.assertFalse(current[lot("other")].carried)
        self.assertEqual(window.current(lambda decision: False), {})

        def eligible(decision):
            return decision.lot == lot("7", region) and decision.source == "daily"

        self.assertEqual(window.history(eligible), {lot("7", region): points})
        self.assertEqual(window.current(eligible), {lot("7", region): carried})
        self.assertTrue(any(crop == "Raddish" for _, _, crop, _ in window.days[through].reports))
        serving = window.pilot_serving_crops(self.coverage)
        self.assertIn("radish", serving[self.coverage.market(("Punjab", "Hoshiarpur", "Hoshiarpur APMC"), "pb")["id"]])
        before = window.checkpoint()
        with patch.object(self.archive, "iter_complete_receipts", side_effect=AssertionError("unexpected raw read")):
            cached = self.window(through, pinned(before))
        self.assertEqual(cached.checkpoint(), before)
        self.assertEqual(cached.current(), current)
        self.assertEqual(cached.history(), history)
        self.assertEqual(cached.pilot_serving_crops(self.coverage), serving)
        self.store([row("new")], day=through + NEXT)
        advanced = self.window(through + NEXT)
        self.assertEqual(self.window(through + NEXT, pinned(before)).checkpoint(), advanced.checkpoint())
        self.assertEqual(advanced.older_last_quotes()[inside[:2]], through - 29 * NEXT)

    def test_revision_mismatch_rebuild_and_partial_restore(self):
        ref = self.store([row()])
        original = self.window().checkpoint()
        for field in ("algorithmRevision", "configRevision"):
            wrong = decode(original)
            wrong[field] = "other"
            with patch.object(self.archive, "iter_complete_receipts", wraps=self.archive.iter_complete_receipts) as read:
                self.assertEqual(original, self.window(checkpoint=pinned(encode(wrong))).checkpoint())
                read.assert_called_once_with(DAY, receipt_ids={ref})
        with self.assertRaisesRegex(ValueError, "inventory"):
            self.window(inventory=self.ids)
        self.ids[DAY].add("a" * 64)
        with self.assertRaisesRegex(ValueError, "Incomplete receipt restore"):
            self.window(checkpoint=pinned(original))
        self.ids[DAY].remove("a" * 64)
        receipt = self.archive.complete_receipts(DAY)[0]
        self.assertEqual(receipt.receipt_sha256, ref)
        raw = receipt.raw_path.read_bytes()
        receipt.raw_path.unlink()
        with self.assertRaises(FileNotFoundError):
            self.window(checkpoint=("f" * 64, original))
        self.assertEqual(self.window(checkpoint=pinned(original)).checkpoint(), original)

        through = DAY + 30 * NEXT
        receipt.raw_path.write_bytes(raw)
        self.store([row()], day=through)
        rebuilt = self.window(through).checkpoint()
        stale = decode(rebuilt)
        stale["schemaVersion"] = 1
        stale["olderLastQuotes"] = [[PLACE, "Wheat", str(DAY)]]
        with patch.object(self.archive, "iter_complete_receipts", wraps=self.archive.iter_complete_receipts) as read:
            replayed = self.window(through, pinned(encode(stale)))
            self.assertIn(DAY, [call.args[0] for call in read.call_args_list])
        self.assertEqual(replayed.checkpoint(), rebuilt)

    def test_repair_updates_carried_point_without_backdating(self):
        through = DAY + 2 * NEXT
        self.store([row()], day=DAY)
        self.store([row("other")], day=through)
        first = self.window(through)
        self.store([row(price=2222)], "historical", day=DAY)
        repaired = self.window(through, pinned(first.checkpoint()))
        current = repaired.current()[lot()]
        self.assertTrue(current.carried)
        self.assertEqual((current.through_date, current.observation.quote_date), (through, DAY))
        self.assertEqual((current.observation.source, current.observation.prices[1]), ("historical", 2222))
        self.assertEqual(repaired.history()[lot()], {DAY: current.observation})
        inventory = {DAY - i * NEXT: () for i in range(30)} | {DAY: self.ids[DAY]}
        with self.assertRaisesRegex(ValueError, "backdate"):
            self.window(DAY, pinned(repaired.checkpoint()), inventory)

    def test_correction_before_window_rebuilds_older_last_quotes(self):
        through = DAY + 30 * NEXT
        old_place = (*PLACE[:2], "withdrawn market")
        self.store([row(place=old_place)], "historical")
        self.store([row()], day=through)
        old = self.window(through)
        old_key = (old_place, "Wheat")
        self.assertEqual(old.older_last_quotes()[old_key], DAY)
        self.assertEqual(old.older_last_quotes(self.comparable_wheat)[old_key], DAY)
        self.store([row()], "historical", update=datetime(2026, 12, 2, 10, tzinfo=timezone.utc))
        repaired = self.window(through, pinned(old.checkpoint()))
        self.assertNotIn(old_key, repaired.older_last_quotes())
        self.assertNotIn(old_key, repaired.older_last_quotes(self.comparable_wheat))
        self.assertEqual(repaired.older_last_quotes(self.comparable_wheat), {lot()[:2]: DAY})
        self.assertEqual(repaired.checkpoint(), self.window(through).checkpoint())

    def test_older_quote_skips_newer_unreviewed_code_on_raw_and_checkpoint(self):
        through = date(2026, 12, 30)
        self.store([row()])
        self.store([row(Commodity_Code=999)], "historical", day=DAY + NEXT)
        self.store([row()], day=through)
        raw = self.window(through)
        key = lot()[:2]
        with patch.object(self.archive, "iter_complete_receipts", side_effect=AssertionError("unexpected raw read")):
            cached = self.window(through, pinned(raw.checkpoint()))
        for window in (raw, cached):
            self.assertEqual(window.older_last_quotes(), {key: DAY + NEXT})
            self.assertEqual(window.older_last_quotes(self.comparable_wheat), {key: DAY})
            self.assertEqual(
                window.older_last_quotes(lambda observation: observation.provenance.source == "historical"),
                {key: DAY + NEXT},
            )

    def test_older_quote_uses_newer_eligible_code_and_omits_ineligible_market(self):
        through = date(2026, 12, 30)
        unreviewed = (*PLACE[:2], "other mandi")
        self.store([row(Commodity_Code=999), row(place=unreviewed, Commodity_Code=999)], "historical")
        self.store([row(Commodity_Code=1)], "historical", day=DAY + NEXT)
        self.store([row()], day=through)
        raw = self.window(through)
        for window in (raw, self.window(through, pinned(raw.checkpoint()))):
            self.assertEqual(window.older_last_quotes(), {lot()[:2]: DAY + NEXT, (unreviewed, "Wheat"): DAY})
            self.assertEqual(window.older_last_quotes(self.comparable_wheat), {lot()[:2]: DAY + NEXT})
            self.assertEqual(window.older_last_quotes(lambda _: False), {})

    def test_advanced_window_folds_leaving_day_with_its_provenance(self):
        through = DAY + 30 * NEXT
        self.store([row()])
        self.store([row(Commodity_Code=999)], "historical", day=DAY + NEXT)
        self.store([row()], day=through)
        first = self.window(through)
        self.assertEqual(first.older_last_quotes(), {lot()[:2]: DAY})
        later = through + NEXT
        self.store([row()], day=later)
        raw = self.window(later)
        advanced = self.window(later, pinned(first.checkpoint()))
        self.assertEqual(advanced.checkpoint(), raw.checkpoint())
        self.assertEqual(advanced.older_last_quotes(), {lot()[:2]: DAY + NEXT})
        self.assertEqual(advanced.older_last_quotes(self.comparable_wheat), {lot()[:2]: DAY})

    def test_older_quote_compacts_same_provenance_and_fails_closed_for_dated_rule(self):
        through = date(2026, 12, 30)
        self.store([row()])
        self.store([row("different variety", price=2000)], day=DAY + NEXT)
        self.store([row()], day=through)
        raw = self.window(through)
        for window in (raw, self.window(through, pinned(raw.checkpoint()))):
            checked = []

            def only_november_29(observation):
                checked.append(observation.quote_date)
                return observation.quote_date == DAY

            self.assertEqual(window.older_last_quotes(only_november_29), {})
            self.assertEqual(checked, [DAY + NEXT])
            for missing in ("prices", "fetched_at", "winner", "lot"):
                with self.subTest(missing=missing), self.assertRaises(AttributeError):
                    window.older_last_quotes(lambda observation: getattr(observation, missing))

    def test_v1_inventory_with_shadow_receipts_present(self):
        self.store([row(price=2000)], "historical")
        self.store([row(price=1200)])
        self.assertEqual(self.merge().lots[lot()].prices[1], 2000)
        site = self.root / "public"
        run(DAY, ROOT / "data/snapshots/2026-11-29.json", self.archive.path, site)
        inventory = {p.relative_to(site).as_posix(): sha256(p.read_bytes()).hexdigest()
                     for p in site.rglob("*") if p.is_file()}
        self.assertEqual(len(inventory), 2558)
        self.assertEqual(digest(inventory), "879376c4fc203f302c81dccaaa46b8b27048991501e34351ab0c9e34e0ab166d")

    def test_real_slice_source_and_row_reconciliation(self):
        audit = read_json(AUDIT)
        for source, rows in audit[str(DAY)].items():
            self.store(rows, source, raw=True)
        day = self.merge()
        h, d = (day.counts["bySource"][source] for source in ("historical", "daily"))
        self.assertEqual((h["rawRows"], h["distinctKeys"], h["acceptedKeys"], h["blockedConflictKeys"],
                          h["blockedRows"], h["exactCopies"]), (5, 3, 2, 1, 2, 1))
        self.assertEqual((d["rawRows"], d["distinctKeys"], d["supersededKeys"], d["dailyOnlyKeys"]),
                         (3, 3, 2, 1))
        self.assertEqual((day.counts["distinctKeys"], day.counts["acceptedLots"], day.counts["blockedLots"]),
                         (4, 3, 1))
        plain = {}
        for part in sorted(day.receipts.values(), key=lambda part: part.receipt.source == "historical"):
            for key, group in part.screen.lots.items():
                plain[(key[:3], *key[3:])] = (group.prices, part.receipt.receipt_sha256)
        self.assertEqual(plain, {key: (decision.prices, decision.winner.receipt)
                                 for key, decision in day.lots.items()})
        for counts in (h, d, day.counts):
            self.assertEqual(counts["distinctKeys"], sum(counts[k] for k in (
                "acceptedKeys", "blockedKeys", "supersededOnlyKeys", "inactiveOnlyKeys")))
            self.assertEqual(counts["rawRows"], sum(counts[k] for k in (
                "acceptedRows", "exactCopies", "equivalentRows", "quarantinedRows")))
            self.assertEqual(counts["keyEntries"], sum(counts[k] for k in (
                "acceptedKeys", "blockedKeys", "supersededEntries", "inactiveEntries")))
        later = date(2026, 12, 4)
        self.store(audit[str(later)]["historical"], "historical", day=later, raw=True)
        wheat = self.merge(later)
        self.assertEqual((wheat.counts["blockedConflictKeys"], wheat.counts["blockedConflictRows"],
                          wheat.counts["exactCopies"]), (1, 3, 1))
