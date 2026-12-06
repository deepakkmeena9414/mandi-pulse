"""Build candidate district anchors and market endpoints from frozen evidence."""

import argparse
import csv
import gzip
import os
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from pathlib import Path
from statistics import median, quantiles
from tempfile import TemporaryDirectory
from urllib.parse import urlencode

from pipeline.archive import write_json
from pipeline.codec import IST, ROOT, decode, digest, parse_iso_date, read_json
from pipeline.coverage import Registry
from pipeline.geography import MARKET_REVIEW_LIMIT_KM, haversine_km
from scripts.geo import geocode as pilot
from scripts.geo.build_names import DEVANAGARI_NAME, DISTRICT_SUFFIX
from scripts.geo.enrichment import (
    BATCH_SIZE, DISTRICT_QUERY, MAX_BATCH_SIZE, PAUSE_SECONDS, QID, Requests, bindings, cached_query, entity_id,
    state_settlement_query,
)
from scripts.geo.inventory import INVENTORY

FROZEN_REGISTRY = Path("data/geo/registry-mp40.json.gz")
VERSION = 2
POINT = re.compile(r"Point\(([^ ]+) ([^ ]+)\)")
SETTLEMENT_LIMIT = 40  # Upper bound for individual Wikidata sample requests.


MARKET_DESCRIPTORS = ("Uzhavar Sandhai", "F&V", "Grain", "Rythu Bazar")
DESCRIPTOR_NAMES = {label.casefold(): label for label in MARKET_DESCRIPTORS}
BRACKET = re.compile(r"\(([^()\[\]{}]*)\)")
MARKET_SUFFIX = re.compile(r"\s+Market$", re.IGNORECASE)
APMC = re.compile(r"\bAPMC\b", re.IGNORECASE)
STATUSES = ("located", "candidate", "in_review", "unresolved")


def handoff_digest(handoff: dict) -> str:
    """Pin the geography replay while retaining the full registry revision as provenance."""
    return digest({key: value for key, value in handoff.items() if key != "registryRevision"})


@dataclass(frozen=True)
class MarketName:
    place: str
    descriptors: tuple[str, ...]
    rules: tuple[str, ...]


def market_name(label: str) -> MarketName:
    descriptors = tuple(match[1] for match in BRACKET.finditer(label)
                        if match[1].strip().casefold() in DESCRIPTOR_NAMES)
    unbracketed = BRACKET.sub(lambda match: "" if match[1] in descriptors else match[0], label)
    rules = [DESCRIPTOR_NAMES[descriptor.strip().casefold()] for descriptor in descriptors]
    if any(character in unbracketed for character in "()[]{}"):
        return MarketName("", descriptors, (*rules, "review_brackets"))
    if APMC.search(unbracketed):
        rules.append("APMC")
    place = pilot.market_name(unbracketed)
    if MARKET_SUFFIX.search(place):
        rules.append("Market")
        place = MARKET_SUFFIX.sub("", place).strip()
    if not place:
        rules.append("empty")
    return MarketName(place, descriptors, tuple(rules) or ("literal",))


@dataclass(frozen=True)
class Decision:
    status: str
    reason: str | None = None
    location: dict | None = None
    candidates: tuple[str, ...] = ()
    labels: dict = field(default_factory=dict)
    evidence: dict | None = None
    candidate: dict | None = None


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
    district: dict | None
    names: tuple[str, ...]

    @property
    def district_id(self):
        return self.district["id"] if self.district else None


