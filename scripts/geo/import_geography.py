"""Build candidate district anchors and market endpoints from frozen evidence."""

import argparse
import csv
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

from pipeline.archive import write_json
from pipeline.codec import IST, ROOT, digest, parse_iso_date, read_json
from pipeline.coverage import Registry
from pipeline.geography import MARKET_REVIEW_LIMIT_KM, haversine_km
from scripts.geo import geocode as pilot
from scripts.geo.build_names import DEVANAGARI_NAME, DISTRICT_SUFFIX
from scripts.geo.enrichment import (
    BATCH_SIZE, DISTRICT_QUERY, QID, Requests, bindings, cached_query, entity_id, settlement_query,
)
from scripts.geo.inventory import INVENTORY

VERSION = 1
POINT = re.compile(r"Point\(([^ ]+) ([^ ]+)\)")
SETTLEMENT_LIMIT = 12  # Upper bound for individual Wikidata sample requests.


@dataclass(frozen=True)
class Decision:
    status: str
    reason: str | None = None
    location: dict | None = None
    candidates: tuple[str, ...] = ()
    labels: dict = field(default_factory=dict)
    evidence: dict | None = None


def missing(reason: str) -> Decision:
    return Decision("unresolved", reason)


def review(reason: str, candidates=()) -> Decision:
    return Decision("in_review", reason, candidates=tuple(sorted(set(candidates))))


def labels_at(en, hi, source, evidence, fetched_on, *, hindi_reviewed=False):
    def label(value, needs_review):
        return {"text": value, "source": source, "evidence": evidence,
                "date": fetched_on, "needsReview": needs_review}

    labels = {"en": label(en, False)} if en else {}
    if hi and DEVANAGARI_NAME.fullmatch(hi):
        labels["hi"] = label(hi, not hindi_reviewed)
    return labels


def located(coordinates, source, item, day, precision, evidence, labels=None, **codes):
    parse_iso_date(day)
    return Decision("located", location={"coordinates": coordinates, "source": source,
                                         "entityId": item, "date": day, "precision": precision,
                                         "evidence": evidence, **codes}, labels=labels or {})


def district_label(label: str) -> str:
    # Strip only the conventional administrative descriptor, never punctuation or internal spaces.
    return re.sub(r" [Dd]istrict$", "", label)


def code_agrees(expected, supplied):
    return expected is None or supplied == {str(expected)}


@dataclass(frozen=True)
class DistrictScope:
    state: dict
    district: dict
    names: tuple[str, ...]

    @property
    def district_id(self):
        return self.district["id"]


class WikidataDistricts:
    def __init__(self, entry: dict | None):
        self.entry = entry
        self.items = defaultdict(list)
        self.names = defaultdict(set)
        if entry:
            for row in bindings(entry["response"]):
                item = entity_id(row["item"])
                self.items[item].append(row)
                for key in ("en", "alias"):
                    if row.get(key):
                        self.names[district_label(row[key])].add(item)

    def identify(self, scope: DistrictScope) -> tuple[Decision, str | None, str | None]:
        if self.entry is None:
            return missing("wikidata_district_cache_missing"), None, None
        evidence = cache_evidence(self.entry)
        items = set().union(*(self.names[district_label(name)] for name in scope.names))
        if not items:
            return replace(missing("wikidata_district_not_found"), evidence=evidence), None, None
        by_state = [item for item in items if (
            scope.state["adminCode"] in values(self.items[item], "stateIso")
            or (not values(self.items[item], "stateIso")
                and values(self.items[item], "stateEn") & scope.state["searchNames"]))]
        if not by_state:
            return replace(review("state_mismatch", items), evidence=evidence), None, None
        if len(by_state) != 1:
            return replace(review("district_homonym", by_state), evidence=evidence), None, None
        item, = by_state
        rows = self.items[item]
        states = {entity_id(row.get("state")) for row in rows}
        if (len(states) != 1 or None in states
                or values(rows, "stateIso") - {scope.state["adminCode"]}
                or not code_agrees(scope.state.get("lgdCode"), values(rows, "stateLgd"))):
            return replace(review("state_mismatch", [item]), evidence=evidence), None, None
        if not code_agrees(scope.district.get("lgdCode"), values(rows, "lgd")) or len(values(rows, "lgd")) > 1:
            return replace(review("district_lgd_mismatch", [item]), evidence=evidence), None, None
        state, = states
        decision = wikidata_location(rows, self.entry, "district_anchor", district=True)
        return decision, item, state


