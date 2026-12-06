"""Offline contract checks for MP-41's published data and cache rebuild."""

import csv
import shutil
from collections import Counter
from datetime import date, timedelta
from urllib.parse import urlencode

from pipeline.archive import write_json
from pipeline.codec import ROOT, decode, digest, parse_iso_date, read_json
from pipeline.coverage import Registry, load_coverage
from pipeline.screen import screen
from scripts.geo import enrichment, geocode
from scripts.geo.build_places import ALLOCATION, GEO, REG, REVIEW, ROSTER_FILES, PlaceBuild, binding, build, load_registry, state_aliases
from scripts.geo.import_geography import DistrictScope, WikidataDistricts, legacy_options, market_name
from scripts.geo.inventory import INVENTORY
from scripts.geo.place_evidence import cached_osm, district_identity
from scripts.geo.tests.test_geography_import import DISTRICT_ROW, OfflineCase, SETTLEMENT_ROW, save, snapshot

DAY = date(2026, 12, 6)
MP40 = "b3f25b1d7f887fc8547b06b088fbf4c6072f858b038e9aada0bf1872b92cba47"
COIMBATORE = ("Tamil Nadu", "Coimbatore")
POLLACHI = (*COIMBATORE, "Pollachi(Uzhavar Sandhai )")


def geography(kind):
    data = read_json(ROOT / GEO / f"national-{kind}.json")
    return {tuple(row["sourceTuple"]): row for row in data["rows"]}


