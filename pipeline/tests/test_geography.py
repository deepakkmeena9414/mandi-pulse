import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from pipeline.geography import district_neighbours, district_route, estimated_road_km, haversine_km
from scripts.geo.geocode import Nominatim, match_method, resolve_district, resolve_market


class GeographyMathTests(unittest.TestCase):
    def test_haversine_uses_lon_lat_and_kilometres(self):
        self.assertEqual(haversine_km((75, 30), (75, 30)), 0)
        self.assertAlmostEqual(haversine_km((75, 30), (76, 30)), 96.29746, places=4)
        self.assertAlmostEqual(haversine_km((76, 30), (75, 30)), 96.29746, places=4)

    def test_estimate_is_rounded_one_way(self):
        self.assertEqual(estimated_road_km((75, 30), (76, 30)), 125)
        with patch("pipeline.geography.haversine_km", return_value=5):
            self.assertEqual(estimated_road_km((75, 30), (76, 30)), 7)

    def test_neighbours_are_same_state_anchored_and_within_90_km(self):
        districts = {
            "a": {"anchor": [75, 0], "stateId": "mp"},
            "b": {"anchor": [75.80, 0], "stateId": "mp"},
            "c": {"anchor": [75.82, 0], "stateId": "mp"},
            "d": {"anchor": [75.01, 0], "stateId": "up"},
            "e": {"anchor": None, "stateId": "mp"},
        }
        self.assertEqual(district_neighbours(districts), {
            "a": ["b"], "b": ["a", "c"], "c": ["b"], "d": [], "e": [],
        })

    def test_route_retains_endpoint_precision_and_unknown_distance(self):
        district = {"anchor": [75, 30], "fetchedOn": "2026-11-29"}
        market = {"id": "market", "routePoint": [76, 30], "method": "district_fallback",
                  "routePointFetchedOn": "2026-11-30"}
        self.assertEqual(district_route(district, market), {
            "marketId": "market", "oneWayKm": 125, "method": "estimated", "asOf": "2026-11-30",
            "source": "Great-circle distance × 1.3 to destination district centre fallback",
            "destinationMethod": "district_fallback",
        })
        self.assertEqual(district_route(district, {**market, "routePoint": None}), {
            "marketId": "market", "oneWayKm": None, "method": "unknown", "asOf": None,
            "reason": "coordinates_unavailable", "destinationMethod": "district_fallback",
        })

    def test_near_coincident_points_only_suppress_district_fallback_distances(self):
        district = {"anchor": [75, 30], "fetchedOn": "2026-11-29"}
        market = {"id": "market", "routePoint": [75.006, 30], "routePointFetchedOn": "2026-11-30"}
        fallback = district_route(district, {**market, "method": "district_fallback"})
        self.assertIsNone(fallback["oneWayKm"])
        self.assertEqual(fallback["reason"], "district_fallback_too_close_to_origin")
        precise = district_route(district, {**market, "method": "osm_market"})
        self.assertEqual(precise["oneWayKm"], 1)