def values(rows, key):
    return {row[key] for row in rows if row.get(key)}


def one(rows, key):
    options = values(rows, key)
    return next(iter(options)) if len(options) == 1 else None


def cache_evidence(entry):
    return {"endpoint": entry["endpoint"], "cacheKey": digest({
        "endpoint": entry["endpoint"], "query": entry["query"],
    }), "date": entry["fetchedOn"]}


def wikidata_location(rows, entry, precision, *, district=False):
    item = entity_id(rows[0]["item"])
    evidence = cache_evidence(entry)
    day = entry["fetchedOn"]
    english, hindi = one(rows, "en"), one(rows, "hi")
    if hindi and district:
        hindi = DISTRICT_SUFFIX.sub("", hindi)
    names = labels_at(english, hindi, "wikidata", {"entityId": item, **evidence}, day)
    points = values(rows, "point")
    if not points:
        return Decision("unresolved", "wikidata_coordinates_missing", candidates=(item,),
                        labels=names, evidence=evidence)
    wkt = POINT.fullmatch(next(iter(points))) if len(points) == 1 else None
    coordinates = pilot.point({"lon": wkt[1], "lat": wkt[2]}) if wkt else None
    if coordinates is None:
        return replace(review("invalid_or_conflicting_coordinates", [item]), evidence=evidence)
    codes = {key: sorted(values(rows, key)) for key in ("lgd", "census1991", "census2001", "census2011")}
    return located(coordinates, "wikidata", item, day, precision, evidence, names,
                   **({"codes": codes} if district else {}))


def settlement(entry, place, district, state, anchor) -> Decision:
    if entry is None:
        return missing("wikidata_settlement_cache_missing")
    matches = defaultdict(list)
    for row in bindings(entry["response"]):
        if row.get("matched") == place:
            matches[entity_id(row["item"])].append(row)
    if not matches:
        return replace(missing("wikidata_settlement_not_found"), evidence=cache_evidence(entry))
    for key, expected in (("state", state), ("district", district)):
        if any(entity_id(row.get(key)) != expected for rows in matches.values() for row in rows):
            return replace(review(f"{key}_mismatch", matches), evidence=cache_evidence(entry))
    if len(matches) != 1:
        return replace(review("settlement_homonym", matches), evidence=cache_evidence(entry))
    result = wikidata_location(next(iter(matches.values())), entry, "locality")
    return within_anchor(result, anchor)


def within_anchor(result, anchor):
    if not result.location:
        return result
    if anchor is None:
        reason = "district_anchor_unresolved"
    elif haversine_km(anchor["coordinates"], result.location["coordinates"]) > MARKET_REVIEW_LIMIT_KM:
        reason = "over_60_km_from_district_anchor"
    else:
        return result
    return replace(review(reason, [result.location["entityId"]]), evidence=result.location["evidence"])