class WikidataDistricts:
    def __init__(self, entry: dict | None):
        self.entry = entry
        self.evidence = cache_evidence(entry) if entry else None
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
        evidence = self.evidence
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
        if not code_agrees((scope.district or {}).get("lgdCode"), values(rows, "lgd")) or len(values(rows, "lgd")) > 1:
            return replace(review("district_lgd_mismatch", [item]), evidence=evidence), None, None
        state, = states
        decision = wikidata_location(rows, evidence, "district_anchor", district=True)
        if decision.status == "in_review":
            return decision, None, None
        if scope.district is None:
            source_name = district_label(scope.names[0])
            method = ("exact_source_label" if source_name in map(district_label, values(rows, "en"))
                      else "exact_source_alias")
            payload = {**(decision.location or decision.candidate),
                       "matchMethod": method, "stateEntityId": state}
            decision = replace(decision, status="candidate", reason="registry_district_unbound", location=None,
                               candidates=(item,), evidence=evidence, candidate=payload)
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


def wikidata_location(rows, evidence, precision, *, district=False):
    item = entity_id(rows[0]["item"])
    day = evidence["date"]
    english, hindi = one(rows, "en"), one(rows, "hi")
    if hindi and district:
        hindi = DISTRICT_SUFFIX.sub("", hindi)
    names = labels_at(english, hindi, "wikidata", {"entityId": item, **evidence}, day)
    points = values(rows, "point")
    wkt = POINT.fullmatch(next(iter(points))) if len(points) == 1 else None
    coordinates = pilot.point({"lon": wkt[1], "lat": wkt[2]}) if wkt else None
    if points and coordinates is None:
        return replace(review("invalid_or_conflicting_coordinates", [item]), labels=names, evidence=evidence)
    codes = {key: sorted(values(rows, key)) for key in ("lgd", "census1991", "census2001", "census2011")}
    location = located(coordinates, "wikidata", item, day, precision, evidence, names,
                       **({"codes": codes} if district else {}))
    if not points:
        return Decision("unresolved", "wikidata_coordinates_missing", candidates=(item,),
                        labels=names, evidence=evidence, candidate=location.location if district else None)
    return location


class SettlementEvidence:
    def __init__(self, entry, district_ids):
        self.evidence = cache_evidence(entry) if entry else None
        self.district_ids = district_ids
        self.matches = defaultdict(list)
        if entry:
            for row in bindings(entry["response"]):
                self.matches[row.get("matched")].append(row)

    def decide(self, place, district, state, anchor=None, *, check_anchor=True) -> Decision:
        if self.evidence is None:
            return missing("wikidata_settlement_cache_missing")
        matches = defaultdict(list)
        for row in self.matches.get(place, ()):
            row_district = entity_id(row.get("district"))
            if row_district == district or row_district not in self.district_ids:
                matches[entity_id(row["item"])].append(row)
        if not matches:
            return replace(missing("wikidata_settlement_not_found"), evidence=self.evidence)
        for key, expected in (("state", state), ("district", district)):
            if any(entity_id(row.get(key)) != expected for rows in matches.values() for row in rows):
                return replace(review(f"{key}_mismatch", matches), evidence=self.evidence)
        if len(matches) != 1:
            return replace(review("settlement_homonym", matches), evidence=self.evidence)
        result = wikidata_location(next(iter(matches.values())), self.evidence, "locality")
        return within_anchor(result, anchor) if check_anchor else result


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
            negative = review(reason, osm_ids(entry["response"])) if reason else missing("nominatim_cached_negative")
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


def osm_ids(results):
    return [f"{osm_type}/{osm_id}" for result in results
            if (osm_type := result.get("osm_type")) in {"node", "way", "relation"}
            and type(osm_id := result.get("osm_id")) is int and osm_id > 0]


