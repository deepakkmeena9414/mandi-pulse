"""Offline fixtures for the MP-40 handoff and its public-service transport."""

import io
import shutil
import sys
import tempfile
import unittest
from email.message import Message
from hashlib import sha256
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from pipeline.archive import write_json
from pipeline.codec import ROOT, digest, encode, read_json
from pipeline.coverage import Registry
from pipeline.geography import district_neighbours
from scripts.geo import build_names, enrichment, geocode, import_geography
from scripts.geo.import_geography import (
    Importer, MarketName, PilotEvidence, completed_queries, frozen_registry, handoff_digest,
)
from scripts.geo.inventory import AUDIT_INPUTS, INVENTORY, build

DAY = "2026-12-06"
STATE = "Madhya Pradesh"
DISTRICT = (STATE, "Test county")
MARKET = (*DISTRICT, "Test Town APMC")
DISTRICT_ROW = {"item": "Q10", "state": "Q20", "stateIso": "IN-MP", "stateLgd": "23",
                "en": "Test county district", "hi": "परीक्षण", "point": "Point(76 24)", "lgd": "101"}
SETTLEMENT_ROW = {"item": "Q30", "state": "Q20", "district": "Q10", "matched": "Test Town",
                  "en": "Test Town", "hi": "परीक्षण नगर", "point": "Point(76.1 24)"}


def sparql(*rows):
    def binding(key, value):
        if key in {"item", "state", "district"}:
            return {"type": "uri", "value": "http://www.wikidata.org/entity/" + value}
        return {"type": "literal", "value": value}

    return {"results": {"bindings": [{key: binding(key, value) for key, value in row.items()} for row in rows]}}


def snapshot(query, *rows):
    ids = sorted({row[key] for key in ("item", "state", "district") for row in rows if key in row})
    return {"schema": 1, "query": query, "endpoint": enrichment.WDQS, "entityIds": ids,
            "fetchedOn": DAY, "response": sparql(*rows)}


def save(cache, query, *rows):
    key = digest({"endpoint": enrichment.WDQS, "query": query})
    write_json(cache / f"{key}.json", snapshot(query, *rows))


class OfflineCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.scratch = Path(temporary.name)
        for target in ("socket.socket.connect", "socket.socket.connect_ex", "socket.getaddrinfo"):
            guard = patch(target, side_effect=AssertionError("Tests must never use live networking"))
            guard.start()
            self.addCleanup(guard.stop)