class PilotEvidence:
    def __init__(self, root: Path):
        config = read_json(root / "config/coverage.json")
        geo = root / "config/geo"
        adjacency = read_json(root / config["geographySource"])
        self.states = {row["sourceLabel"]: row["id"] for row in config["states"]}
        self.aliases = {(state, raw): name for state, raw, name in adjacency["district_aliases"]}
        self.districts = {row["id"]: row for row in read_json(geo / "districts.json")["districts"]}
        self.district_ids = {(row["stateId"], row["sourceLabel"]): row["id"]
                             for row in self.districts.values()}
        self.markets = {tuple(row["sourceTuple"]): row for row in read_json(geo / "markets.json")["markets"]}
        self.search = read_json(geo / "search-overrides.json")
        self.name_overrides = read_json(geo / "name-overrides.json")
        self.transliterations = {}
        with (geo / "name-transliterations.tsv").open(encoding="utf-8", newline="") as file:
            for row in csv.DictReader(file, delimiter="\t"):
                self.transliterations[row["stateId"], row["english"]] = row["hindi"]
        self.cache = {}
        for path in sorted((root / "data/geo/cache").glob("*.json")):
            entry = read_json(path)
            options = legacy_options(entry["query"])
            expected_url = pilot.ENDPOINT + "?" + urlencode(options)
            if (entry["url"] != expected_url or path.stem != digest(expected_url)
                    or entry["status"] != 200 or not isinstance(entry["response"], list)
                    or len(entry["response"]) > 1):
                raise ValueError("Invalid committed Nominatim cache entry")
            parse_iso_date(entry["fetchedOn"])
            self.cache[entry["query"]] = (entry, path.stem)

    def district_id(self, state, district):
        label = self.aliases.get((state, district), district)
        return self.district_ids.get((self.states.get(state), label))

    def accepted(self, prior, scope, *, market=False, anchor=None):
        """Use the pilot's reviewed selected query and preserve its negative decisions."""
        entry, key = self.cache[prior["query"]]
        if market and prior["method"] == "district_fallback":
            reason = prior["reviewReason"]
            negative = review(reason) if reason else missing("nominatim_cached_negative")
            return replace(negative, evidence={"endpoint": pilot.ENDPOINT, "cacheKey": key,
                                               "date": entry["fetchedOn"]})
        result, = entry["response"]
        source = pilot.source_record(prior["query"], result, entry["fetchedOn"], pilot.ENDPOINT)
        if any(prior[name] != source[name] for name in ("source", "matchedName", "fetchedOn")):
            raise ValueError("Pilot match no longer agrees with the committed cache")
        name_override = self.name_overrides.get(prior["id"])
        search_override = self.search["markets"].get(prior["id"]) if market else None
        if search_override and search_override["query"] != prior["query"]:
            search_override = None
        decision = osm_location(
            [result], scope, entry["fetchedOn"], key, market=market, anchor=anchor,
            place=pilot.market_name(prior["sourceTuple"][2]) if market else None,
            reviewed=search_override,
        )
        if not name_override:
            return decision
        hindi = (result.get("namedetails") or {}).get("name:hi")
        if name_override["osm"] != hindi:
            raise ValueError("Pilot name override no longer agrees with the committed cache")
        if decision.location:
            names = labels_at(None, name_override["hi"], "reviewed_override",
                              "config/geo/name-overrides.json", entry["fetchedOn"], hindi_reviewed=True)
            return Decision(decision.status, location=decision.location, labels={**decision.labels, **names})
        return decision


def legacy_options(query):
    return {"format": "jsonv2", "countrycodes": "in", "limit": 1, "q": query,
            "addressdetails": 1, "namedetails": 1, "accept-language": "en"}


def osm_location(results, scope, day, cache_key, *, market=False, place=None, anchor=None, reviewed=None):
    evidence = {"endpoint": pilot.ENDPOINT, "cacheKey": cache_key, "date": day}
    if not results:
        return replace(missing("nominatim_cached_negative"), evidence=evidence)
    if len(results) != 1:
        return review("nominatim_multiple_candidates")
    result, = results
    address = result.get("address") or {}
    state_name = address.get("state")
    if (address.get("country_code") != "in" or state_name not in scope.state["searchNames"]
            or address.get("ISO3166-2-lvl4", scope.state["adminCode"]) != scope.state["adminCode"]):
        return review("state_mismatch")
    coordinates = pilot.point(result)
    if coordinates is None:
        return review("invalid_or_conflicting_coordinates")
    osm_type, osm_id = result.get("osm_type"), result.get("osm_id")
    if osm_type not in {"node", "way", "relation"} or type(osm_id) is not int or osm_id <= 0:
        return review("nominatim_identity_missing")
    item = f"{osm_type}/{osm_id}"
    district_names = {district_label(name) for name in scope.names}
    if market:
        district_name = address.get("state_district") or address.get("county")
        if district_name and district_label(district_name) not in district_names:
            return review("district_mismatch", [item])
        method = pilot.location_method(result)
        if reviewed:
            if reviewed["osmSource"] != "https://www.openstreetmap.org/" + item or method != reviewed["method"]:
                return review("reviewed_osm_identity_changed", [item])
            evidence["review"] = reviewed["identitySource"]
        elif not district_name:
            return review("nominatim_district_missing", [item])
        elif place not in pilot.names_of(result):
            return review("market_identity_unconfirmed", [item])
        if method is None:
            return review("nominatim_endpoint_class", [item])
        precision = "locality" if method == "osm_town" else "market_site"
    else:
        official = (result.get("namedetails") or {}).get("official_name", "")
        if (result.get("category"), result.get("type"), result.get("place_rank")) != ("boundary", "administrative", 10):
            return review("nominatim_endpoint_class", [item])
        if result.get("addresstype") not in pilot.DISTRICT_TYPES and not official.endswith(" District"):
            return review("nominatim_endpoint_class", [item])
        if not district_names.intersection(district_label(name) for name in pilot.names_of(result)):
            return review("district_mismatch", [item])
        precision = "district_anchor"
    hindi = (result.get("namedetails") or {}).get("name:hi")
    if hindi and not market:
        hindi = DISTRICT_SUFFIX.sub("", hindi)
    names = labels_at(result.get("name"), hindi, "osm_name", {"entityId": item, **evidence},
                      day, hindi_reviewed=True)
    decision = located(coordinates, "nominatim", item, day, precision, evidence, names)
    return within_anchor(decision, anchor) if market else decision


