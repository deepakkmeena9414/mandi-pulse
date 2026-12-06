"""Offline contract checks for MP-41's published data and cache rebuild."""

import csv
import shutil
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from pipeline.archive import Archive, write_json
from pipeline.codec import ROOT, decode, digest, parse_iso_date, read_json, timestamp
from pipeline.collect import Capture, Probe
from pipeline.coverage import Registry
from pipeline.observations import merge_day
from scripts.geo import enrichment, geocode
from scripts.geo.build_places import ALLOCATION, GEO, REG, REVIEW, ROSTER_FILES, PlaceBuild, build, load_registry
from scripts.geo.import_geography import DistrictScope, WikidataDistricts, frozen_registry, legacy_options, market_name
from scripts.geo.inventory import INVENTORY
from scripts.geo.place_aliases import binding
from scripts.geo.place_evidence import cached_osm, district_identity
from scripts.geo.place_names import compose_market_hindi, transliterate
from scripts.geo.place_report import HINDI_BELT, first_pass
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
        registry = frozen_registry()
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

        for feed, spelling, since in (("historical", old, start), ("daily", new, DAY)):
            self.assertEqual(registry.resolve_market(spelling, on=since, feed=feed).entity_id, market_id)
            for outside in (since - timedelta(days=1), end):
                self.assertIsNone(registry.resolve_market(spelling, on=outside, feed=feed).entity_id)

        receipts = read_json(Path(__file__).with_name("indore-alias-receipts.json"))
        archive = Archive(self.scratch / "archive")
        receipt_ids = {}
        for feed, records in receipts.items():
            update_day = DAY if feed == "daily" else end
            update = datetime.combine(update_day, datetime.min.time(), timezone.utc) + timedelta(hours=10)
            probe = Probe(feed, DAY, len(records), timestamp(update), None, "1", DAY)
            receipt = archive.store_source(Capture(DAY, update + timedelta(minutes=1), update, records,
                                                   1, False, probe))
            receipt_ids[feed] = receipt.receipt_sha256

        merged = merge_day(archive, DAY, registry, execution_day=end)
        faq = ((market_id,), "Wheat", "Other", "FAQ")
        other = ((market_id,), "Wheat", "Other", "Other")
        self.assertEqual(set(merged.lots), {faq, other})
        blocked = merged.lots[faq]
        self.assertIsNone(blocked.prices)
        self.assertEqual(blocked.reasons, ("impossible_range", "modal_below_100"))
        self.assertEqual(blocked.winner.receipt, receipt_ids["historical"])
        self.assertEqual({ref.receipt for ref in blocked.applicable}, set(receipt_ids.values()))
        self.assertEqual({ref.key[:3] for ref in blocked.applicable}, {old, new})
        self.assertEqual(merged.lots[other].prices, (2200, 2300, 2400))
        self.assertTrue(merged.lots[other].daily_only)

    def test_owner_review_retires_hold_and_preserves_earlier_replay(self):
        for directory in ("config", "data"):
            shutil.copytree(ROOT / directory, self.scratch / directory)
        source = ("Punjab", "Fatehgarh")
        identifier = self.districts[source]["entityId"]
        review_day = date(2026, 12, 7)
        review_input = read_json(self.scratch / REVIEW)
        review_input["districtHolds"] = [row for row in review_input["districtHolds"]
                                         if tuple(row["sourceTuple"]) != source]
        review_input["districtAliases"].append({
            "sourceTuple": source, "item": "Q172485", "reason": "Synthetic review of Fatehgarh Sahib",
            "effectiveFrom": str(review_day),
        })
        write_json(self.scratch / REVIEW, review_input)

        rebuilt = build(self.scratch)
        for relative, contents in rebuilt.items():
            (self.scratch / relative).write_bytes(contents)
        self.assertEqual(rebuilt, build(self.scratch))
        candidate = Registry(self.scratch / REG)
        candidate.validate_successor(self.registry)
        for feed in ("daily", "historical"):
            before = candidate.resolve_district(source, feed=feed, on=review_day - timedelta(days=1))
            self.assertEqual(before.reason_code, "ambiguous_district")
            self.assertEqual(before.pending.entity_id, identifier)
            self.assertEqual(candidate.resolve_district(source, feed=feed, on=review_day).entity_id, identifier)
            canonical = ("Punjab", "Fatehgarh Sahib")
            self.assertEqual(candidate.resolve_district(canonical, feed=feed, on=review_day).entity_id, identifier)
            self.assertEqual(candidate.resolve_district(canonical, feed=feed, on=review_day - timedelta(days=1))
                             .reason_code, "unknown_district")
        original = read_json(ROOT / REG / "aliases.json")
        events = read_json(self.scratch / REG / "aliases.json")
        expected = {event["id"] for event in original if event.get("decision") == "pending"
                    and tuple(event["sourceTuple"]) == source and event["effectiveUntil"] is None}
        self.assertEqual(len(expected), 2)
        self.assertEqual({event["retires"] for event in events[len(original):] if "retires" in event}, expected)

    def test_all_observed_places_resolve_on_both_feeds_for_each_audit_day(self):
        days = {parse_iso_date(obs["arrivalDate"]) for row in self.inventory["districts"]
                for obs in row["observations"]}
        for places, resolver in ((self.districts, self.registry.resolve_district),
                                 (self.markets, self.registry.resolve_market)):
            for source, place in places.items():
                for day in days:
                    for feed in ("daily", "historical"):
                        result = resolver(source, feed=feed, on=day)
                        if place.get("identityStatus") == "pending":
                            self.assertEqual(result.reason_code, "ambiguous_district", (source, feed, day))
                            self.assertEqual(result.pending.entity_id, place["entityId"])
                        else:
                            self.assertEqual(result.entity_id, place["entityId"], (source, feed, day))
        for feed in ("daily", "historical"):
            place = ("Punjab", "Sangrur", "Never observed synthetic mandi")
            self.assertEqual(self.registry.resolve_market(place, feed=feed, on=DAY).reason_code, "unknown_market")

    def test_cross_feed_identity_bindings_cite_observing_audit_files(self):
        rows = read_json(ROOT / REG / "aliases.json")
        examples = (
            ("market", ("Punjab", "Sangrur", "Moonak APMC"), "historical", "daily",
             "data/snapshots/2026-11-29.json"),
            ("district", ("Andaman and Nicobar", "North and Middle Andaman "), "daily", "historical",
             "pipeline/.tmp/audit/hist-2026-12-04.json"),
        )
        for kind, source, other_feed, observed_feed, observed_file in examples:
            added, = [event for event in rows if event.get("kind") == kind and event["feed"] == other_feed
                      and tuple(event["sourceTuple"]) == source]
            self.assertEqual(added["decision"], "identity")
            self.assertIn(f"{observed_feed} {observed_file}", added["evidence"])
            original = [event for event in rows if event.get("kind") == kind and event["feed"] == observed_feed
                        and tuple(event["sourceTuple"]) == source]
            self.assertTrue(any(event["id"] != added["id"] and event["entityId"] == added["entityId"]
                                for event in original))

    def test_all_pilot_ids_resolve_on_both_feeds(self):
        pilot_districts = read_json(ROOT / GEO / "districts.json")["districts"]
        pilot_markets = read_json(ROOT / GEO / "markets.json")["markets"]
        state_labels = {"mp": "Madhya Pradesh", "pb": "Punjab", "up": "Uttar Pradesh"}
        days = {parse_iso_date(obs["arrivalDate"]) for row in self.inventory["districts"]
                for obs in row["observations"]}
        for day in days:
            for feed in ("daily", "historical"):
                for row in pilot_districts:
                    source = (state_labels[row["stateId"]], row["sourceLabel"])
                    self.assertEqual(self.registry.resolve_district(source, feed=feed, on=day).entity_id,
                                     row["id"], (source, feed, day))
                for row in pilot_markets:
                    source = tuple(row["sourceTuple"])
                    self.assertEqual(self.registry.resolve_market(source, feed=feed, on=day).entity_id,
                                     row["id"], (source, feed, day))

    def test_hindi_display_names_require_reviewed_evidence(self):
        examples = [
            ("Gujarat", "Amreli", "The Agricultural Produce Market Committee-Amreli"),
            ("Chandigarh", "Chandigarh", "Chandigarh (Grain/F&V) APMC"),
            ("Andaman and Nicobar", "North and Middle Andaman ", "Mayabander Vegetable Market"),
        ]
        for source in examples:
            place = self.registry.markets[self.markets[source]["entityId"]]
            self.assertIsNone(place["names"]["hi"], source)
            self.assertNotIn("hi", place.get("locales", {}))
        for places in (self.registry.districts, self.registry.markets):
            for place in places.values():
                hindi = place.get("locales", {}).get("hi")
                if hindi:
                    self.assertNotIn("scripts/geo/place_names.py", hindi["evidence"], place["id"])
                else:
                    self.assertIsNone(place["names"]["hi"])

    def test_market_reuses_reviewed_district_name(self):
        source = ("Bihar", "Gaya", "Gaya APMC")
        market = self.registry.markets[self.markets[source]["entityId"]]
        district = self.registry.districts[market["displayDistrictId"]]
        self.assertIsNotNone(district["names"]["hi"])
        self.assertEqual(market["names"]["hi"], district["names"]["hi"])
        self.assertFalse(market["locales"]["hi"]["reviewed"])
        self.assertIn(district["id"], market["locales"]["hi"]["evidence"])

    def test_hindi_composition_requires_every_exact_part(self):
        reviewed = {("mp", "Test town"): {"परीक्षण नगर": "reviewed-district"}}
        spellings = {("mp", "Other town"): "दूसरा नगर"}
        cases = {
            "Test town (F&V) APMC": ("परीक्षण नगर (फल व सब्ज़ी)", "composed_place"),
            "Test town APMC (New Mandi)": ("परीक्षण नगर (नई मंडी)", "composed_place"),
            "Other town (Grain) APMC": ("दूसरा नगर (अनाज)", "composed_table"),
            "Test town (F&V) (Unknown) APMC": (None, None),
            "Test Town (New Mandi) APMC": (None, None),
            "Other town (New Mandi) (Unknown) APMC": (None, None),
        }
        for english, (expected, source) in cases.items():
            with self.subTest(english=english):
                hindi = compose_market_hindi(english, "mp", spellings, reviewed, str(DAY))
                self.assertEqual((hindi["text"], hindi["source"]), (expected, source))
                self.assertTrue(hindi["needsReview"])
        self.assertIsNone(compose_market_hindi("Test town APMC", "up", spellings, reviewed, str(DAY))["text"])

    def test_pilot_hindi_names_match_serving_names(self):
        expected = read_json(ROOT / GEO / "names.json")
        for kind in ("districts", "markets"):
            for row in read_json(ROOT / GEO / f"{kind}.json")[kind]:
                actual = getattr(self.registry, kind)[row["id"]]
                self.assertEqual(actual["names"]["hi"], expected[row["id"]]["hi"], row["id"])

    def test_owner_queue_prioritizes_hindi_belt_and_counts_distinct_feed_rows(self):
        with (ROOT / GEO / "national-owner-review.csv").open(encoding="utf-8", newline="") as handle:
            owner = list(csv.DictReader(handle))
        priority = [(row["state"] not in HINDI_BELT, -int(row["rows"])) for row in owner]
        self.assertEqual(priority, sorted(priority))
        report = (ROOT / GEO / "national-coverage.md").read_text()
        self.assertIn("Hindi proposal", report)
        for subset in (owner, [row for row in owner if row["task"] in {"district_hindi", "market_hindi"}]):
            entries, reached, threshold = first_pass(subset, self.inventory, self.markets)
            self.assertEqual(threshold, 25356)
            self.assertIn(f"{entries:,}", report)
            self.assertIn(f"{reached:,}", report)
            previous, rows, _ = first_pass(subset[:entries - 1], self.inventory, self.markets)
            self.assertIsNone(previous)
            self.assertLess(rows, threshold)
        proposal = next(row for row in owner if row["label"] == "Mayabander Vegetable Market"
                        and row["task"] == "market_hindi")
        self.assertEqual(proposal["hi"], "")
        self.assertEqual(proposal["hindi_proposal"], transliterate(proposal["en"]))
        aliases = [row for row in owner if row["task"] == "market_spelling"]
        self.assertTrue(aliases)
        for row in aliases:
            left, right = (tuple(decode(row[field])) for field in ("source_tuple", "related_source_tuple"))
            self.assertEqual(left[:2], right[:2])
            for feed in ("daily", "historical"):
                left_id = self.registry.resolve_market(left, feed=feed, on=DAY).entity_id
                right_id = self.registry.resolve_market(right, feed=feed, on=DAY).entity_id
                self.assertNotEqual(left_id, right_id)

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
        for in_belt in (True, False):
            counts = [int(row["rows"]) for row in owner if (row["state"] in HINDI_BELT) == in_belt]
            self.assertEqual(counts, sorted(counts, reverse=True))
        self.assertEqual(sum(row["task"] == "market_channel" for row in owner), 520)