class GeocodingTests(unittest.TestCase):
    district = {
        "id": "mp-indore", "sourceLabel": "Indore", "anchor": [75, 30], "state": "Madhya Pradesh",
        "source": "https://www.openstreetmap.org/relation/1", "fetchedOn": "2026-11-29",
        "names": {"en": "Indore", "hi": "इंदौर"},
    }
    market = {"id": "market", "sourceTuple": ["Madhya Pradesh", "Indore", "Example APMC"],
              "names": {"en": "Example", "hi": "Example"}}
    market_result = {
        "lat": "30", "lon": "75.1", "name": "Example Krishi Upaj Mandi", "category": "amenity",
        "type": "marketplace", "display_name": "Example Krishi Upaj Mandi, Madhya Pradesh, India",
        "address": {"country_code": "in", "state": "Madhya Pradesh", "ISO3166-2-lvl4": "IN-MP"},
    }

    def client(self, *results):
        client = Mock(spec=Nominatim)
        client.endpoint = "https://example.invalid/search"
        client.search.side_effect = [(result, "2026-11-30") for result in results]
        return client

    def test_bad_matches_never_become_gates_or_route_endpoints(self):
        cases = {
            "over_60_km_from_district_anchor": {**self.market_result, "lon": "76"},
            "state_mismatch": {**self.market_result, "address": {"state": "Uttar Pradesh", "country_code": "in"}},
            "district_mismatch": {**self.market_result,
                                  "address": {**self.market_result["address"], "state_district": "Dewas"}},
        }
        for reason, result in cases.items():
            with self.subTest(reason=reason):
                row = resolve_market(self.market, self.district, self.client([result], []))
                self.assertEqual(row["reviewReason"], reason)
                self.assertEqual(row["method"], "district_fallback")
                self.assertEqual(row["confidence"], "needs_review")
                self.assertEqual(row["routePoint"], self.district["anchor"])
                self.assertEqual(row["routePointFetchedOn"], self.district["fetchedOn"])
                self.assertIsNone(row["gate"])

    def test_rejected_first_candidate_does_not_prevent_accepting_second(self):
        too_far = {**self.market_result, "lon": "76"}
        client = self.client([too_far], [self.market_result])
        row = resolve_market(self.market, self.district, client)
        self.assertEqual(client.search.call_count, 2)
        self.assertEqual((row["method"], row["gate"]), ("osm_market", [75.1, 30]))
        self.assertIsNone(row["reviewReason"])

    def test_rejected_second_candidate_does_not_discard_accepted_town(self):
        town = {**self.market_result, "name": "Example", "type": "town", "addresstype": "town"}
        too_far = {**self.market_result, "lon": "76"}
        row = resolve_market(self.market, self.district, self.client([town], [too_far]))
        self.assertEqual((row["method"], row["routePoint"]), ("osm_town", [75.1, 30]))
        self.assertIsNone(row["reviewReason"])

    def test_only_market_features_get_gates(self):
        row = resolve_market(self.market, self.district, self.client([self.market_result]))
        self.assertEqual((row["method"], row["gate"]), ("osm_market", [75.1, 30]))
        town = {**self.market_result, "name": "Example", "category": "place", "type": "town", "addresstype": "town"}
        client = self.client([], [town])
        row = resolve_market(self.market, self.district, client)
        self.assertEqual((row["method"], row["gate"], row["routePoint"]), ("osm_town", None, [75.1, 30]))
        self.assertEqual([call.args[0] for call in client.search.call_args_list], [
            "Example mandi, Indore, Madhya Pradesh, India", "Example, Indore, Madhya Pradesh",
        ])
        self.assertIsNone(match_method("Another Example", self.market_result))
        self.assertIsNone(match_method("Example", {**self.market_result, "category": "shop", "type": "greengrocer"}))

    def test_district_search_can_recover_an_unmatched_spelling(self):
        result = {**self.market_result, "name": "Indore", "category": "boundary",
                  "type": "administrative", "addresstype": "state_district", "place_rank": 10}
        client = self.client([], [result])
        resolved = resolve_district({**self.district, "searchLabels": ["Indor", "Indore"]}, client)
        self.assertEqual(resolved["anchor"], [75.1, 30])
        self.assertEqual(resolved["query"], "Indore district, Madhya Pradesh, India")

    def test_reviewed_market_alias_requires_the_pinned_osm_object(self):
        alias = {
            "method": "osm_market", "query": "Grain market, Indore, Madhya Pradesh, India",
            "osmSource": "https://www.openstreetmap.org/node/123",
            "identitySource": "https://example.invalid/market-directory",
        }
        market = {**self.market, "searchOverride": alias}
        result = {**self.market_result, "name": "Grain market", "osm_type": "node"}
        too_far = {**self.market_result, "lon": "76"}
        verified = resolve_market(market, self.district, self.client([too_far], [], [{**result, "osm_id": 123}]))
        self.assertEqual(verified["gate"], [75.1, 30])
        self.assertEqual(verified["identitySource"], alias["identitySource"])
        rejected = resolve_market(market, self.district, self.client([], [], [{**result, "osm_id": 456}]))
        self.assertIsNone(rejected["gate"])
        self.assertEqual(rejected["method"], "district_fallback")

    def test_empty_response_is_cached_across_client_instances(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory)
            response = {"status": 200, "response": [], "fetchedOn": "2026-11-30"}
            with patch.object(Nominatim, "_fetch", return_value=response) as fetch:
                self.assertEqual(Nominatim(cache, online=True).search("Example"), ([], "2026-11-30"))
                fetch.assert_called_once()
            with patch.object(Nominatim, "_fetch", side_effect=AssertionError("Unexpected request")) as fetch:
                self.assertEqual(Nominatim(cache, online=True).search("Example"), ([], "2026-11-30"))
                self.assertEqual(Nominatim(cache, online=False).search("Example"), ([], "2026-11-30"))
                fetch.assert_not_called()