def completed_queries(tasks, work, frozen, transport):
    """A cursor advances only after its response is durable. Cache hits also heal a lagging cursor."""
    path = work / "cursor.json"
    signature = digest({"version": VERSION, "tasks": tasks})
    saved = read_json(path) if transport and path.exists() else {}
    position = saved.get("next", 0) if saved.get("plan") == signature else 0
    entries = {}
    for index, query in enumerate(tasks):
        entry = cached_query(frozen, query, None) or cached_query(
            work / "wikidata", query, transport if index >= position else None)
        if entry is None and index < position:
            raise pilot.GeocodeError("Cursor refers to missing Wikidata evidence")
        entries[query] = entry
        if transport and index >= position:
            write_json(path, {"plan": signature, "next": index + 1})
    return entries


def fallback_query(scope, place):
    district = scope.district["names"]["en"]
    state = scope.state["names"]["en"]
    return f"{place}, {district}, {state}, India" if place else f"{district} district, {state}, India"


def nominatim_fallback(query, work, transport):
    url = pilot.ENDPOINT + "?" + urlencode({**legacy_options(query), "limit": 10})
    key = digest(url)
    path = work / "nominatim" / f"{key}.json"
    if path.exists():
        entry = read_json(path)
        if (entry["url"], entry["query"]) != (url, query):
            raise ValueError("Nominatim cache key mismatch")
    elif transport:
        rows = transport.fetch(url, accept="application/json")
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ValueError("Expected Nominatim result array")
        entry = {"url": url, "query": query, "response": rows, "fetchedOn": datetime.now(IST).date().isoformat()}
        write_json(path, entry)
    else:
        return None
    parse_iso_date(entry["fetchedOn"])
    return entry["response"], entry["fetchedOn"], key


def load_keyed(path, fields, maximum=None):
    rows = read_json(path) if path else []
    if not isinstance(rows, list) or (maximum is not None and len(rows) > maximum):
        raise ValueError("Invalid or oversized reviewed input")
    entries = {}
    for row in rows:
        source = tuple(row["sourceTuple"])
        if (set(row) != fields or len(source) not in (2, 3) or source in entries
                or any(not isinstance(label, str) or not label.strip() for label in source)
                or not isinstance(row["evidence"], str) or not row["evidence"].strip()):
            raise ValueError("Reviewed input requires distinct exact tuples and evidence")
        entries[source] = row
    return entries