def osm_location(results, scope, day, cache_key, *, market=False, place=None, anchor=None, reviewed=None):
    evidence = {"endpoint": pilot.ENDPOINT, "cacheKey": cache_key, "date": day}
    candidates = osm_ids(results)

    def rejected(reason):
        return replace(review(reason, candidates), evidence=evidence)

    if not results:
        return replace(missing("nominatim_cached_negative"), evidence=evidence)
    if len(results) != 1:
        return rejected("nominatim_multiple_candidates")
    result, = results
    address = result.get("address") or {}
    state_name = address.get("state")
    if (address.get("country_code") != "in" or state_name not in scope.state["searchNames"]
            or address.get("ISO3166-2-lvl4", scope.state["adminCode"]) != scope.state["adminCode"]):
        return rejected("state_mismatch")
    coordinates = pilot.point(result)
    if coordinates is None:
        return rejected("invalid_or_conflicting_coordinates")
    if not candidates:
        return rejected("nominatim_identity_missing")
    item, = candidates
    district_names = {district_label(name) for name in scope.names}
    if market:
        district_name = address.get("state_district") or address.get("county")
        if district_name and district_label(district_name) not in district_names:
            return rejected("district_mismatch")
        method = pilot.location_method(result)
        if reviewed:
            if reviewed["osmSource"] != "https://www.openstreetmap.org/" + item or method != reviewed["method"]:
                return rejected("reviewed_osm_identity_changed")
            evidence["review"] = reviewed["identitySource"]
        elif not district_name:
            return rejected("nominatim_district_missing")
        elif place not in pilot.names_of(result):
            return rejected("market_identity_unconfirmed")
        if method is None:
            return rejected("nominatim_endpoint_class")
        precision = "locality" if method == "osm_town" else "market_site"
    else:
        official = (result.get("namedetails") or {}).get("official_name", "")
        if (result.get("category"), result.get("type"), result.get("place_rank")) != ("boundary", "administrative", 10):
            return rejected("nominatim_endpoint_class")
        if result.get("addresstype") not in pilot.DISTRICT_TYPES and not official.endswith(" District"):
            return rejected("nominatim_endpoint_class")
        if not district_names.intersection(district_label(name) for name in pilot.names_of(result)):
            return rejected("district_mismatch")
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

    def has_registry_history(self, kind, source):
        # The validated index retains closed and pending aliases. A retired spelling cannot
        # recover pilot geography through a gap in either feed.
        return any((kind, feed, source) in self.registry._aliases for feed in ("daily", "historical"))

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
        if key is None and self.has_registry_history("district", source):
            return None, missing("registry_binding_missing_for_observation")
        pilot_id = self.pilot.district_id(*source)
        if key and pilot_id and key != pilot_id:
            return None, review("pilot_registry_district_conflict")
        district_id = key or pilot_id
        if district_id is None:
            return DistrictScope(state, None, (source[1],)), None
        scope = self.scope_by_id(state, district_id, source[1])
        return (scope, None) if scope else (None, review("state_mismatch"))

    def scope_by_id(self, state, district_id, source_name=None):
        prior = self.pilot.districts.get(district_id)
        district = self.registry.districts.get(district_id) or prior
        if district is None or district["stateId"] != state["id"]:
            return None
        names = {district["names"]["en"], *self.pilot.search["districts"].get(district_id, [])}
        if source_name:
            names.add(source_name)
        if prior:
            names.add(prior["sourceLabel"])
        return DistrictScope(state, district, tuple(sorted(names)))

    def from_cache(self, queries):
        for query in queries:
            if query in self.pilot.cache:
                entry, key = self.pilot.cache[query]
                evidence = {"endpoint": pilot.ENDPOINT, "cacheKey": key, "date": entry["fetchedOn"]}
                # A pilot limit=1 search only establishes a positive when the pilot accepted it.
                result = (review("nominatim_cached_uniqueness_unconfirmed", osm_ids(entry["response"]))
                          if entry["response"] else missing("nominatim_cached_negative"))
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
        if scope.district_id is None:
            return candidate
        if source in self.overrides:
            return reviewed_location(self.overrides[source], scope)
        if scope.district_id in self.pilot.districts:
            return self.pilot.accepted(self.pilot.districts[scope.district_id], scope)
        if candidate.location:
            point = candidate.location
            candidate = replace(candidate, status="candidate", reason="anchor_precision_unverified", location=None,
                                candidates=(point["entityId"],), evidence=point["evidence"], candidate=point)
        names = scope.names
        cached = self.from_cache(f"{name} district, {source[0]}, India" for name in names)
        return cached or self.fallback(source, candidate, scope, transport)

    def market_from_reviewed_sources(self, source, scope, prior, parent, place):
        if source in self.overrides:
            return reviewed_location(self.overrides[source], scope, market=True, anchor=parent.location)
        if prior:
            return self.pilot.accepted(prior, scope, market=True, anchor=parent.location)
        if not place:
            return None
        label, state = scope.district["names"]["en"], source[0]
        cached = self.from_cache((f"{place} mandi, {label}, {state}, India",
                                  f"{place}, {label}, {state}"))
        return cached

    def output_row(self, source, state, entity, outcome, *, district_id=None, parent=None,
                   name=None, dependency=None):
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
        if outcome.candidate:
            row["candidate"] = outcome.candidate
        if len(source) == 3:
            row.update({"displayDistrictId": district_id, "channel": None, "gate": None,
                        "feePct": None, "rightToTrade": None,
                        "districtFallback": parent.location if parent and not outcome.location else None,
                        "sourceDeclaredDescriptors": list(name.descriptors) if name else []})
            if dependency:
                row["dependsOnDistrictCandidate"] = dependency
        return row

    def districts(self, wikidata, transport):
        rows, contexts = [], {}
        counts = defaultdict(Counter)
        aliases = defaultdict(list)
        for observation in self.inventory["districts"]:
            source = tuple(observation["sourceTuple"])
            state, error = self.state_for(observation)
            scope, error = (None, error) if error else self.scope_for(observation, state)
            if error:
                rows.append(self.output_row(source, state, None, error))
                if wikidata.entry:
                    counts[source[0]][error.status] += 1
                continue
            match, item, wd_state = wikidata.identify(scope)
            if wikidata.entry:
                counts[source[0]]["candidate" if item else match.status] += 1
            if item and item in wikidata.names.get(district_label(source[1]), ()):
                aliases[state["id"], item].append(source)
            result = self.district(source, scope, match, transport)
            contexts[source] = DistrictContext(source, scope, result, item, wd_state, match)
            rows.append(self.output_row(source, state, scope.district, result))

        for row in rows:
            if row["status"] == "candidate":
                candidate = row["candidate"]
                candidate["otherSourceTuples"] = sorted(
                    source for source in aliases[row["stateId"], candidate["entityId"]]
                    if source != row["sourceTuple"]
                )
        return rows, contexts, counts

    def display_context(self, state, district_id, contexts, corrections, wikidata, transport):
        if district_id is None:
            return None
        if contexts:
            # Multiple raw spellings must yield the same display context.
            signatures = {(digest(context.result.location), context.item, context.wd_state)
                          for context in contexts}
            return contexts[0] if len(signatures) == 1 else None
        key = state["id"], district_id
        if key not in corrections:
            scope = self.scope_by_id(state, district_id)
            if scope is None:
                return None
            source = (state["names"]["en"], scope.district["names"]["en"])
            match, item, wd_state = wikidata.identify(scope)
            result = self.district(source, scope, match, transport)
            corrections[key] = DistrictContext(source, scope, result, item, wd_state, match)
        return corrections[key]

    def market_contexts(self, districts, corrections, wikidata, transport):
        by_id = defaultdict(list)
        for context in districts.values():
            if context.scope.district_id is not None:
                by_id[context.scope.district_id].append(context)
        for observation in self.inventory["markets"]:
            source = tuple(observation["sourceTuple"])
            name = market_name(source[-1])
            state, error = self.state_for(observation)
            if not state:
                yield MarketContext(source, state, None, name, result=error)
                continue
            key, error = self.identity(observation, self.registry.resolve_market, source)
            prior = self.pilot.markets.get(source)
            if key is None and self.has_registry_history("market", source):
                prior = None
                error = error or missing("registry_binding_missing_for_observation")
            entity = self.registry.markets.get(key) or prior
            if error or (key and prior and key != prior["id"]):
                yield MarketContext(source, state, entity, name,
                                    result=error or review("pilot_registry_market_conflict"))
                continue
            context = districts.get(source[:2])
            if entity:
                display_id = entity["displayDistrictId"]
                if not context or context.scope.district_id is None or context.scope.district_id != display_id:
                    context = self.display_context(state, display_id, by_id.get(display_id),
                                                   corrections, wikidata, transport)
            if not context:
                result = review("market_place_qualifier") if "review_brackets" in name.rules else missing(
                    "district_identity_unresolved")
                yield MarketContext(source, state, entity, name, result=result)
                continue
            scope, parent = context.scope, context.result
            if scope.state["id"] != state["id"]:
                yield MarketContext(source, state, entity, name, result=review("state_mismatch"))
                continue
            result = None
            if scope.district_id is not None:
                result = self.market_from_reviewed_sources(source, scope, prior, parent, name.place)
            if "review_brackets" in name.rules:
                if result and result.location:
                    result = replace(result, reason="market_place_qualifier")
                else:
                    result = Decision("in_review", "market_place_qualifier",
                                      candidates=result.candidates if result else (),
                                      evidence=result.evidence if result else None)
            if result is None:
                if not context.settlement_reference:
                    result = missing("district_anchor_unresolved")
                elif not name.place:
                    result = missing("market_place_name_empty")
                elif not context.item:
                    result = replace(context.match, labels={})
                    result = self.fallback(source, result, scope, transport,
                                           market=True, place=name.place, anchor=parent.location)
            audit = (prior if prior and prior["method"] != "district_fallback" and prior["routePoint"]
                     and name.place and context.item else None)
            yield MarketContext(source, state, entity, name, context, result, audit)

    def run(self, transport=None, *, sample_districts=(), sample_states=(), districts_only=False,
            allow_nominatim=False, batch_size=BATCH_SIZE):
        if not 1 <= batch_size <= MAX_BATCH_SIZE:
            raise ValueError(f"Settlement batch size must be between 1 and {MAX_BATCH_SIZE}")
        district_entry = cached_query(self.frozen, DISTRICT_QUERY, None) or cached_query(
            self.work / "wikidata", DISTRICT_QUERY, transport)
        wikidata = WikidataDistricts(district_entry)
        fallback_transport = transport if allow_nominatim else None
        district_rows, districts, district_counts = self.districts(wikidata, fallback_transport)
        market_rows = []
        pending = defaultdict(lambda: defaultdict(list))
        name_counts = Counter()
        market_names = []
        corrections = {}
        for market in self.market_contexts(districts, corrections, wikidata, fallback_transport):
            name_counts.update(set(market.name.rules))
            market_names.append((market.source, asdict(market.name)))
            if market.result is None or market.audit:
                district = market.district
                pending[district.wd_state][district.item, market.name.place].append(market)
            else:
                market_rows.append(self.market_row(market, market.result))

        batches = []
        for wd_state, by_place in sorted(pending.items()):
            pairs = sorted(by_place)
            for offset in range(0, len(pairs), batch_size):
                batch = pairs[offset:offset + batch_size]
                batches.append((state_settlement_query(wd_state, batch), wd_state, batch, by_place))
        tasks = []
        district_sample, state_sample = set(sample_districts), set(sample_states)
        for query, _, batch, by_place in batches:
            if districts_only:
                break
            if district_sample or state_sample:
                if not any(pair[0] in district_sample or any(
                        market.state["id"] in state_sample for market in by_place[pair]) for pair in batch):
                    continue
            tasks.append(query)
        if transport and (district_sample or state_sample) and len(tasks) > SETTLEMENT_LIMIT:
            raise ValueError("Sample exceeds the settlement request limit")
        entries = completed_queries(tasks, self.work, self.frozen, transport)
        settlement_counts = Counter()
        sample_counts = defaultdict(Counter)
        accuracy = []
        for query, wd_state, batch, by_place in batches:
            entry = entries[query] if query in entries else (
                cached_query(self.frozen, query, None) or cached_query(self.work / "wikidata", query, None))
            evidence = SettlementEvidence(entry, {item for item, _ in batch})
            for item, place in batch:
                for market in by_place[item, place]:
                    context = market.district
                    result = market.result
                    if market.audit and entry:
                        audit = evidence.decide(place, item, wd_state, check_anchor=False)
                        sample_counts[market.source[0]]["pilot_tested"] += 1
                        if audit.location:
                            sample_counts[market.source[0]]["pilot_matched"] += 1
                            accuracy.append(pilot_distance(market, audit.location))
                    if result is None:
                        result = evidence.decide(place, item, wd_state, context.settlement_reference)
                        if context.result.status == "candidate" and result.location:
                            result = replace(result, status="candidate", reason=context.result.reason,
                                             candidates=(result.location["entityId"],),
                                             evidence=result.location["evidence"],
                                             candidate={**result.location, "matchMethod": "exact_settlement_name"},
                                             location=None)
                        if entry:
                            settlement_counts[result.status] += 1
                            sample_counts[market.source[0]][result.status] += 1
                        if context.scope.district_id is not None:
                            result = self.fallback(market.source, result, context.scope, fallback_transport,
                                                   market=True, place=place, anchor=context.result.location)
                    market_rows.append(self.market_row(market, result))

        # Pilot precedence and missing settlement responses can hide changes in exact matching.
        matching_digest = digest({
            "districtMatches": [(context.source, context.item, context.wd_state, asdict(context.match))
                                for context in (*districts.values(), *corrections.values())],
            "marketNames": market_names,
            "settlementPlan": [
                (query, [[(market.source, market.result is None, market.audit is not None)
                          for market in by_place[pair]] for pair in batch])
                for query, _, batch, by_place in batches
            ],
        })
        output = report(district_rows, market_rows, self.registry, len(batches), district_entry)
        return {**output, "inventoryDigest": digest(self.inventory), "marketNameRules": dict(name_counts),
                "matchingSha256": matching_digest,
                "wikidataSettlementCounts": {key: settlement_counts[key] for key in STATUSES},
                "wikidataSettlementByState": {state: dict(counts) for state, counts in sample_counts.items()},
                "pilotAccuracy": accuracy_report(accuracy),
                "settlementBatchSize": batch_size,
                "settlementDistrictPlacePairs": sum(len(places) for places in pending.values()),
                "wikidataDistrictCounts": {state: {key: counter[key] for key in STATUSES}
                                           for state, counter in district_counts.items()}}

    def market_row(self, market, result):
        context = market.district
        parent = context.result if context else None
        dependency = None
        if parent and parent.status == "candidate":
            dependency = {"entityId": context.item, "sourceTuple": context.source,
                          "evidence": parent.evidence}
        display_id = (context.scope.district_id if context else market.entity and market.entity["displayDistrictId"])
        return self.output_row(market.source, market.state, market.entity, result, district_id=display_id,
                               parent=parent, name=market.name, dependency=dependency)