class ImportTests(OfflineCase):
    @classmethod
    def setUpClass(cls):
        cls.pilot = PilotEvidence(ROOT)

    def setUp(self):
        super().setUp()
        registry_dir = self.scratch / "registry"
        state_names = {"en": STATE, "hi": "मध्य प्रदेश"}
        fee = {"feePct": None, "feeSource": None, "feeAsOf": None}
        files = {
            "states": [{"id": "mp", "names": state_names, "kind": "state", "adminCode": "IN-MP",
                        "lgdCode": 23, "fee": fee}],
            "districts": [{"id": "test-county", "stateId": "mp", "names": {"en": DISTRICT[-1], "hi": None},
                           "succession": None, "lgdCode": 101}],
            "markets": [],
            "commodities": [],
            "aliases": [
                {"id": f"test-{kind}", "kind": kind, "entityId": entity, "feed": "daily",
                 "sourceTuple": source, "effectiveFrom": DAY, "effectiveUntil": None, "decision": "identity",
                 "evidence": "synthetic fixture"}
                for kind, entity, source in (("state", "mp", (STATE,)), ("district", "test-county", DISTRICT))
            ],
        }
        for name, rows in files.items():
            write_json(registry_dir / f"{name}.json", rows)
        self.registry = Registry(registry_dir)
        self.inventory = {kind: [{"sourceTuple": source, "observations": [
            {"feed": "daily", "arrivalDate": DAY, "rows": 1}]}]
            for kind, source in (("districts", DISTRICT), ("markets", MARKET))}
        self.work = self.scratch / "work"
        self.frozen = self.scratch / "frozen"
        self.importer = Importer(self.inventory, self.registry, self.pilot, {}, {}, self.work, self.frozen)
        self.settlement_query = enrichment.settlement_query("Q10", "Q20", ["Test Town"])

    def cache(self, district=DISTRICT_ROW, markets=(SETTLEMENT_ROW,)):
        save(self.frozen, enrichment.DISTRICT_QUERY, *((district,) if district else ()))
        save(self.frozen, self.settlement_query, *markets)

    def approve_anchor(self, source=DISTRICT, identifier="test-county"):
        self.importer.overrides[source] = {
            "coordinates": [76, 24], "stateId": "mp", "districtId": identifier,
            "evidence": "Synthetic reviewed point", "date": DAY, "entityId": "reviewed-anchor",
            "precision": "district_anchor", "names": {},
        }

    def test_wikidata_candidates_keep_identity_and_hindi(self):
        self.cache()
        output = self.importer.run()
        district, = output["districts"]
        market, = output["markets"]
        self.assertEqual(district["candidate"]["entityId"], "Q10")
        self.assertEqual(district["candidate"]["codes"]["lgd"], ["101"])
        self.assertEqual(district["names"]["hi"]["text"], "परीक्षण")
        self.assertEqual(district["names"]["hi"]["source"], "wikidata")
        self.assertTrue(district["names"]["hi"]["needsReview"])
        self.assertEqual(market["candidate"]["precision"], "locality")
        self.assertEqual(market["candidate"]["entityId"], "Q30")
        self.assertEqual(market["names"]["hi"]["text"], "परीक्षण नगर")
        self.assertEqual(market["displayDistrictId"], "test-county")
        self.assertTrue(all(market[key] is None for key in ("gate", "channel", "feePct", "rightToTrade")))
        self.assertEqual(output["wikidataSettlementCounts"]["candidate"], 1)

        self.approve_anchor()
        output = self.importer.run()
        self.assertEqual(output["markets"][0]["anchor"]["entityId"], "Q30")
        self.assertEqual(output["wikidataSettlementCounts"]["located"], 1)

    def test_district_missing_and_lgd_conflict(self):
        for district, status, reason in ((None, "unresolved", "wikidata_district_not_found"),
                                         ({**DISTRICT_ROW, "lgd": "102"}, "in_review", "district_lgd_mismatch"),
                                         ({**DISTRICT_ROW, "stateIso": "IN-PB"}, "in_review", "state_mismatch")):
            with self.subTest(reason=reason):
                self.cache(district)
                output = self.importer.run()
                row, = output["districts"]
                self.assertEqual((row["anchor"], row["status"], row["reasonCode"]), (None, status, reason))
                self.assertIsNotNone(row["reviewEvidence"])
                self.assertIsNone(output["markets"][0]["anchor"])

    def test_settlement_homonym_mismatch_and_range(self):
        self.approve_anchor()
        cases = (
            ((SETTLEMENT_ROW, {**SETTLEMENT_ROW, "item": "Q31", "point": None}), "settlement_homonym"),
            (({**SETTLEMENT_ROW, "state": "Q21"},), "state_mismatch"),
            ((SETTLEMENT_ROW, {**SETTLEMENT_ROW, "state": "Q21"}), "state_mismatch"),
            (({key: value for key, value in SETTLEMENT_ROW.items() if key != "state"},), "state_mismatch"),
            (({**SETTLEMENT_ROW, "district": "Q11"},), "district_mismatch"),
            (({**SETTLEMENT_ROW, "point": "Point(77 24)"},), "over_60_km_from_district_anchor"),
            (({**SETTLEMENT_ROW, "matched": "test town"},), "wikidata_settlement_not_found"),
        )
        for rows, reason in cases:
            with self.subTest(reason=reason):
                self.cache(markets=tuple({k: v for k, v in row.items() if v is not None} for row in rows))
                result = self.importer.run()["markets"][0]
                self.assertEqual(result["reasonCode"], reason)
                self.assertIsNone(result["anchor"])
                self.assertEqual(result["districtFallback"]["entityId"], "reviewed-anchor")

    def test_override_then_cache_then_wikidata(self):
        self.cache()
        self.assertEqual(self.importer.run()["districts"][0]["candidate"]["source"], "wikidata")
        response = {"lat": "24", "lon": "76.2", "name": "Test county", "osm_type": "relation", "osm_id": 1,
                    "address": {"country_code": "in", "state": STATE}, "place_rank": 10,
                    "category": "boundary", "type": "administrative", "addresstype": "county"}
        query = f"Test county district, {STATE}, India"
        with patch.dict(self.pilot.cache, {query: ({"response": [response], "fetchedOn": DAY}, "test")}):
            self.assertEqual(self.importer.run()["districts"][0]["reasonCode"],
                             "nominatim_cached_uniqueness_unconfirmed")
            self.importer.overrides[DISTRICT] = {
                "coordinates": [76.3, 24], "stateId": "mp", "districtId": "test-county",
                "evidence": "synthetic reviewer", "date": DAY, "entityId": "test-override",
                "precision": "district_anchor", "names": {"en": "Test county", "hi": "परीक्षण"},
            }
            row = self.importer.run()["districts"][0]
            self.assertEqual(row["anchor"]["source"], "reviewed_override")
            self.assertFalse(row["names"]["hi"]["needsReview"])
            self.importer.overrides[DISTRICT]["coordinates"] = None
            self.assertEqual(self.importer.run()["districts"][0]["reasonCode"], "reviewed_override_null")

    def test_pilot_accepted_cache_beats_wikidata(self):
        self.cache(district={**DISTRICT_ROW, "en": "Indore district", "lgd": "1"})
        self.inventory["districts"][0]["sourceTuple"] = (STATE, "Indore")
        self.inventory["markets"] = []
        district, = self.importer.run()["districts"]
        self.assertEqual(district["anchor"]["source"], "nominatim")
        self.assertEqual(district["names"]["hi"]["source"], "reviewed_override")

    def test_cached_negative_blocks_lower_sources_and_requests(self):
        self.cache()
        query = f"Test Town mandi, Test county, {STATE}, India"
        transport = Mock()
        with patch.dict(self.pilot.cache, {query: ({"response": [], "fetchedOn": DAY}, "test")}):
            output = self.importer.run(transport)
        transport.fetch.assert_not_called()
        self.assertEqual(output["settlementBatches"], 0)
        self.assertEqual(output["markets"][0]["reasonCode"], "nominatim_cached_negative")

    def test_offline_replay_identical_and_negative_is_cached(self):
        transport = Mock()
        transport.fetch.side_effect = [sparql(DISTRICT_ROW), sparql()]
        online = self.importer.run(transport)
        self.assertEqual(transport.fetch.call_count, 2)
        transport.reset_mock()
        self.assertEqual(encode(self.importer.run()), encode(online))
        self.assertEqual(encode(self.importer.run(transport)), encode(online))
        transport.fetch.assert_not_called()
        self.assertEqual(online["markets"][0]["reasonCode"], "wikidata_settlement_not_found")

    def test_owner_fallback_requires_wikidata_evidence_and_replays_offline(self):
        self.approve_anchor()
        transport = Mock()
        self.importer.allowlist[MARKET] = {"evidence": "synthetic owner approval"}
        save(self.frozen, enrichment.DISTRICT_QUERY, DISTRICT_ROW)
        self.assertEqual(self.importer.run()["markets"][0]["reasonCode"], "wikidata_settlement_cache_missing")
        save(self.frozen, self.settlement_query)
        self.assertEqual(self.importer.run()["markets"][0]["reasonCode"], "wikidata_settlement_not_found")
        transport.fetch.return_value = [{"lon": "76.1", "lat": "24", "name": "Test Town", "osm_type": "node",
                                         "osm_id": 30, "addresstype": "town", "address": {
                                             "country_code": "in", "state": STATE, "state_district": "Test county",
                                         }}]
        outcome = self.importer.run(transport, allow_nominatim=True)
        transport.fetch.assert_called_once()
        self.assertEqual(outcome["markets"][0]["anchor"]["source"], "nominatim")
        self.assertEqual(encode(outcome), encode(self.importer.run()))

    def test_large_district_is_queried_in_two_batches(self):
        save(self.frozen, enrichment.DISTRICT_QUERY, DISTRICT_ROW)
        observations = self.inventory["markets"][0]["observations"]
        self.inventory["markets"] = [{"sourceTuple": (*DISTRICT, f"Place {number:02} APMC"),
                                      "observations": observations} for number in range(17)]
        transport = Mock()
        transport.fetch.return_value = sparql()
        output = self.importer.run(transport, sample_districts=["Q10"])
        self.assertEqual(transport.fetch.call_count, 2)
        self.assertEqual(output["settlementBatches"], 2)
        self.assertEqual(output["wikidataSettlementCounts"]["unresolved"], 17)
        self.assertEqual(encode(output), encode(self.importer.run()))

    def test_retired_registry_alias_cannot_revive_pilot_market(self):
        source = (STATE, "Indore", "Indore APMC")
        prior = self.pilot.markets[source]
        registry_dir = self.scratch / "registry"
        write_json(registry_dir / "districts.json", [
            {"id": prior["displayDistrictId"], "stateId": "mp",
             "names": {"en": "Indore", "hi": None}, "succession": None},
        ])
        original = {"id": prior["id"], "stateId": "mp", "displayDistrictId": prior["displayDistrictId"],
                    "names": {"en": "Indore", "hi": None}, "channel": None, "succession": None}
        successor = {**original, "id": "indore-new-premises", "succession": {
            "kind": "changed_premises", "predecessorIds": [prior["id"]],
            "effectiveFrom": DAY, "evidence": "synthetic change of premises",
        }}
        write_json(registry_dir / "markets.json", [original, successor])
        aliases = read_json(registry_dir / "aliases.json")
        aliases[0]["effectiveFrom"] = "2026-12-01"
        aliases[1:] = [
            {"id": label, "kind": "market", "entityId": identity, "feed": "daily", "sourceTuple": spelling,
             "effectiveFrom": start, "effectiveUntil": None, "decision": "identity", "evidence": "fixture"}
            for label, identity, spelling, start in (
                ("old-market", prior["id"], source, "2026-12-01"),
                ("new-market", successor["id"], (*source[:2], "Indore New APMC"), DAY),
            )
        ]
        aliases.insert(2, {"retires": "old-market", "effectiveUntil": DAY, "evidence": "fixture"})
        write_json(registry_dir / "aliases.json", aliases)
        self.importer.registry = Registry(registry_dir)
        self.inventory["districts"][0]["sourceTuple"] = source[:2]
        self.inventory["markets"][0]["sourceTuple"] = source
        before = self.inventory["markets"][0]["observations"][0]
        before["arrivalDate"] = "2026-12-05"
        self.assertEqual(self.importer.run()["markets"][0]["anchor"]["entityId"],
                         prior["source"].rsplit("org/", 1)[-1])
        before["arrivalDate"] = DAY
        result, = self.importer.run()["markets"]
        self.assertEqual((result["entityId"], result["anchor"], result["districtFallback"]),
                         (None, None, None))
        self.assertEqual(result["reasonCode"], "registry_binding_missing_for_observation")

    def test_display_district_resolves_by_id_without_source_tuple(self):
        source = ("Punjab", "Sangrur", "Ahmedgarh APMC")
        self.importer.registry = Registry(ROOT / "config/registry")
        self.inventory["districts"] = []
        self.inventory["markets"][0]["sourceTuple"] = source
        result, = self.importer.run()["markets"]
        self.assertEqual(result["sourceTuple"], source)
        self.assertEqual(result["displayDistrictId"], "pb-malerkotla")
        self.assertEqual(result["status"], "located")
        self.assertEqual(result["anchor"]["source"], "nominatim")
        self.assertIsNone(result["districtFallback"])
        prior = self.pilot.markets[source]
        negative = {**prior, "method": "district_fallback", "reviewReason": None}
        with patch.dict(self.pilot.markets, {source: negative}):
            fallback, = self.importer.run()["markets"]
        self.assertIsNone(fallback["anchor"])
        self.assertIsNotNone(fallback["districtFallback"])

    def test_rejected_nominatim_results_keep_review_evidence(self):
        self.cache(markets=())
        self.importer.allowlist[MARKET] = {"evidence": "synthetic owner approval"}
        town = {"lat": "24", "lon": "76.1", "osm_type": "node", "osm_id": 30,
                "address": {"country_code": "in", "state": "Punjab"}}
        for rows, reason, ids in (
            ([town], "state_mismatch", ("node/30",)),
            ([town, {**town, "osm_type": "way", "osm_id": 31}],
             "nominatim_multiple_candidates", ("node/30", "way/31")),
        ):
            with self.subTest(reason=reason), patch(
                "scripts.geo.import_geography.nominatim_fallback", return_value=(rows, DAY, "saved-key"),
            ):
                queue = self.importer.run()["reviewQueue"]
                row = next(row for row in queue if row["sourceTuple"] == MARKET)
                self.assertIn(reason, row["reasons"])
                self.assertEqual(row["evidence"]["cacheKey"], "saved-key")
                self.assertEqual(row["evidence"]["date"], DAY)
                self.assertEqual(row["candidateIds"], ids)

    def test_unbound_district_aliases_yield_only_dependent_candidates(self):
        registry_dir = self.scratch / "registry"
        write_json(registry_dir / "aliases.json", read_json(registry_dir / "aliases.json")[:1])
        self.importer.registry = Registry(registry_dir)
        source = (STATE, "Other spelling")
        self.inventory["districts"].append({**self.inventory["districts"][0], "sourceTuple": source})
        self.cache(district={**DISTRICT_ROW, "alias": source[1], "census2011": "901"})
        output = self.importer.run()
        for row in output["districts"]:
            self.assertEqual((row["status"], row["entityId"], row["anchor"]), ("candidate", None, None))
            candidate = row["candidate"]
            self.assertEqual(candidate["entityId"], "Q10")
            self.assertEqual(candidate["coordinates"], [76, 24])
            self.assertEqual(candidate["codes"]["lgd"], ["101"])
            self.assertEqual(candidate["codes"]["census2011"], ["901"])
            self.assertEqual(row["names"]["hi"]["source"], "wikidata")
            self.assertEqual(row["names"]["en"]["evidence"]["entityId"], "Q10")
            self.assertEqual(candidate["matchMethod"],
                             "exact_source_alias" if row["sourceTuple"] == source else "exact_source_label")
            self.assertEqual(candidate["otherSourceTuples"], [DISTRICT if row["sourceTuple"] == source else source])
        market, = output["markets"]
        self.assertEqual((market["status"], market["entityId"], market["anchor"], market["districtFallback"]),
                         ("candidate", None, None, None))
        self.assertEqual(market["candidate"]["entityId"], "Q30")
        self.assertEqual(market["dependsOnDistrictCandidate"]["entityId"], "Q10")
        self.assertEqual(market["dependsOnDistrictCandidate"]["sourceTuple"], DISTRICT)
        save(self.frozen, enrichment.DISTRICT_QUERY, DISTRICT_ROW, {**DISTRICT_ROW, "item": "Q11"})
        district = next(row for row in self.importer.run()["districts"] if row["sourceTuple"] == DISTRICT)
        self.assertEqual(district["reasonCode"], "district_homonym")
        self.assertEqual(district["candidateIds"], ("Q10", "Q11"))
        save(self.frozen, enrichment.DISTRICT_QUERY, {k: v for k, v in DISTRICT_ROW.items() if k != "point"})
        district = next(row for row in self.importer.run()["districts"] if row["sourceTuple"] == DISTRICT)
        self.assertEqual(district["status"], "candidate")
        self.assertIsNone(district["candidate"]["coordinates"])
        self.assertIsNone(self.importer.run()["markets"][0]["anchor"])

    def test_market_descriptors_preserve_source_and_review_place_qualifiers(self):
        self.approve_anchor()
        spellings = {
            "Test Town Market (Uzhavar Sandhai )": "Uzhavar Sandhai ",
            "Test Town APMC (F&V)": "F&V",
            "Test Town (Grain)": "Grain",
            "Test Town (Rythu Bazar)": "Rythu Bazar",
            "Test Town Market": None,
            "Test Town APMC (Subhashgram)": None,
            "Test Town Market (Kakinada Rural)": None,
            "Test Town (Ambedkar Nagar)": None,
            "Test Town (Dharashiv)": None,
        }
        self.inventory["markets"] = [{**self.inventory["markets"][0], "sourceTuple": (*DISTRICT, label)}
                                     for label in spellings]
        self.cache()
        output = self.importer.run()
        for row in output["markets"]:
            label = row["sourceTuple"][-1]
            self.assertEqual(row["sourceDeclaredDescriptors"], [spellings[label]] if spellings[label] else [])
            if "(" in label and spellings[label] is None:
                self.assertEqual((row["status"], row["reasonCode"]), ("in_review", "market_place_qualifier"))
                self.assertIsNone(row["anchor"])
            else:
                self.assertEqual(row["anchor"]["entityId"], "Q30")
            self.assertIsNone(row["channel"])
        self.assertEqual(output["marketNameRules"]["review_brackets"], 4)

    def test_state_batches_share_capacity_across_small_districts(self):
        registry_dir = self.scratch / "registry"
        aliases = read_json(registry_dir / "aliases.json")[:1]
        rows, districts, markets, entities = [], [], [], []
        for number in range(10):
            district = (STATE, f"Fixture {number}")
            districts.append({**self.inventory["districts"][0], "sourceTuple": district})
            markets.append({**self.inventory["markets"][0], "sourceTuple": (*district, "Test Town APMC")})
            rows.append({**DISTRICT_ROW, "en": district[1], "item": f"Q10{number}"})
            identity = f"fixture-{number}"
            self.approve_anchor(district, identity)
            entities.append({"id": identity, "stateId": "mp", "names": {"en": district[1], "hi": None},
                             "succession": None})
            aliases.append({**aliases[0], "id": f"alias-{number}", "kind": "district",
                            "entityId": identity, "sourceTuple": district})
        write_json(registry_dir / "districts.json", entities)
        write_json(registry_dir / "aliases.json", aliases)
        self.importer.registry = Registry(registry_dir)
        self.inventory.update(districts=districts, markets=markets)
        save(self.frozen, enrichment.DISTRICT_QUERY, *rows)
        transport = Mock()
        transport.fetch.return_value = sparql(*(
            {**SETTLEMENT_ROW, "district": row["item"], "item": f"Q30{number}"}
            for number, row in enumerate(rows)
        ))
        output = self.importer.run(transport)
        self.assertEqual(output["settlementBatches"], 1)
        transport.fetch.assert_called_once()
        for number, (row, market) in enumerate(zip(rows, output["markets"])):
            self.assertIn(f"wd%3A{row['item']}", transport.fetch.call_args.args[0])
            self.assertEqual(market["anchor"]["entityId"], f"Q30{number}")

    def test_pilot_accuracy_preserves_reviewed_point_and_reports_outlier(self):
        source = (STATE, "Indore", "Indore APMC")
        self.importer.registry = self.mp40_registry()
        self.inventory["districts"][0]["sourceTuple"] = source[:2]
        self.inventory["markets"][0]["sourceTuple"] = source
        self.cache(district={**DISTRICT_ROW, "en": "Indore district", "point": "Point(75.868 22.72)"})
        query = enrichment.settlement_query("Q10", "Q20", ["Indore"])
        save(self.frozen, query, {**SETTLEMENT_ROW, "matched": "Indore", "point": "Point(76.1 22.72)"})
        output = self.importer.run()
        market, = output["markets"]
        self.assertEqual(market["anchor"]["source"], "nominatim")
        accuracy = output["pilotAccuracy"]
        self.assertEqual(accuracy["pairedMarkets"], 1)
        self.assertGreater(accuracy["maxKm"], 10)
        self.assertEqual(accuracy["medianKm"], accuracy["p90Km"])
        outlier, = accuracy["above10Km"]
        self.assertEqual(outlier["sourceTuple"], source)
        self.assertEqual(outlier["wikidataEntityId"], "Q30")
        self.assertEqual(outlier["distanceKm"], accuracy["maxKm"])

    def test_default_geography_command_replays_frozen_mp40_registry(self):
        output = self.scratch / "handoff.json"
        with patch.object(sys, "argv", ["scripts.geo.import_geography", "--output", str(output)]):
            import_geography.main()
        result = read_json(output)
        evidence = read_json(ROOT / "data/geo/import-evidence-2026-12-06.json")
        self.assertEqual(handoff_digest(result), evidence["offlineHandoffSha256"])
        self.assertEqual(result["registryRevision"], self.mp40_registry().revision)
        district = next(row for row in result["districts"] if row["sourceTuple"] == ["Tamil Nadu", "Coimbatore"])
        self.assertIsNone(district["anchor"])

    def test_registry_district_binding_cannot_promote_candidate_point(self):
        self.cache()
        output = self.importer.run()
        district, = output["districts"]
        market, = output["markets"]
        self.assertEqual(district["entityId"], "test-county")
        self.assertIsNone(district["anchor"])
        self.assertEqual(district["candidate"]["entityId"], "Q10")
        self.assertIsNone(market["anchor"])
        self.assertIsNone(market["districtFallback"])

    def test_frozen_national_district_capture_replays_without_work_cache(self):
        self.importer.frozen = ROOT / "data/geo/wikidata"
        self.importer.inventory = read_json(INVENTORY)
        self.importer.registry = self.mp40_registry()
        result = self.importer.run()
        self.assertIsNotNone(result["wikidataDistrictCapture"])
        self.assertGreater(result["wikidataDistrictCounts"]["Tamil Nadu"]["candidate"], 0)
        self.assertGreater(result["wikidataDistrictCounts"]["Maharashtra"]["candidate"], 0)
        encoded = encode(result)
        self.assertEqual(encoded, encode(self.importer.run()))
        evidence = read_json(ROOT / "data/geo/import-evidence-2026-12-06.json")
        self.assertEqual(handoff_digest(result), evidence["offlineHandoffSha256"])
        self.assertEqual(result["settlementBatches"] + 1, evidence["requestPlan"]["totalRequests"])
        self.assertTrue(all(market["anchor"] is None and market["districtFallback"] is None
                            for market in result["markets"] if "dependsOnDistrictCandidate" in market))

    def mp40_registry(self):
        staging = self.scratch / "mp40-registry"
        (staging / "census").mkdir(parents=True)
        shutil.copyfile(ROOT / "config/registry/census/owner-review.csv", staging / "census/owner-review.csv")
        frozen = frozen_registry()
        for name in ("states", "commodities", "districts", "markets"):
            write_json(staging / f"{name}.json", list(getattr(frozen, name).values()))
        write_json(staging / "aliases.json", frozen._alias_log)
        registry = Registry(staging)
        self.assertEqual(registry.revision, "b3f25b1d7f887fc8547b06b088fbf4c6072f858b038e9aada0bf1872b92cba47")
        return registry

    def test_frozen_pin_ignores_unrelated_registry_changes(self):
        self.mp40_registry()
        registry_dir = self.scratch / "mp40-registry"
        self.importer.frozen = ROOT / "data/geo/wikidata"
        self.importer.inventory = read_json(INVENTORY)
        self.importer.registry = Registry(registry_dir)
        original_revision = self.importer.registry.revision
        evidence = read_json(ROOT / "data/geo/import-evidence-2026-12-06.json")

        commodities = read_json(registry_dir / "commodities.json")
        decision = next(decision for crop in commodities for source in crop["sources"]
                        for decision in source["decisions"] if decision["basis"] == "excluded")
        decision.update(basis="pending_review", reason="Synthetic review change")
        states = read_json(registry_dir / "states.json")
        delhi = next(state for state in states if state["id"] == "dl")
        delhi["names"]["en"] = "Synthetic Delhi display name"
        for relative, contents, changes_revision in (
            ("commodities.json", encode(commodities), True),
            ("census/owner-review.csv", b"synthetic,census\n", False),
            ("states.json", encode(states), True),
        ):
            with self.subTest(file=relative):
                path = registry_dir / relative
                original = path.read_bytes()
                path.write_bytes(contents)
                try:
                    self.importer.registry = Registry(registry_dir)
                    result = self.importer.run()
                finally:
                    path.write_bytes(original)
                self.assertEqual(result["registryRevision"] != original_revision, changes_revision)
                self.assertEqual(handoff_digest(result), evidence["offlineHandoffSha256"])

    def test_pin_detects_matching_changes_in_copied_registry(self):
        registry_dir = self.scratch / "changed-registry"
        shutil.copytree(self.scratch / "registry", registry_dir)
        districts = read_json(registry_dir / "districts.json")
        districts[0]["names"]["en"] = "First display name"
        write_json(registry_dir / "districts.json", districts)
        save(self.frozen, enrichment.DISTRICT_QUERY,
             {**DISTRICT_ROW, "en": "First display name"},
             {**DISTRICT_ROW, "en": "Second display name", "item": "Q11"})
        self.importer.registry = Registry(registry_dir)
        original = self.importer.run()
        self.assertEqual(original["settlementBatches"], 1)
        override = {
            "coordinates": [76.3, 24], "stateId": "mp", "districtId": "test-county",
            "evidence": "synthetic reviewer", "date": DAY, "entityId": "test-override",
            "precision": "district_anchor", "names": {"en": "Test county", "hi": "परीक्षण"},
        }
        with patch.dict(self.importer.overrides, {DISTRICT: override}):
            original_with_override = self.importer.run()

        districts[0]["names"]["en"] = "Second display name"
        write_json(registry_dir / "districts.json", districts)
        self.importer.registry = Registry(registry_dir)
        changed = self.importer.run()
        self.assertNotEqual(original["matchingSha256"], changed["matchingSha256"])
        self.assertEqual(changed["districts"][0]["candidate"]["entityId"], "Q11")
        self.assertIsNone(changed["districts"][0]["anchor"])
        self.assertNotEqual(handoff_digest(original), handoff_digest(changed))

        # The reviewed anchor masks the changed Wikidata match in the published rows.
        with patch.dict(self.importer.overrides, {DISTRICT: override}):
            changed_with_override = self.importer.run()
        self.assertEqual({**changed_with_override,
                          "registryRevision": original_with_override["registryRevision"],
                          "matchingSha256": original_with_override["matchingSha256"]}, original_with_override)
        self.assertNotEqual(handoff_digest(original_with_override), handoff_digest(changed_with_override))

        # Exercise a market-name change with the same rows, rule counts and batch counts.
        with patch("scripts.geo.import_geography.market_name",
                   return_value=MarketName("Other Town", (), ("APMC",))):
            replanned = self.importer.run()
        self.assertEqual({**replanned, "matchingSha256": changed["matchingSha256"]}, changed)
        self.assertNotEqual(handoff_digest(changed), handoff_digest(replanned))

        write_json(registry_dir / "markets.json", [
            {"id": "test-market", "stateId": "mp", "displayDistrictId": "test-county",
             "names": {"en": "Test Town", "hi": None}, "channel": None, "succession": None},
        ])
        aliases = read_json(registry_dir / "aliases.json")
        aliases.append({**aliases[0], "id": "test-market", "kind": "market",
                        "entityId": "test-market", "sourceTuple": MARKET})
        write_json(registry_dir / "aliases.json", aliases)
        self.importer.registry = Registry(registry_dir)
        bound = self.importer.run()
        self.assertEqual(bound["markets"][0]["entityId"], "test-market")
        self.assertNotEqual(handoff_digest(changed), handoff_digest(bound))

        districts[0]["lgdCode"] = 102
        write_json(registry_dir / "districts.json", districts)
        self.importer.registry = Registry(registry_dir)
        rejected = self.importer.run()
        self.assertEqual(rejected["coverage"][STATE]["districts"]["in_review"], 1)
        self.assertNotEqual(handoff_digest(bound), handoff_digest(rejected))

    def test_ci_discovers_offline_geography_suite(self):
        workflow = (ROOT / ".github/workflows/ci.yml").read_text()
        offline_step = workflow.split("- name: Run offline pipeline and publication tests", 1)[1]
        offline_step = offline_step.split("- name:", 1)[0]
        self.assertIn("          python3 -m unittest discover -s scripts/geo/tests\n", offline_step)

    def test_inventory_and_pilot_byte_identity(self):
        inventory = read_json(INVENTORY)
        self.assertEqual((len(inventory["districts"]), len(inventory["markets"])), (575, 2544))
        for key in ("districts", "markets"):
            self.assertEqual(sum(item["rows"] for row in inventory[key] for item in row["observations"]), 50712)
        if all((ROOT / name).exists() for _, name in AUDIT_INPUTS):
            self.assertEqual(encode(build()), INVENTORY.read_bytes())
        replay = self.scratch / "pilot"
        snapshots = replay / "data/snapshots"
        snapshots.mkdir(parents=True)
        (replay / "config").symlink_to(ROOT / "config")
        for name in ("2026-11-29.json", "2026-11-29-district-adjacency.json"):
            (snapshots / name).symlink_to(ROOT / "data/snapshots" / name)
        district_rows, market_rows = geocode.registry(replay)
        client = geocode.Nominatim(ROOT / "data/geo/cache", online=False)
        districts = {key: geocode.resolve_district(row, client) for key, row in sorted(district_rows.items())}
        neighbours = district_neighbours(districts)
        markets = [geocode.resolve_market(row, districts[row["displayDistrictId"]], client)
                   for _, row in sorted(market_rows.items())]
        self.assertEqual((len(districts), len(markets), client.requests), (125, 268, 0))
        for kind, rows, fingerprint in (
            ("districts", [{**row, "neighbourIds": neighbours[key]} for key, row in districts.items()],
             "afe73301e600bfd9b2c4f49fed2b7ff33498727919cd6732ad5868fffaf3e39c"),
            ("markets", markets, "cb440c5602cc192fe50fe21da5989d52476624ba918f64b3cf216bb414507ae9"),
        ):
            path = self.scratch / f"{kind}.json"
            geocode.write_registry(path, kind, rows)
            self.assertEqual(path.read_bytes(), (ROOT / "config/geo" / path.name).read_bytes())
            self.assertEqual(sha256(path.read_bytes()).hexdigest(), fingerprint)
        self.assertEqual(build_names.build(), read_json(ROOT / "config/geo/names.json"))