def reviewed_location(row, scope, *, market=False, anchor=None):
    parse_iso_date(row["date"])
    if (row["stateId"], row["districtId"]) != (scope.state["id"], scope.district_id):
        return review("reviewed_override_identity_mismatch")
    hindi = row["names"].get("hi")
    if hindi and not DEVANAGARI_NAME.fullmatch(hindi):
        raise ValueError("Reviewed Hindi name is invalid")
    names = labels_at(row["names"].get("en"), hindi, "reviewed_override", row["evidence"],
                      row["date"], hindi_reviewed=True)
    if row["coordinates"] is None:
        return Decision("unresolved", "reviewed_override_null", labels=names)
    if (not isinstance(row["coordinates"], list) or len(row["coordinates"]) != 2
            or any(type(value) in {bool, str} for value in row["coordinates"])):
        raise ValueError("Reviewed override expects numeric [longitude, latitude]")
    lon, lat = row["coordinates"]
    coordinates = pilot.point({"lon": lon, "lat": lat})
    allowed = {"surveyed_gate", "market_site", "locality"} if market else {"district_anchor"}
    if (coordinates is None or row["precision"] not in allowed or not isinstance(row["entityId"], str)
            or not row["entityId"].strip()):
        raise ValueError("Invalid reviewed location")
    outcome = located(coordinates, "reviewed_override", row["entityId"], row["date"],
                      row["precision"], row["evidence"], names)
    return within_anchor(outcome, anchor) if market else outcome