@dataclass(frozen=True)
class DistrictContext:
    source: tuple[str, ...]
    scope: DistrictScope
    result: Decision
    item: str | None
    wd_state: str | None
    match: Decision

    @property
    def settlement_reference(self):
        # A candidate point checks a candidate settlement, without supplying a route fallback.
        point = self.result.location or self.result.candidate
        return point if point and point["coordinates"] is not None else None


@dataclass(frozen=True)
class MarketContext:
    source: tuple[str, ...]
    state: dict | None
    entity: dict | None
    name: MarketName
    district: DistrictContext | None = None
    result: Decision | None = None
    audit: dict | None = None


def pilot_distance(market, point):
    prior = market.audit
    km = haversine_km(prior["routePoint"], point["coordinates"])
    return {"sourceTuple": market.source, "distanceKm": km, "pilotMarketId": prior["id"],
            "pilotCoordinates": prior["routePoint"], "pilotDate": prior["routePointFetchedOn"],
            "wikidataCoordinates": point["coordinates"], "wikidataEntityId": point["entityId"],
            "evidence": point["evidence"]}


def accuracy_report(samples):
    values = sorted(row["distanceKm"] for row in samples)
    return {"pairedMarkets": len(values), "medianKm": median(values) if values else None,
            "p90Km": quantiles(values, n=10, method="inclusive")[-1] if len(values) > 1 else next(iter(values), None),
            "maxKm": max(values, default=None),
            "above10Km": sorted((row for row in samples if row["distanceKm"] > 10),
                                key=lambda row: (-row["distanceKm"], row["sourceTuple"]))}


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
            "coverage": {state: {kind: {status: counter[status] for status in STATUSES}
                                 for kind, counter in kinds.items()} for state, kinds in counts.items()},
            "reviewQueue": queue, "settlementBatches": batches, "wikidataDistrictCapture": (
                district_entry["fetchedOn"] if district_entry else None)}