class TransportTests(OfflineCase):
    def test_interrupted_batch_resumes_without_repeating_the_request(self):
        work, frozen = self.scratch / "work", self.scratch / "frozen"
        first = Mock()
        first.fetch.return_value = sparql()
        with patch("scripts.geo.import_geography.write_json", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                completed_queries(["first", "second"], work, frozen, first)
        first.fetch.assert_called_once()
        second = Mock()
        second.fetch.return_value = sparql()
        result = completed_queries(["first", "second"], work, frozen, second)
        self.assertEqual(set(result), {"first", "second"})
        second.fetch.assert_called_once()
        self.assertIn("query=second", second.fetch.call_args.args[0])
        self.assertEqual(read_json(work / "cursor.json")["next"], 2)

    def test_403_and_429_stop_and_persist_retry_after(self):
        for status in (403, 429):
            with self.subTest(status=status):
                path = self.scratch / f"{status}.json"
                headers = Message()
                headers["Retry-After"] = "1000"
                client = enrichment.Requests(path, budget=3)
                client.opener = Mock()
                client.opener.open.side_effect = HTTPError(enrichment.WDQS, status, "", headers, io.BytesIO())
                with patch("scripts.geo.enrichment.time.time", return_value=100):
                    with self.assertRaisesRegex(geocode.GeocodeError, f"HTTP {status}"):
                        client.fetch(enrichment.WDQS, accept="application/json")
                    with self.assertRaisesRegex(geocode.GeocodeError, "Service stop"):
                        client.fetch(enrichment.WDQS, accept="application/json")
                    client.resume_blocked = True
                    with self.assertRaisesRegex(geocode.GeocodeError, "cooldown is active"):
                        client.fetch(enrichment.WDQS, accept="application/json")
                client.opener.open.assert_called_once()
                self.assertEqual(read_json(path), {"until": 1100, "status": status, "blocked": True,
                                                   "retryAfter": "1000"})
        self.assertEqual(enrichment.retry_deadline("Thu, 01 Jan 1970 00:02:00 GMT", 100), 120)

    def test_rate_policy_and_bounded_retries(self):
        path = self.scratch / "cooldown.json"
        headers = Message()
        headers["Retry-After"] = "90"
        client = enrichment.Requests(path, budget=10, pause_seconds=60)
        client.opener = Mock()
        client.opener.open.side_effect = [HTTPError(enrichment.WDQS, 503, "", headers, io.BytesIO())
                                          for _ in range(3)]
        pauses = []
        now = 100

        def advance(seconds):
            nonlocal now
            pauses.append(seconds)
            now += seconds

        with patch("scripts.geo.enrichment.time.time", side_effect=lambda: now), patch(
                "scripts.geo.enrichment.time.sleep", side_effect=advance):
            with self.assertRaisesRegex(geocode.GeocodeError, "bounded retries"):
                client.fetch(enrichment.WDQS, accept="application/json")
            client.opener.open.reset_mock(side_effect=True)
            client.opener.open.side_effect = lambda *args, **kwargs: io.BytesIO(b'{}')
            client.fetch(enrichment.WDQS, accept="application/json")
            client.fetch(enrichment.WDQS, accept="application/json")
            self.assertEqual(pauses, [90, 90, 90, 60])
        self.assertEqual(client.opener.open.call_args.args[0].get_header("User-agent"), "geo-import-script/1.0")
        self.assertEqual(client.count, 5)

    def test_settlement_query_exposes_own_state_and_ut_ancestry(self):
        query = enrichment.settlement_query("Q10", "Q20", ["Test Town"])
        self.assertIn("?item wdt:P131+ ?state .", query)
        self.assertIn("?state wdt:P31 ?stateClass .", query)
        self.assertIn("VALUES ?stateClass { wd:Q467745 wd:Q12443800 }", query)
        self.assertNotIn("AS ?state)", query)

    def test_configured_pause_persists_within_request_budget(self):
        path = self.scratch / "cooldown.json"
        self.assertEqual(enrichment.Requests(path, budget=1).pause_seconds, 4)
        client = enrichment.Requests(path, budget=1, pause_seconds=7)
        client.opener = Mock()
        client.opener.open.return_value = io.BytesIO(b"{}")
        with patch("scripts.geo.enrichment.time.time", return_value=100):
            self.assertEqual(client.fetch(enrichment.WDQS, accept="application/json"), {})
            with self.assertRaisesRegex(geocode.GeocodeError, "request budget"):
                client.fetch(enrichment.WDQS, accept="application/json")
        self.assertEqual(read_json(path)["until"], 107)
        client.opener.open.assert_called_once()

    def test_query_deadline_stops_in_place_for_a_smaller_batch(self):
        path = self.scratch / "cooldown.json"
        client = enrichment.Requests(path, budget=3)
        client.opener = Mock()
        client.opener.open.side_effect = TimeoutError
        with patch("scripts.geo.enrichment.time.time", return_value=100), patch(
                "scripts.geo.enrichment.time.sleep", side_effect=AssertionError("No timeout retry")):
            with self.assertRaisesRegex(geocode.GeocodeError, "request timed out"):
                client.fetch(enrichment.WDQS, accept="application/json")
        self.assertEqual(client.count, 1)
        self.assertEqual(read_json(path)["until"], 104)

    def test_query_batch_bound_and_lock(self):
        query = enrichment.settlement_query("Q10", "Q20", ['A" B', "C"])
        self.assertIn('A\\" B', query)
        self.assertIn("wd:Q10", query)
        with self.assertRaises(ValueError):
            enrichment.settlement_query("Q10", "Q20", [str(value) for value in range(17)])
        with geocode.exclusive_run(self.scratch):
            with self.assertRaises(BlockingIOError):
                with geocode.exclusive_run(self.scratch):
                    self.fail("Second run acquired the same lock")


if __name__ == "__main__":
    unittest.main()
