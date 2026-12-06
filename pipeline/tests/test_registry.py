"""MP-38 contract tests. Geography and positive unit decisions are synthetic unless imported."""

import json
import socket
import tempfile
import unittest
from copy import deepcopy
from datetime import date
from pathlib import Path
from unittest.mock import patch

from pipeline.codec import ROOT, read_json
from pipeline.coverage import COMPARABLE, PENDING, Coverage, Registry, RegistryError, load_coverage


FIXTURES = ROOT / "config/registry/fixtures"
SEED = FIXTURES / "mp38"
DAY = date(2026, 11, 29)
CONTEXT = {"feed": "daily", "on": DAY}
MAIHAR = "mp-source-0343a473108cf20f4c98ac0a"
PREFIX = ("Madhya Pradesh", "Maihar")


def setUpModule():
    for name in ("socket", "create_connection", "getaddrinfo", "gethostbyname",
                 "gethostbyname_ex", "gethostbyaddr", "getnameinfo"):
        guard = patch.object(socket, name, side_effect=AssertionError("Registry tests must stay offline"))
        guard.start()
        unittest.addModuleCleanup(guard.stop)


class RegistryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.directory = Path(folder.name)
        additions = read_json(FIXTURES / "scoped-registry.json")
        self.rows = {name: read_json(SEED / f"{name}.json") + extra for name, extra in additions.items()}

    def load(self, *, ensure_ascii=False):
        for name, rows in self.rows.items():
            (self.directory / f"{name}.json").write_text(json.dumps(rows, ensure_ascii=ensure_ascii),
                                                         encoding="utf-8")
        return Registry(self.directory)

    def invalid(self, code):
        with self.assertRaises(RegistryError) as caught:
            self.load()
        self.assertEqual(caught.exception.code, code)

    def alias(self, key):
        return next(row for row in self.rows["aliases"] if row.get("id") == key)

    def crop_source(self, key):
        return next(c for c in self.rows["commodities"] if c["id"] == key)["sources"][0]

    def test_pilot_seed_migration(self):
        pilot = read_json(ROOT / "config/coverage.json")
        registry = Registry(SEED)
        self.assertIsInstance(load_coverage(ROOT), Coverage)
        self.assertEqual(set(registry.states), {s["id"] for s in pilot["states"]})
        self.assertEqual(set(registry.commodities), {c["id"] for c in pilot["crops"]})
        for state in pilot["states"]:
            resolved = registry.resolve_state(state["sourceLabel"], **CONTEXT)
            self.assertEqual(resolved.entity_id, state["id"])
            entity = registry.states[resolved.entity_id]
            self.assertEqual(entity["names"], state["names"])
            self.assertEqual(entity["fee"], {k: state[k] for k in ("feePct", "feeSource", "feeAsOf")})
            for crop in pilot["crops"]:
                match = registry.resolve_commodity(crop["sourceLabel"], state_id=state["id"], **CONTEXT)
                self.assertEqual(match.entity_id, crop["id"])
                self.assertEqual(registry.commodities[match.entity_id]["names"], crop["names"])
                self.assertEqual(match.basis, PENDING)
        self.assertEqual(len(registry.pending), 45)
        self.assertFalse(registry.markets or registry.districts)

    def test_all_pilot_place_ids_survive_import(self):
        self.rows["aliases"] = read_json(SEED / "aliases.json")
        self.rows["markets"] = []
        self.rows["districts"] = []
        pilot = Coverage(ROOT)
        for kind, entities in (("district", pilot.districts.values()), ("market", pilot.markets.values())):
            for row in entities:
                if kind == "district":
                    state_id = row["stateId"]
                    source = [pilot.states[state_id]["sourceLabel"], row["sourceLabel"]]
                    table = self.rows["districts"]
                    extra = {}
                else:
                    source = row["sourceTuple"]
                    state_id = pilot.states_by_label[source[0]]["id"]
                    extra = {"channel": row["channel"], "displayDistrictId": row["displayDistrictId"]}
                    table = self.rows["markets"]
                table.append(dict(id=row["id"], names=row["names"], stateId=state_id, succession=None, **extra))
                self.rows["aliases"].append(dict(id="alias-" + row["id"], kind=kind, entityId=row["id"],
                                                 sourceTuple=source, feed="daily", decision="identity",
                                                 effectiveFrom=DAY.isoformat(), effectiveUntil=None,
                                                 evidence=f"config/geo/{kind}s.json"))
        self.rows["commodities"] = read_json(SEED / "commodities.json")
        registry = self.load()
        for row in self.rows["aliases"]:
            if row["kind"] != "state":
                resolve = registry.resolve_district if row["kind"] == "district" else registry.resolve_market
                self.assertEqual(resolve(tuple(row["sourceTuple"]), **CONTEXT).entity_id, row["entityId"])
        ahmedgarh = registry.resolve_market(("Punjab", "Sangrur", "Ahmedgarh APMC"), **CONTEXT)
        self.assertEqual(registry.markets[ahmedgarh.entity_id]["displayDistrictId"], "pb-malerkotla")
        self.assertEqual((len(registry.districts), len(registry.markets)), (125, 268))

    def test_rename_date_boundaries(self):
        reg = self.load()
        for day, old, new in [(1, MAIHAR, None), (2, None, MAIHAR), (3, None, MAIHAR)]:
            context = {"feed": "daily", "on": date(2026, 12, day)}
            self.assertEqual(reg.resolve_market((*PREFIX, "Maihar APMC"), **context).entity_id, old)
            self.assertEqual(reg.resolve_market((*PREFIX, "Renamed APMC"), **context).entity_id, new)
        for source in [(*PREFIX, "maihar APMC"), (*PREFIX, "Maihar APMC "), ("Punjab", *PREFIX[1:], "Maihar APMC")]:
            self.assertEqual(reg.resolve_market(source, **CONTEXT).reason_code, "unknown_market")
        self.assertEqual(reg.resolve_market((*PREFIX, "Maihar APMC"), feed="historical", on=DAY).reason_code,
                         "unknown_market")

    def test_split_keeps_separate_successors(self):
        reg = self.load()
        context = {"feed": "daily", "on": date(2026, 12, 5)}
        self.assertEqual(reg.resolve_market((*PREFIX, "Renamed APMC"), **context).reason_code, "unknown_market")
        for label in ("east", "west"):
            result = reg.resolve_market((*PREFIX, label), **context)
            self.assertEqual(result.entity_id, "mp-maihar-" + label)
            self.assertEqual(reg.markets[result.entity_id]["succession"]["predecessorIds"], [MAIHAR])

    def test_market_succession_requires_predecessor_alias_closure(self):
        events = self.rows["aliases"]
        retirement = next(row for row in events if row.get("retires") == "market-renamed")
        events.remove(retirement)
        successor = self.rows["markets"][2]["succession"]
        for kind, parents in (("split", [MAIHAR]), ("changed_premises", [MAIHAR]),
                              ("merge", [MAIHAR, "mp-pending-1"])):
            with self.subTest(kind=kind), patch.dict(successor, kind=kind, predecessorIds=parents):
                self.invalid("predecessor_alias_open")
        events.append(retirement)
        with patch.dict(successor, kind="merge", predecessorIds=[MAIHAR, "mp-pending-1"]):
            self.invalid("predecessor_alias_open")

    def test_market_succession_closes_all_feeds_on_move_day(self):
        events = self.rows["aliases"]
        events.extend([
            dict(self.alias("daily-mp"), id="historical-mp", feed="historical"),
            dict(self.alias("market-renamed"), id="historical-maihar", feed="historical"),
        ])
        retirement = dict(retires="historical-maihar", effectiveUntil="2026-12-06", evidence="Synthetic move")
        events.append(retirement)
        self.invalid("predecessor_alias_open")
        retirement["effectiveUntil"] = "2026-12-05"
        reg = self.load()
        before, move = date(2026, 12, 4), date(2026, 12, 5)
        for feed in ("daily", "historical"):
            self.assertEqual(reg.resolve_market((*PREFIX, "Renamed APMC"), feed=feed, on=before).entity_id, MAIHAR)
            self.assertEqual(reg.resolve_market((*PREFIX, "Renamed APMC"), feed=feed, on=move).reason_code,
                             "unknown_market")
        self.assertEqual(reg.market_fee(MAIHAR, on=before)["feePct"], 0)
        self.assertIsNone(reg.market_fee(MAIHAR, on=move)["feePct"])
        for day, comparable in ((before, True), (move, False)):
            result = reg.resolve_commodity("Market only", state_id="mp", market_id=MAIHAR, feed="daily", on=day)
            self.assertEqual(result.comparable, comparable)

    def test_overlapping_aliases(self):
        self.rows["aliases"].append(dict(self.alias("daily-mp"), id="duplicate", effectiveFrom="2026-12-01"))
        self.invalid("overlapping_alias")

    def test_tuple_maps_to_two_ids(self):
        self.alias("market-west")["sourceTuple"] = self.alias("market-east")["sourceTuple"]
        self.invalid("overlapping_alias")

    def test_ambiguous_state_across_feeds(self):
        self.rows["aliases"].append(dict(self.alias("daily-mp"), id="historical-state", feed="historical",
                                         entityId="pb"))
        self.invalid("ambiguous_state_label")

    def test_alias_state_must_cover_entire_interval(self):
        self.alias("daily-mp")["effectiveUntil"] = "2026-12-02"
        self.invalid("alias_state_mismatch")

    def test_ambiguous_place_has_distinct_pending_record(self):
        reg = self.load()
        unknown = reg.resolve_market((*PREFIX, "Unseen"), **CONTEXT)
        ambiguous = reg.resolve_market((*PREFIX, "Unresolved"), **CONTEXT)
        self.assertIsNone(unknown.entity_id)
        self.assertIsNone(ambiguous.entity_id)
        self.assertEqual((ambiguous.pending.entity_id, ambiguous.reason_code), ("mp-pending-1", "ambiguous_market"))
        self.assertEqual(reg.pending, {unknown.pending, ambiguous.pending})
        self.alias("pending-one").update(entityId=MAIHAR, effectiveUntil="2026-12-05")
        self.invalid("pending_identity_reused")

    def test_pending_id_cannot_be_shared_by_distinct_tuples(self):
        events = self.rows["aliases"]
        original = self.alias("pending-one")
        other = dict(original, id="pending-two", sourceTuple=[*PREFIX, "Another unresolved"])
        events.append(other)
        self.invalid("pending_identity_reused")
        original["effectiveUntil"] = "2026-12-01"
        other["effectiveFrom"] = "2026-12-01"
        self.invalid("pending_identity_reused")
        confirmed = dict(original, id="confirmed-one", decision="identity",
                         effectiveFrom="2026-12-01", effectiveUntil=None)
        events.insert(-1, confirmed)
        other["decision"] = "rename"
        reg = self.load()
        self.assertEqual(reg.resolve_market(tuple(other["sourceTuple"]), feed="daily",
                                            on=date(2026, 12, 1)).entity_id, original["entityId"])

    def test_same_pending_tuple_can_use_one_id_in_both_feeds(self):
        original = self.alias("pending-one")
        self.rows["aliases"].extend([
            dict(self.alias("daily-mp"), id="historical-mp", feed="historical"),
            dict(original, id="historical-pending", feed="historical"),
        ])
        reg = self.load()
        for feed in ("daily", "historical"):
            result = reg.resolve_market(tuple(original["sourceTuple"]), feed=feed, on=DAY)
            self.assertIsNone(result.entity_id)
            self.assertEqual(result.pending.entity_id, original["entityId"])
        self.alias("historical-pending")["sourceTuple"] = [*PREFIX, "Other spelling"]
        self.invalid("pending_identity_reused")

    def test_pending_place_preserves_only_the_exact_dated_reviewed_state(self):
        self.rows["states"].append(dict(self.rows["states"][0], id="synthetic", adminCode="IN-ZZ"))
        self.rows["aliases"].append(dict(self.alias("daily-mp"), id="pending-state", decision="pending",
                                         sourceTuple=["Synthetic state"], entityId="synthetic"))
        self.rows["districts"].append(dict(self.rows["districts"][0], id="mp-pending-district"))
        self.rows["aliases"].append(dict(self.alias("district-maihar"), id="pending-district",
                                         decision="pending", entityId="mp-pending-district",
                                         sourceTuple=[PREFIX[0], "Unresolved"]))
        reg = self.load()
        for resolve, source, reason in (
            (reg.resolve_market, (*PREFIX, "Unresolved"), "ambiguous_market"),
            (reg.resolve_market, (*PREFIX, "Unseen"), "unknown_market"),
            (reg.resolve_district, (PREFIX[0], "Unresolved"), "ambiguous_district"),
            (reg.resolve_district, (PREFIX[0], "Unseen"), "unknown_district"),
        ):
            with self.subTest(source=source):
                result = resolve(source, **CONTEXT)
                self.assertIsNone(result.entity_id)
                self.assertEqual((result.reason_code, result.pending.state_id), (reason, "mp"))
                self.assertIsNone(resolve(source, feed="historical", on=DAY).pending.state_id)
                self.assertIsNone(resolve(source, feed="daily", on=date(2026, 11, 28)).pending.state_id)
                for label in ("madhya pradesh", "Synthetic state"):
                    self.assertIsNone(resolve((label, *source[1:]), **CONTEXT).pending.state_id)
        self.assertFalse(any(record.kind == "state" for record in reg.pending))

    def test_unencodable_registry_text_reports_affected_file(self):
        pending = self.alias("pending-one")
        for row, field, value, filename in (
            (pending, "sourceTuple", [*PREFIX, "\ud800"], "aliases.json"),
            (self.rows["states"][0], "locales", {"\udfff": {}}, "states.json"),
        ):
            with self.subTest(file=filename), patch.dict(row, {field: value}):
                with self.assertRaises(RegistryError) as caught:
                    self.load(ensure_ascii=True)
                self.assertEqual(caught.exception.code, "unencodable_registry_text")
                self.assertIn(filename, str(caught.exception))

    def test_lgd_codes_are_optional_and_unique_within_each_table(self):
        states, districts = self.rows["states"], self.rows["districts"]
        states[0]["lgdCode"] = states[1]["lgdCode"] = None
        districts.append(dict(districts[0], id="other-district", stateId="pb", lgdCode=None))
        reg = self.load()
        self.assertIsNone(reg.states[states[0]["id"]]["lgdCode"])
        self.assertIsNone(reg.districts["other-district"]["lgdCode"])
        states[0]["lgdCode"] = districts[0]["lgdCode"] = 23
        reg = self.load()
        self.assertEqual(reg.states[states[0]["id"]]["adminCode"], "IN-MP")
        self.assertEqual(reg.states[states[0]["id"]]["lgdCode"], 23)
        self.assertEqual(reg.districts[districts[0]["id"]]["lgdCode"], 23)
        for table in (states, districts):
            with self.subTest(entity=table[1]["id"]), patch.dict(table[1], lgdCode=23):
                self.invalid("duplicate_lgd_code")

    def test_lgd_code_requires_a_positive_json_integer(self):
        for row in (self.rows["states"][0], self.rows["districts"][0]):
            for code in (0, -1, True, "23", 23.0, []):
                with self.subTest(entity=row["id"], code=code), patch.dict(row, lgdCode=code):
                    self.invalid("invalid_lgd_code")

    def test_code_never_joins_labels(self):
        reg = self.load()
        for label, code, entity, basis, reason in (
            ("Grain A", "7", "grain-a", COMPARABLE, None), ("Grain A", None, "grain-a", COMPARABLE, None),
            ("Animal B", "7", "animal-b", "excluded", "commodity_excluded"),
            ("Unknown", "7", None, PENDING, "unknown_commodity"),
            ("Grain A", "8", "grain-a", PENDING, "commodity_code_unreviewed"),
        ):
            result = reg.resolve_commodity(label, code=code, state_id="mp", **CONTEXT)
            self.assertEqual((result.entity_id, result.basis, result.reason_code), (entity, basis, reason))

    def test_excluded_requires_reason(self):
        self.crop_source("animal-b")["decisions"][0]["reason"] = None
        self.invalid("missing_exclusion_reason")

    def test_numeric_fee_requires_source_and_date(self):
        mp = next(s for s in self.rows["states"] if s["id"] == "mp")
        for field in ("feeSource", "feeAsOf"):
            with self.subTest(field=field), patch.dict(mp["fee"], {field: None}):
                self.invalid("undated_fee")

    def test_market_fee_override_and_unknown(self):
        markets = self.rows["markets"]
        markets[2]["fee"] = dict(feePct=None, feeAsOf=None, feeSource="Under review")
        markets[3]["fee"] = dict(feePct=1, feeAsOf="2026-12-06", feeSource="Synthetic reviewed override")
        reg = self.load()
        self.assertEqual(reg.market_fee(MAIHAR, on=DAY)["feePct"], 0)
        self.assertIsNone(reg.market_fee("mp-pending-1", on=DAY)["feePct"])
        self.assertIsNone(reg.market_fee("mp-maihar-east", on=date(2026, 12, 6))["feePct"])
        self.assertIsNone(reg.market_fee("mp-maihar-west", on=date(2026, 12, 5))["feePct"])
        self.assertEqual(reg.market_fee("mp-maihar-west", on=date(2026, 12, 6))["feePct"], 1)

    def test_pending_produces_zero_public_rows(self):
        reg = self.load()
        for labels, expected_count in [(["Wheat", "Unknown"], 0), (["Grain A", "Grain A"], 2)]:
            rows = [(label, variety, "Other") for label, variety in zip(labels, ("Other", "other"))]
            admitted = [row for row in rows if reg.resolve_commodity(row[0], state_id="mp", **CONTEXT).comparable]
            self.assertEqual(len(admitted), expected_count)
            if expected_count:
                self.assertEqual(admitted, rows)
        self.assertEqual({r.reason_code for r in reg.pending}, {"unit_pending_review", "unknown_commodity"})

    def test_unit_scope_by_state_and_market(self):
        reg = self.load()
        for label, state, market, expected in (("Grain A", "mp", None, None),
                                               ("Grain A", "pb", None, "outside_reviewed_scope"),
                                               ("Market only", "mp", None, "outside_reviewed_scope"),
                                               ("Market only", "mp", MAIHAR, None),
                                               ("Market only", "pb", MAIHAR, "invalid_market_context")):
            result = reg.resolve_commodity(label, state_id=state, market_id=market, **CONTEXT)
            self.assertEqual((result.comparable, result.reason_code), (expected is None, expected))

    def test_conflicting_scopes_block_load(self):
        decisions = self.crop_source("grain-a")["decisions"]
        decisions.append(dict(decisions[0], basis="excluded", reason="mixed", marketId=MAIHAR))
        self.invalid("conflicting_scopes")
        decisions[-1].update(marketId=None, stateIds=["pb"])
        reg = self.load()
        self.assertEqual(reg.resolve_commodity("Grain A", state_id="pb", **CONTEXT).basis, "excluded")

    def test_copied_reviewed_hindi_rejected(self):
        mp = self.rows["states"][0]
        with patch.dict(mp["names"], {"hi": mp["names"]["en"]}):
            self.invalid("copied_hindi_name")
        mp["locales"] = {"hi-IN": {"name": mp["names"]["en"], "reviewed": True, "evidence": "Synthetic"}}
        self.invalid("copied_hindi_name")

    def test_optional_locale_requires_tag_and_provenance(self):
        entity = self.rows["states"][0]
        pa = {"name": "ਮੱਧ ਪ੍ਰਦੇਸ਼", "evidence": "Synthetic", "reviewed": True}
        entity["locales"] = {"pa-Guru-IN": pa}
        self.assertEqual(self.load().states[entity["id"]]["locales"], entity["locales"])
        with patch.dict(pa, evidence=None):
            self.invalid("invalid_string")
        entity["locales"] = {"pa_Guru": pa}
        self.invalid("invalid_locale")

    def test_duplicate_ids(self):
        self.rows["states"].append(deepcopy(self.rows["states"][0]))
        self.invalid("duplicate_id")

    def test_dangling_references(self):
        for entry, key in [(self.alias("district-maihar"), "entityId"), (self.rows["markets"][0], "displayDistrictId"),
                           (self.crop_source("market-only")["decisions"][0], "marketId")]:
            with self.subTest(key=key), patch.dict(entry, {key: "unknown"}):
                self.invalid("dangling_reference")

    def test_append_only_upgrade(self):
        previous = self.load()
        retirement = dict(retires="daily-pb", effectiveUntil="2026-12-06", evidence="Synthetic")
        self.rows["aliases"].append(retirement)
        self.load().validate_successor(previous)
        self.rows["aliases"].pop()
        self.alias("daily-pb")["evidence"] = "Rewritten"
        with self.assertRaises(RegistryError) as caught:
            self.load().validate_successor(previous)
        self.assertEqual(caught.exception.code, "alias_history_rewritten")
        self.alias("daily-pb")["evidence"] = "data/snapshots/2026-11-29.json"
        self.rows["commodities"].pop()
        with self.assertRaises(RegistryError) as caught:
            self.load().validate_successor(previous)
        self.assertEqual(caught.exception.code, "removed_id")

    def test_previous_commodity_id_cannot_be_reassigned(self):
        previous = self.load()
        grain, animal = self.crop_source("grain-a"), self.crop_source("animal-b")
        grain["label"], animal["label"] = animal["label"], grain["label"]
        with self.assertRaises(RegistryError) as caught:
            self.load().validate_successor(previous)
        self.assertEqual(caught.exception.code, "commodity_identity_rewritten")

    def test_state_and_district_alias_boundaries(self):
        for key, resolver in [("daily-mp", "resolve_state"), ("district-maihar", "resolve_district")]:
            original = self.alias(key)
            source = original["sourceTuple"]
            new_source = [*source[:-1], "Synthetic rename"]
            self.rows["aliases"].append(dict(original, id=key + "-renamed", decision="rename",
                                             effectiveFrom="2026-12-02", sourceTuple=new_source))
            resolve = getattr(self.load(), resolver)
            for day, expected in [(1, None), (2, original["entityId"]), (3, original["entityId"])]:
                value = new_source[0] if resolver == "resolve_state" else tuple(new_source)
                self.assertEqual(resolve(value, feed="daily", on=date(2026, 12, day)).entity_id, expected)

    def test_two_feeds_have_independent_label_reviews(self):
        self.rows["aliases"].append(dict(self.alias("daily-mp"), id="historical-mp", feed="historical"))
        source = deepcopy(self.crop_source("grain-a"))
        source.update(feed="historical", code="007", effectiveFrom="2026-12-01", effectiveUntil="2026-12-03")
        source["decisions"][0]["basis"] = PENDING
        next(row for row in self.rows["commodities"] if row["id"] == "grain-a")["sources"].append(source)
        reg = self.load()
        for day, reason in [(1, "unit_pending_review"), (2, "unit_pending_review"), (3, "unknown_commodity")]:
            result = reg.resolve_commodity("Grain A", code="007", state_id="mp", on=date(2026, 12, day),
                                           feed="historical")
            self.assertEqual(result.reason_code, reason)
            self.assertFalse(result.comparable)
        self.assertTrue(reg.resolve_commodity("Grain A", code="7", state_id="mp", **CONTEXT).comparable)

    def test_inactive_place_withholds_scoped_unit(self):
        reg = self.load()
        result = reg.resolve_commodity("Market only", state_id="mp", market_id=MAIHAR,
                                       feed="daily", on=date(2026, 12, 5))
        self.assertEqual(result.reason_code, "invalid_market_context")
        self.assertIsNone(reg.market_fee(MAIHAR, on=date(2026, 12, 5))["feePct"])
        self.assertEqual(reg.resolve_commodity("Grain A", state_id=None, **CONTEXT).reason_code, "unknown_state")

    def test_rename_requires_existing_identity(self):
        self.alias("district-maihar")["decision"] = "rename"
        self.invalid("rename_without_identity")