class Importer:
    def __init__(self, inventory, registry, pilot_evidence, overrides, allowlist, work, frozen):
        self.inventory = inventory
        self.registry = registry
        self.pilot = pilot_evidence
        self.overrides = overrides
        self.allowlist = allowlist
        self.work = work
        self.frozen = frozen

    def identity(self, observation, resolver, source):
        outcomes = [resolver(source, feed=row["feed"], on=parse_iso_date(row["arrivalDate"]))
                    for row in observation["observations"]]
        ids = {outcome.entity_id for outcome in outcomes if outcome.entity_id}
        if len(ids) > 1 or any((outcome.reason_code or "").startswith("ambiguous_") for outcome in outcomes):
            return None, review("conflicting_or_pending_registry_identity")
        if ids and any(not outcome.entity_id for outcome in outcomes):
            return next(iter(ids)), missing("registry_binding_missing_for_observation")
        return next(iter(ids), None), None

    def state_for(self, row):
        state_name = row["sourceTuple"][0]
        key, error = self.identity(row, self.registry.resolve_state, state_name)
        # The pilot roster supplies the historical bindings missing from the MP-38 seed.
        pilot_id = self.pilot.states.get(state_name)
        if error and (error.status == "in_review" or pilot_id != key):
            return None, error
        if key and pilot_id and pilot_id != key:
            return None, review("pilot_registry_state_conflict")
        state = self.registry.states.get(key or pilot_id)
        if state is None:
            return None, missing("registry_state_unresolved")
        return {**state, "searchNames": {state_name, state["names"]["en"]}}, None

    def scope_for(self, row, state):
        source = tuple(row["sourceTuple"])
        key, error = self.identity(row, self.registry.resolve_district, source)
        if error:
            return None, error
        pilot_id = self.pilot.district_id(*source)
        if key and pilot_id and key != pilot_id:
            return None, review("pilot_registry_district_conflict")
        district = self.registry.districts.get(key) or self.pilot.districts.get(pilot_id)
        if district is None:
            return None, missing("registry_district_unresolved")
        if district["stateId"] != state["id"]:
            return None, review("state_mismatch")
        names = {source[1], district["names"]["en"], *self.pilot.search["districts"].get(district["id"], [])}
        if pilot_id:
            names.add(self.pilot.districts[pilot_id]["sourceLabel"])
        return DistrictScope(state, district, tuple(sorted(names))), None

    def from_cache(self, queries):
        for query in queries:
            if query in self.pilot.cache:
                entry, key = self.pilot.cache[query]
                evidence = {"endpoint": pilot.ENDPOINT, "cacheKey": key, "date": entry["fetchedOn"]}
                # A pilot limit=1 search only establishes a positive when the pilot accepted it.
                result = (review("nominatim_cached_uniqueness_unconfirmed") if entry["response"]
                          else missing("nominatim_cached_negative"))
                return replace(result, evidence=evidence)
        return None

    def fallback(self, source, result, scope, transport, **context):
        if (source not in self.allowlist or result.status != "unresolved"
                or result.reason not in {"wikidata_district_not_found", "wikidata_settlement_not_found",
                                         "wikidata_coordinates_missing"}):
            return result
        query = fallback_query(scope, context.get("place"))
        fetched = nominatim_fallback(query, self.work, transport)
        if fetched is None:
            return result
        return osm_location(fetched[0], scope, fetched[1], fetched[2], **context)

    def district(self, source, scope, candidate, transport):
        if source in self.overrides:
            return reviewed_location(self.overrides[source], scope)
        if scope.district_id in self.pilot.districts:
            return self.pilot.accepted(self.pilot.districts[scope.district_id], scope)
        names = scope.names
        cached = self.from_cache(f"{name} district, {source[0]}, India" for name in names)
        return cached or self.fallback(source, candidate, scope, transport)

    def market(self, source, scope, prior, parent, candidate, place, transport):
        context = {"market": True, "anchor": parent.location, "place": place}
        if source in self.overrides:
            return reviewed_location(self.overrides[source], scope, market=True, anchor=parent.location)
        if prior:
            return self.pilot.accepted(prior, scope, market=True, anchor=parent.location)
        label, state = scope.district["names"]["en"], source[0]
        cached = self.from_cache((f"{place} mandi, {label}, {state}, India",
                                  f"{place}, {label}, {state}"))
        if cached:
            return cached
        if candidate is None:
            return None
        return self.fallback(source, candidate, scope, transport, **context)

    def output_row(self, source, state, entity, outcome, *, district_id=None, parent=None):
        english = source[-1]
        names = labels_at(english, None, "feed_source", None, None)
        names.update(outcome.labels)
        reviewed = next((label for tag, label in (entity or {}).get("locales", {}).items()
                         if tag.lower() == "hi" and label["reviewed"]), None)
        if reviewed and names.get("hi", {}).get("source") != "reviewed_override":
            names.update(labels_at(None, reviewed["name"], "reviewed_registry", reviewed["evidence"],
                                   None, hindi_reviewed=True))
        if "hi" not in names:
            spelling = self.pilot.transliterations.get((state and state["id"], pilot.market_name(english)))
            names.update(labels_at(None, spelling, "transliteration", "config/geo/name-transliterations.tsv", None))
        names.setdefault("hi", {"text": None, "source": None, "date": None, "evidence": None, "needsReview": True})
        row = {"sourceTuple": source, "entityId": entity and entity["id"], "stateId": state and state["id"],
               "anchor": outcome.location, "status": outcome.status, "reasonCode": outcome.reason,
               "candidateIds": outcome.candidates, "names": names, "reviewEvidence": outcome.evidence}
        if len(source) == 3:
            row.update({"displayDistrictId": district_id, "channel": None, "gate": None,
                        "feePct": None, "rightToTrade": None,
                        "districtFallback": parent.location if parent and not outcome.location else None})
        return row

    def run(self, transport=None, *, sample_districts=(), districts_only=False, allow_nominatim=False):
        district_entry = cached_query(self.frozen, DISTRICT_QUERY, None) or cached_query(
            self.work / "wikidata", DISTRICT_QUERY, transport)
        wikidata = WikidataDistricts(district_entry)
        fallback_transport = transport if allow_nominatim else None
        district_rows, market_rows = [], []
        districts = {}
        by_id = defaultdict(list)
        wd_district_counts = defaultdict(Counter)
        for row in self.inventory["districts"]:
            source = tuple(row["sourceTuple"])
            state, error = self.state_for(row)
            scope, error = (None, error) if error else self.scope_for(row, state)
            if error:
                district_rows.append(self.output_row(source, state, None, error))
                continue
            candidate, item, wd_state = wikidata.identify(scope)
            if district_entry:
                wd_district_counts[source[0]][candidate.status] += 1
            result = self.district(source, scope, candidate, fallback_transport)
            districts[source] = scope, result, item, wd_state, candidate
            by_id[scope.district_id].append(source)
            district_rows.append(self.output_row(source, state, scope.district, result))

        pending = defaultdict(list)
        for row in self.inventory["markets"]:
            source = tuple(row["sourceTuple"])
            state, error = self.state_for(row)
            if error:
                market_rows.append(self.output_row(source, state, None, error))
                continue
            prior = self.pilot.markets.get(source)
            key, error = self.identity(row, self.registry.resolve_market, source)
            entity = self.registry.markets.get(key) or prior
            if error or (key and prior and key != prior["id"]):
                error = error or review("pilot_registry_market_conflict")
                market_rows.append(self.output_row(source, state, entity, error))
                continue
            parent_key = source[:2]
            display_id = entity and entity["displayDistrictId"]
            if entity and (parent_key not in districts or districts[parent_key][0].district_id != display_id):
                alternatives = by_id.get(display_id, [])
                # A display correction may refer to an alias only when all variants give the same context.
                if alternatives and len({digest(districts[key][1].location) for key in alternatives}) == 1 and len(
                        {(districts[key][2], districts[key][3]) for key in alternatives}) == 1:
                    parent_key = alternatives[0]
                else:
                    parent_key = None
            if parent_key not in districts:
                market_rows.append(self.output_row(source, state, entity, missing("district_identity_unresolved"),
                                                   district_id=display_id))
                continue
            scope, parent, item, wd_state, district_candidate = districts[parent_key]
            if scope.state["id"] != state["id"]:
                market_rows.append(self.output_row(source, state, entity, review("state_mismatch")))
                continue
            place = pilot.market_name(source[-1])
            result = self.market(source, scope, prior, parent, None, place, fallback_transport)
            if result is None:
                if not parent.location:
                    result = missing("district_anchor_unresolved")
                elif not place:
                    result = missing("market_place_name_empty")
                elif not item:
                    reason = district_candidate.reason or "wikidata_district_not_found"
                    result = replace(district_candidate, reason=reason, labels={})
                    result = self.fallback(source, result, scope, fallback_transport,
                                           market=True, place=place, anchor=parent.location)
            if result is None:
                pending[item, wd_state].append((source, state, entity, scope, parent, place))
            else:
                market_rows.append(self.output_row(source, state, entity, result, district_id=scope.district_id,
                                                   parent=parent))

        batches = []
        for (item, wd_state), markets in sorted(pending.items()):
            by_place = defaultdict(list)
            for market in markets:
                by_place[market[-1]].append(market)
            names = sorted(by_place)
            for offset in range(0, len(names), BATCH_SIZE):
                batch = names[offset:offset + BATCH_SIZE]
                batches.append((settlement_query(item, wd_state, batch), item, wd_state,
                                [market for place in batch for market in by_place[place]]))
        sample = set(sample_districts)
        tasks = [query for query, item, _, _ in batches if not districts_only and (not sample or item in sample)]
        if transport and sample and len(tasks) > SETTLEMENT_LIMIT:
            raise ValueError("Sample exceeds the settlement request limit")
        entries = completed_queries(tasks, self.work, self.frozen, transport)
        settlement_counts = Counter()
        for query, item, wd_state, markets in batches:
            entry = entries[query] if query in entries else (
                cached_query(self.frozen, query, None) or cached_query(self.work / "wikidata", query, None))
            for source, state, entity, scope, parent, place in markets:
                result = settlement(entry, place, item, wd_state, parent.location)
                if entry:
                    settlement_counts[result.status] += 1
                result = self.fallback(source, result, scope, fallback_transport,
                                       market=True, place=place, anchor=parent.location)
                market_rows.append(self.output_row(source, state, entity, result, district_id=scope.district_id,
                                                   parent=parent))

        output = report(district_rows, market_rows, self.registry, len(batches), district_entry)
        return {**output, "inventoryDigest": digest(self.inventory), "wikidataSettlementCounts": {
            key: settlement_counts[key] for key in ("located", "in_review", "unresolved")},
                "wikidataDistrictCounts": {state: {key: counter[key] for key in
                                                  ("located", "in_review", "unresolved")}
                                           for state, counter in wd_district_counts.items()}}