class NationalPlaces(OfflineCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = Registry(ROOT / REG)
        cls.inventory = read_json(INVENTORY)
        cls.districts = geography("districts")
        cls.markets = geography("markets")
        cls.roster = {name: read_json(ROOT / REG / f"{name}.json") for name in ROSTER_FILES}

    def previous(self):
        staging = self.scratch / "previous-registry"
        staging.mkdir()
        registry = load_registry(staging, self.roster, [], [], state_aliases(ROOT))
        self.assertEqual(registry.revision, MP40)
        return registry

    def test_inventory_successor_and_pilot_identity(self):
        self.registry.validate_successor(self.previous())
        pilot_districts = read_json(ROOT / GEO / "districts.json")["districts"]
        pilot_markets = read_json(ROOT / GEO / "markets.json")["markets"]
        self.assertEqual((len(pilot_districts), len(pilot_markets)), (125, 268))
        stored = {row["entityId"]: row for row in self.districts.values()}
        for district in pilot_districts:
            row = stored[district["id"]]
            self.assertEqual(row["anchor"]["coordinates"], district["anchor"])
            self.assertEqual(row["anchor"]["date"], district["fetchedOn"])
            self.assertIn(district["id"], self.registry.districts)
        for market in pilot_markets:
            self.assertEqual(self.markets[tuple(market["sourceTuple"])]["entityId"], market["id"])
        self.assertEqual(self.registry.markets["pb-ahmedgarh"]["displayDistrictId"], "pb-malerkotla")
        self.assertEqual(self.markets["Punjab", "Sangrur", "Ahmedgarh APMC"]["displayDistrictId"], "pb-malerkotla")

        for kind, expected_count, data, resolver in (
            ("districts", 575, self.districts, self.registry.resolve_district),
            ("markets", 2544, self.markets, self.registry.resolve_market),
        ):
            inventory = self.inventory[kind]
            self.assertEqual(len({tuple(row["sourceTuple"]) for row in inventory}), expected_count)
            self.assertEqual(sum(obs["rows"] for row in inventory for obs in row["observations"]), 50712)
            result_counts = Counter()
            for row in inventory:
                source = tuple(row["sourceTuple"])
                entity = data[source]["entityId"]
                pending = data[source].get("identityStatus") == "pending"
                result_counts["pending" if pending else "confirmed"] += 1
                for observation in row["observations"]:
                    result = resolver(source, feed=observation["feed"], on=parse_iso_date(observation["arrivalDate"]))
                    self.assertEqual(result.pending.entity_id if pending else result.entity_id, entity)
            self.assertEqual(result_counts, {"pending": 7, "confirmed": 568} if kind == "districts"
                             else {"confirmed": 2544})

    def test_descriptor_policy_and_date_gated_fees(self):
        pilot_sources = {tuple(row["sourceTuple"]) for row in read_json(ROOT / GEO / "markets.json")["markets"]}
        declared = Counter()
        for source, market in self.markets.items():
            rules = set(market_name(source[-1]).rules)
            rule = rules & {"Uzhavar Sandhai", "Rythu Bazar", "APMC"}
            if rule:
                label, = rule
                declared[label] += 1
                self.assertEqual(market["channel"], "wholesale" if label == "APMC" else "other")
                evidence = market["channelReview"]
                self.assertEqual(evidence["descriptor"].strip().casefold(), label.casefold())
                self.assertEqual(evidence["reviewDate"], DAY.isoformat())
            elif source not in pilot_sources:
                self.assertIsNone(market["channel"])
            self.assertIsNone(market["gate"])
            self.assertIsNone(market["rightToTrade"])
            fee = self.registry.market_fee(market["entityId"], on=DAY)
            self.assertEqual(market["fee"], fee)
            if source not in pilot_sources or market["stateId"] not in {"mp", "up"} or market["channel"] != "wholesale":
                self.assertIsNone(fee["feePct"])
            else:
                self.assertEqual(fee["feePct"], 0)
        self.assertEqual(declared, {"APMC": 1836, "Rythu Bazar": 4, "Uzhavar Sandhai": 178})

    def test_wikidata_anchor_and_pending_district_gates(self):
        pilot_ids = {row["id"] for row in read_json(ROOT / GEO / "districts.json")["districts"]}
        by_id = {row["entityId"]: row for row in self.districts.values()}
        for source, row in self.districts.items():
            if row["entityId"] not in pilot_ids:
                self.assertIsNone(row["anchor"])
                self.assertIsNotNone(row["anchorReason"])
            if row["lgdCode"]:
                evidence = row["wikidataCandidate"]
                self.assertEqual(evidence["lgdCode"], row["lgdCode"])
                self.assertEqual(evidence["queryVersion"], "geography districts v1")
                self.assertTrue(evidence["entityId"].startswith("Q"))
                self.assertEqual(evidence["date"], DAY.isoformat())

        points = Counter()
        for source, row in self.markets.items():
            district = by_id.get(row["displayDistrictId"])
            if district is None:
                self.assertEqual(row["status"], "source_only")
                self.assertIsNone(row["anchor"])
            if district is None or not district["anchor"]:
                self.assertIsNone(row["districtFallback"])
            points["own" if row["anchor"] else "fallback" if row["districtFallback"] else "neither"] += 1
        self.assertEqual(points, {"own": 123, "fallback": 438, "neither": 1983})
        for source, reason in ((("Tripura", "West District"), "state_mismatch"),
                               (("Uttar Pradesh", "Lakhimpur"), "state_mismatch"),
                               (("Karnataka", "Bengaluru"), "district_homonym")):
            with self.subTest(source=source):
                self.assertEqual(self.districts[source]["identityReason"], reason)
                self.assertEqual(self.districts[source]["identityStatus"], "pending")

    def test_dated_reviewed_spelling_and_historical_block_key(self):
        old_district, new_district = ("Keralam", "Palakad"), ("Keralam", "Palakkad")
        for feed in ("daily", "historical"):
            old = self.registry.resolve_district(old_district, feed=feed, on=DAY)
            new = self.registry.resolve_district(new_district, feed=feed, on=DAY)
            self.assertEqual(old.entity_id, new.entity_id)
            for source in (old_district, new_district):
                self.assertIsNone(self.registry.resolve_district(source, feed=feed, on=date(2026, 11, 28)).entity_id)

        # MP-36 consumes the canonical lot key. Use synthetic alias events and actual price screening.
        source = ("Madhya Pradesh", "Indore", "Indore APMC")
        market_id = self.markets[source]["entityId"]
        old = (*source[:2], "Synthetic previous Indore spelling")
        new = (*source[:2], "Synthetic current Indore spelling")
        events = read_json(ROOT / REG / "aliases.json")
        start = date(2026, 12, 5)
        end = DAY + timedelta(days=1)
        for feed, spelling, since in (("historical", old, start), ("daily", new, DAY)):
            events.append({**binding("market", market_id, feed, spelling, since.isoformat(), "rename",
                                     "Synthetic reviewed spelling fixture"), "effectiveUntil": end.isoformat()})
        registry = load_registry(self.scratch, self.roster, list(self.registry.districts.values()),
                                 list(self.registry.markets.values()), events)
        registry.validate_successor(self.registry)

        def key(row, feed):
            source = tuple(row[field] for field in ("state", "district", "market"))
            day = date(2026, 12, 6)
            place = registry.resolve_market(source, on=day, feed=feed)
            self.assertEqual(place.entity_id, market_id)
            return place.entity_id, row["commodity"], row["variety"], row["grade"], day

        for feed, spelling, since in (("historical", old, start), ("daily", new, DAY)):
            self.assertEqual(registry.resolve_market(spelling, on=since, feed=feed).entity_id, market_id)
            for outside in (since - timedelta(days=1), end):
                self.assertIsNone(registry.resolve_market(spelling, on=outside, feed=feed).entity_id)

        valid = dict(state=source[0], district=source[1], market=new[-1], commodity="Wheat",
                     variety="Other", grade="FAQ", arrival_date="06/12/2026",
                     min_price="2200", modal_price="2300", max_price="2400")
        blocked = {**valid, "market": old[-1], "modal_price": "0"}
        coverage = load_coverage(ROOT)
        self.assertEqual(len(screen([valid], DAY, coverage).quotes), 1)
        self.assertIn("modal_below_100", screen([blocked], DAY, coverage).quarantine[0]["reasons"])
        historical_blocks = {key(blocked, "historical")}
        daily_admitted = {key(valid, "daily")} - historical_blocks
        self.assertEqual(daily_admitted, set())
        self.assertNotIn(key({**valid, "grade": "Other"}, "daily"), historical_blocks)

    def test_exact_state_and_homonym_validation(self):
        state = {**self.registry.states["mp"], "searchNames": {"Madhya Pradesh"}}
        scope = DistrictScope(state, None, ("Test county",))
        for reason, extra in (
            ("district_homonym", {**DISTRICT_ROW, "item": "Q11", "lgd": "102"}),
            ("state_mismatch", {**DISTRICT_ROW, "state": "Q99", "stateIso": "IN-UP", "stateLgd": "9"}),
        ):
            rows = [DISTRICT_ROW, extra] if reason == "district_homonym" else [extra]
            cache = WikidataDistricts(snapshot(enrichment.DISTRICT_QUERY, *rows))
            self.assertEqual(district_identity(cache, scope, "Test county").reason, reason)

    def test_later_cache_populates_endpoints_and_keeps_id_allocations(self):
        frozen = self.scratch / "wikidata"
        shutil.copytree(ROOT / "data/geo/wikidata", frozen)
        row = self.districts[COIMBATORE]
        district = row["wikidataCandidate"]
        item, state = district["entityId"], district["stateEntityId"]
        query = enrichment.state_settlement_query(state, [(item, "Pollachi")])
        save(frozen, query, {**SETTLEMENT_ROW, "matched": "Pollachi", "district": item, "state": state,
                             "point": "Point(77.02 10.96)", "en": "Pollachi", "hi": "पोल्लाची"})

        candidate_data = build(wikidata_dir=frozen)
        new_districts = {tuple(row["sourceTuple"]): row for row in decode(candidate_data[GEO / "national-districts.json"])["rows"]}
        new_markets = {tuple(row["sourceTuple"]): row for row in decode(candidate_data[GEO / "national-markets.json"])["rows"]}
        self.assertIsNone(new_districts[COIMBATORE]["anchor"])
        self.assertEqual(new_markets[POLLACHI]["anchor"]["precision"], "locality")
        self.assertIsNone(new_markets[POLLACHI]["districtFallback"])
        self.assertIsNone(new_markets[POLLACHI]["gate"])
        self.assertEqual(new_markets[POLLACHI]["names"]["hi"]["text"], "पोल्लाची")
        self.assertFalse(new_markets[POLLACHI]["names"]["hi"]["needsReview"])
        self.assertEqual(new_markets[POLLACHI]["entityId"], self.markets[POLLACHI]["entityId"])

        review_input = read_json(ROOT / REVIEW)
        approved = {"coordinates": [76.97, 11.01], "precision": "district_anchor", "entityId": "synthetic-anchor",
                    "stateId": row["stateId"], "districtId": row["entityId"], "date": DAY.isoformat(),
                    "names": {"hi": "कोयंबतूर"}, "evidence": "Synthetic reviewed anchor"}
        review_input["locations"] = [{**approved, "sourceTuple": COIMBATORE}]
        save(frozen, query, {**SETTLEMENT_ROW, "matched": "Pollachi", "district": item, "state": state,
                             "point": "Point(78.9 10.96)"})
        replay = PlaceBuild(ROOT, self.previous(), self.inventory, review_input,
                            read_json(ROOT / ALLOCATION), wikidata_dir=frozen)
        _, district_rows, contexts, _, _ = replay.resolve_districts()
        _, market_rows, _, _ = replay.resolve_markets(district_rows, contexts)
        self.assertEqual(district_rows[COIMBATORE]["anchor"]["source"], "reviewed_override")
        self.assertEqual(district_rows[COIMBATORE]["entityId"], row["entityId"])
        self.assertIsNone(market_rows[POLLACHI]["anchor"])
        self.assertIsNone(market_rows[POLLACHI]["gate"])
        self.assertEqual(market_rows[POLLACHI]["endpointReason"], "over_60_km_from_district_anchor")
        self.assertEqual(market_rows[POLLACHI]["endpointStatus"], "in_review")
        self.assertEqual(market_rows[POLLACHI]["districtFallback"]["coordinates"], approved["coordinates"])

    def test_reviewed_cached_osm_refresh(self):
        row = self.districts[COIMBATORE]
        query = "Coimbatore district, Tamil Nadu, India"
        url = geocode.ENDPOINT + "?" + urlencode({**legacy_options(query), "limit": 10})
        key = digest(url)
        response = {"name": "Coimbatore district", "osm_type": "relation", "osm_id": 108,
                    "type": "administrative", "category": "boundary", "place_rank": 10,
                    "addresstype": "state_district", "lat": "11.01", "lon": "76.97",
                    "namedetails": {"name:hi": "कोयंबतूर"},
                    "address": {"country_code": "in", "state": "Tamil Nadu", "ISO3166-2-lvl4": "IN-TN"}}
        path = self.scratch / "data/geo/cache/national-nominatim" / f"{key}.json"
        write_json(path, {"url": url, "query": query, "response": [response], "fetchedOn": DAY.isoformat()})
        state = {**self.registry.states["tn"], "searchNames": {"Tamil Nadu"}}
        scope = DistrictScope(state, self.registry.districts[row["entityId"]], ("Coimbatore",))
        approval = {"cacheKey": key, "entityId": "relation/108", "evidence": "Synthetic reviewed anchor"}
        outcome = cached_osm(self.scratch, approval, scope)
        self.assertEqual(outcome.location["coordinates"], [76.97, 11.01])
        self.assertEqual(outcome.location["precision"], "district_anchor")
        self.assertFalse(outcome.labels["hi"]["needsReview"])
        self.assertIsNone(cached_osm(self.scratch, {**approval, "entityId": "relation/109"}, scope).location)

    def test_rebuild_is_byte_identical_and_distance_audit_is_reproducible(self):
        rebuilt = build()
        for relative, content in rebuilt.items():
            self.assertEqual(content, (ROOT / relative).read_bytes(), relative)
        self.assertEqual(rebuilt, build())
        audit = decode(rebuilt[next(path for path in rebuilt if path.name == "district-distance-audit.json")])
        self.assertEqual(audit["compared"], 123)
        self.assertAlmostEqual(float(audit["firstCachedPoint"]["medianKm"]), 15.7, places=1)
        self.assertEqual(audit["firstCachedPoint"]["over30Km"], 12)
        self.assertEqual(round(100 * audit["lastCachedPoint"]["over20Km"] / 123), 31)
        self.assertEqual(round(100 * audit["anyCachedPoint"]["over30Km"] / 123), 11)
        self.assertEqual([row["districtId"] for row in audit["outliers"]], ["mp-damoh", "mp-rajgarh"])
        self.assertEqual([round(row["km"]) for row in audit["outliers"]], [247, 229])
        owner = list(csv.DictReader(rebuilt[GEO / "national-owner-review.csv"].decode().splitlines()))
        self.assertEqual([int(row["rows"]) for row in owner], sorted((int(row["rows"]) for row in owner), reverse=True))
        self.assertEqual(sum(row["task"] == "market_channel" for row in owner), 520)
