"""Offline fixtures for the MP-40 handoff and its public-service transport."""

import io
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
from scripts.geo import build_names, enrichment, geocode
from scripts.geo.import_geography import (
    Importer, PilotEvidence, completed_queries,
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

    def test_wikidata_anchor_and_exact_settlement_with_hindi(self):
        self.cache()
        output = self.importer.run()
        district, = output["districts"]
        market, = output["markets"]
        self.assertEqual(district["anchor"]["entityId"], "Q10")
        self.assertEqual(district["anchor"]["coordinates"], [76, 24])
        self.assertEqual(district["anchor"]["codes"]["lgd"], ["101"])
        self.assertEqual(district["names"]["hi"]["text"], "परीक्षण")
        self.assertEqual(district["names"]["hi"]["source"], "wikidata")
        self.assertTrue(district["names"]["hi"]["needsReview"])
        self.assertEqual(market["anchor"]["precision"], "locality")
        self.assertEqual(market["anchor"]["entityId"], "Q30")
        self.assertEqual(market["displayDistrictId"], "test-county")
        self.assertTrue(all(market[key] is None for key in ("gate", "channel", "feePct", "rightToTrade")))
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
        cases = (
            ((SETTLEMENT_ROW, {**SETTLEMENT_ROW, "item": "Q31", "point": None}), "settlement_homonym"),
            (({**SETTLEMENT_ROW, "state": "Q21"},), "state_mismatch"),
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
                self.assertEqual(result["districtFallback"]["entityId"], "Q10")

    def test_override_then_cache_then_wikidata(self):
        self.cache()
        self.assertEqual(self.importer.run()["districts"][0]["anchor"]["source"], "wikidata")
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
        client = enrichment.Requests(path, budget=10)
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