def report(districts, markets, registry, batches, district_entry):
    counts = defaultdict(lambda: {"districts": Counter(), "markets": Counter()})
    queue = []
    for kind, rows in (("districts", districts), ("markets", markets)):
        rows.sort(key=lambda row: row["sourceTuple"])
        for row in rows:
            counts[row["sourceTuple"][0]][kind][row["status"]] += 1
            reasons = [row["reasonCode"]] if row["reasonCode"] else []
            if row["names"]["hi"]["needsReview"]:
                reasons.append("hindi_name_needs_review")
            if reasons:
                queue.append({"kind": kind, "sourceTuple": row["sourceTuple"], "entityId": row["entityId"],
                              "reasons": reasons, "candidateIds": row["candidateIds"],
                              "evidence": row["reviewEvidence"]})
    return {"schema": VERSION, "registryRevision": registry.revision, "districts": districts, "markets": markets,
            "coverage": {state: {kind: {status: counter[status] for status in ("located", "in_review", "unresolved")}
                                 for kind, counter in kinds.items()} for state, kinds in counts.items()},
            "reviewQueue": queue, "settlementBatches": batches, "wikidataDistrictCapture": (
                district_entry["fetchedOn"] if district_entry else None)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, default=INVENTORY)
    parser.add_argument("--registry", type=Path, default=ROOT / "config/registry")
    parser.add_argument("--online", action="store_true", help="Owner explicitly enables public Wikidata requests")
    parser.add_argument("--national", action="store_true", help="Allow the full Wikidata plan with an owner contact")
    parser.add_argument("--sample-district", action="append", default=[], metavar="QID")
    parser.add_argument("--districts-only", action="store_true", help="Fetch only the district query")
    parser.add_argument("--request-budget", type=int, default=12, help="Cap all HTTP attempts in this run")
    parser.add_argument("--resume-blocked", action="store_true", help="Acknowledge a reviewed HTTP 403/429 stop")
    parser.add_argument("--overrides", type=Path)
    parser.add_argument("--nominatim-allowlist", type=Path)
    parser.add_argument("--allow-nominatim", action="store_true", help="Owner approves small public Nominatim fallback")
    work = ROOT / "scripts/geo/.work"
    parser.add_argument("--output", type=Path, default=work / "handoff.json")
    args = parser.parse_args()
    contact = os.getenv("GEO_IMPORT_CONTACT", "").strip() if args.online else ""
    if any(character in contact for character in ("\r", "\n")):
        parser.error("Invalid GEO_IMPORT_CONTACT")
    if args.national and (not args.online or not contact or args.sample_district or args.districts_only):
        parser.error("--national requires --online and GEO_IMPORT_CONTACT, without a sample")
    if args.online and not args.national and (
            args.request_budget > SETTLEMENT_LIMIT or not (args.sample_district or args.districts_only)):
        parser.error("Online samples require --districts-only or --sample-district and a budget of at most 12 attempts")
    if args.request_budget < 1:
        parser.error("Request budget must be positive")
    if any(not QID.fullmatch(item) for item in args.sample_district):
        parser.error("--sample-district expects a Wikidata QID")
    if args.allow_nominatim and not (args.online and args.national and args.nominatim_allowlist and contact):
        parser.error("Nominatim requires owner network mode, contact and a reviewed allowlist")
    if args.output.resolve().is_relative_to((ROOT / "config").resolve()):
        parser.error("Write the MP-41 handoff outside config/")
    override_fields = {"sourceTuple", "evidence", "date", "stateId", "districtId",
                       "coordinates", "precision", "entityId", "names"}
    try:
        with pilot.exclusive_run(ROOT / "data/geo/cache"):
            transport = Requests(work / "cooldown.json", budget=args.request_budget, contact=contact,
                                 resume_blocked=args.resume_blocked) if args.online else None
            importer = Importer(read_json(args.inventory), Registry(args.registry), PilotEvidence(ROOT),
                                load_keyed(args.overrides, override_fields),
                                load_keyed(args.nominatim_allowlist, {"sourceTuple", "evidence"}, maximum=10),
                                work, ROOT / "data/geo/wikidata")
            result = importer.run(transport, sample_districts=args.sample_district,
                                  districts_only=args.districts_only,
                                  allow_nominatim=args.allow_nominatim)
            write_json(args.output, result)
    except (pilot.GeocodeError, OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"{len(result['districts'])} district tuples, {len(result['markets'])} market tuples, "
          f"{result['settlementBatches']} planned settlement batches, "
          f"{transport.count if transport else 0} network requests")


if __name__ == "__main__":
    main()