def frozen_registry(root: Path = ROOT) -> Registry:
    snapshot = decode(gzip.decompress((root / FROZEN_REGISTRY).read_bytes()))
    with TemporaryDirectory() as directory:
        staging = Path(directory)
        for name in ("states", "commodities", "districts", "markets", "aliases"):
            write_json(staging / f"{name}.json", snapshot[name])
        return Registry(staging)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, default=INVENTORY)
    parser.add_argument("--registry", type=Path, help="Override the frozen MP-40 registry snapshot")
    parser.add_argument("--online", action="store_true", help="Owner explicitly enables public Wikidata requests")
    parser.add_argument("--national", action="store_true", help="Allow the full Wikidata plan with an owner contact")
    parser.add_argument("--sample-district", action="append", default=[], metavar="QID")
    parser.add_argument("--sample-state", action="append", default=[], metavar="STATE_ID")
    parser.add_argument("--pause-seconds", type=int, default=PAUSE_SECONDS)
    parser.add_argument("--batch-size", type=int, default=BATCH_SIZE)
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
    if args.national and (not args.online or args.sample_district or args.sample_state or args.districts_only):
        parser.error("--national requires --online, without a sample")
    if args.online and not args.national and (
            args.request_budget > SETTLEMENT_LIMIT or not (args.sample_district or args.sample_state or args.districts_only)):
        parser.error("Online samples require a district or state selector and a budget of at most 40 attempts")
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
            pause = max(16, args.pause_seconds) if args.allow_nominatim else args.pause_seconds
            transport = Requests(work / "cooldown.json", budget=args.request_budget, contact=contact,
                                 resume_blocked=args.resume_blocked, pause_seconds=pause) if args.online else None
            registry = Registry(args.registry) if args.registry else frozen_registry()
            if unknown := sorted(set(args.sample_state) - registry.states.keys()):
                parser.error(f"Unknown --sample-state IDs: {', '.join(unknown)}")
            importer = Importer(read_json(args.inventory), registry, PilotEvidence(ROOT),
                                load_keyed(args.overrides, override_fields),
                                load_keyed(args.nominatim_allowlist, {"sourceTuple", "evidence"}, maximum=10),
                                work, ROOT / "data/geo/wikidata")
            result = importer.run(transport, sample_districts=args.sample_district, sample_states=args.sample_state,
                                  districts_only=args.districts_only,
                                  allow_nominatim=args.allow_nominatim, batch_size=args.batch_size)
            write_json(args.output, result)
    except (pilot.GeocodeError, OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"{len(result['districts'])} district tuples, {len(result['markets'])} market tuples, "
          f"{result['settlementBatches']} planned settlement batches, "
          f"{transport.count if transport else 0} network requests")


if __name__ == "__main__":
    main()
