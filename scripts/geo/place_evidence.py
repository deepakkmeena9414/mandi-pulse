"""Validate cached identity and endpoint evidence for the national place build."""

import gzip
import re
from collections import defaultdict
from dataclasses import dataclass, replace
from pathlib import Path
from urllib.parse import urlencode

from pipeline.codec import decode, digest, read_json
from scripts.geo import geocode
from scripts.geo.enrichment import (
    DISTRICT_QUERY, WDQS, cached_query, entity_id, state_settlement_query,
)
from scripts.geo.import_geography import (
    POINT, DistrictScope, SettlementEvidence, district_label, legacy_options, missing, one,
    osm_ids, osm_location, review, reviewed_location, values, within_anchor,
)

SETTLEMENT_HEADER = re.compile(r"# geography settlements v4, state (Q[1-9][0-9]*)\n")
ENGLISH_PAIR = re.compile(r'\(wd:(Q[1-9][0-9]*) ("(?:[^"\\]|\\.)*")@en\)')
DISTRICT_QUERY_VERSION = DISTRICT_QUERY.splitlines()[0].removeprefix("# ")


@dataclass(frozen=True)
class DistrictIdentity:
    name: str
    reason: str | None
    evidence: str
    candidate: dict | None = None
    candidate_ids: tuple[str, ...] = ()
    hindi: str | None = None

    @property
    def lgd(self):
        return self.candidate["lgdCode"] if self.candidate else None


def district_points(rows):
    points = []
    for raw in sorted(values(rows, "point")):
        wkt = POINT.fullmatch(raw)
        point = geocode.point({"lon": wkt[1], "lat": wkt[2]}) if wkt else None
        if point is not None:
            points.append(point)
    return points


def district_identity(wikidata, scope: DistrictScope, raw, *, alias=None, hold=None) -> DistrictIdentity:
    cache = wikidata.evidence
    reference = f'data/geo/wikidata/{cache["cacheKey"]} ({DISTRICT_QUERY_VERSION}, {cache["date"]})'
    if hold:
        return DistrictIdentity(raw, hold["reason"], reference)
    ids = ({alias["item"]} if alias else
           set().union(*(wikidata.names[district_label(name)] for name in scope.names)))
    if not ids:
        return DistrictIdentity(raw, "wikidata_district_not_found", reference)
    state = scope.state
    eligible = [
        item for item in ids if item in wikidata.items and
        (state["adminCode"] in values(wikidata.items[item], "stateIso") or
         (not values(wikidata.items[item], "stateIso") and
          values(wikidata.items[item], "stateEn") & state["searchNames"]))
    ]
    if not eligible:
        return DistrictIdentity(raw, "state_mismatch", reference, candidate_ids=tuple(sorted(ids)))
    if len(eligible) > 1:
        return DistrictIdentity(raw, "district_homonym", reference, candidate_ids=tuple(sorted(eligible)))

    item, = eligible
    rows = wikidata.items[item]
    parents = {entity_id(row.get("state")) for row in rows}
    if (len(parents) != 1 or None in parents or values(rows, "stateIso") - {state["adminCode"]}
            or values(rows, "stateLgd") != {str(state["lgdCode"])}):
        return DistrictIdentity(raw, "state_mismatch", reference, candidate_ids=(item,))
    code = one(rows, "lgd")
    if not code or not re.fullmatch(r"[1-9][0-9]*", code):
        return DistrictIdentity(raw, "district_lgd_unverified", reference, candidate_ids=(item,))
    name = one(rows, "en")
    if not name:
        return DistrictIdentity(raw, "cached_district_label_missing", reference, candidate_ids=(item,))
    if alias and alias.get("displayName") not in (None, name) and alias["displayName"] not in {
        district_label(label) for label in values(rows, "alias")
    }:
        raise ValueError(f"Unattested display spelling for {raw}")

    points = district_points(rows)
    candidate = {**cache, "source": "wikidata", "entityId": item, "queryVersion": DISTRICT_QUERY_VERSION,
                 "lgdCode": int(code), "stateEntityId": next(iter(parents)), "coordinateCandidates": points,
                 "coordinates": points[0] if len(values(rows, "point")) == len(points) == 1 else None}
    reference += f"; https://www.wikidata.org/wiki/{item}; LGD {code}"
    if alias:
        reference += f'; config/geo/place-review.json ({alias["reason"]})'
    return DistrictIdentity(
        (alias or {}).get("displayName", district_label(name)), None, reference, candidate, (item,), one(rows, "hi"),
    )


class SettlementCache:
    """Use only exact pairs from a valid MP-40 query, including refreshed batch layouts."""

    def __init__(self, directory: Path):
        self.batches = defaultdict(list)
        files = sorted(directory.glob("*.json")) + sorted(directory.glob("*.json.gz"))
        for path in files:
            content = path.read_bytes()
            entry = decode(gzip.decompress(content) if path.suffix == ".gz" else content)
            query = entry["query"]
            header = SETTLEMENT_HEADER.match(query)
            if not header:
                continue
            state = header[1]
            pairs = [(item, decode(text)) for item, text in ENGLISH_PAIR.findall(query)]
            if query != state_settlement_query(state, pairs):
                raise ValueError("Invalid cached settlement query")
            key = digest({"endpoint": WDQS, "query": query})
            if path.name not in (f"{key}.json", f"{key}.json.gz"):
                raise ValueError("Cached settlement filename disagrees with query")
            index = SettlementEvidence(cached_query(directory, query, None), {item for item, _ in pairs})
            for item, place in set(pairs):
                self.batches[state, item, place].append(index)

    def endpoint(self, identity, place, anchor):
        if not identity.candidate:
            return missing("district_identity_unresolved")
        item, state = (identity.candidate[key] for key in ("entityId", "stateEntityId"))
        batches = self.batches[state, item, place]
        results = [batch.decide(place, item, state, check_anchor=False) for batch in batches]
        errors = [result for result in results if result.status == "in_review"]
        if errors:
            return errors[0]
        located = [result for result in results if result.location]
        if not located:
            return results[0] if results else missing("wikidata_settlement_cache_missing")
        signatures = {(result.location["entityId"], tuple(result.location["coordinates"])) for result in located}
        if len(signatures) > 1:
            return review("conflicting_cached_settlements", [item for item, _ in signatures])
        if any(result.candidates and set(result.candidates) != {located[0].location["entityId"]} for result in results):
            return review("conflicting_cached_settlements", [item for result in results for item in result.candidates])
        result = max(located, key=lambda result: result.location["date"])
        return within_anchor(result, anchor) if anchor else result


def reviewed_endpoint(override, scope, *, market=False, anchor=None):
    # The override verifies its own site and identity. Apply the distance gate when a district anchor exists.
    check_anchor = anchor or override
    return reviewed_location(override, scope, market=market, anchor=check_anchor)


def cached_osm(root: Path, approval, scope, *, market=False, place=None, anchor=None):
    key = approval["cacheKey"]
    if not re.fullmatch(r"[0-9a-f]{64}", key):
        raise ValueError("Invalid Nominatim cache key")
    entry = read_json(root / "data/geo/cache/national-nominatim" / f"{key}.json")
    url = geocode.ENDPOINT + "?" + urlencode({**legacy_options(entry["query"]), "limit": 10})
    if entry["url"] != url or digest(url) != key:
        raise ValueError("Cached Nominatim URL disagrees with the review")
    results = entry["response"]
    if osm_ids(results) != [approval["entityId"]] or len(results) != 1:
        return review("reviewed_osm_identity_changed", osm_ids(results))
    point = geocode.point(results[0])
    if not point:
        return review("invalid_or_conflicting_coordinates", [approval["entityId"]])
    decision = osm_location(results, scope, entry["fetchedOn"], key, market=market,
                            place=place, anchor=anchor or {"coordinates": point})
    if decision.location:
        decision.location["evidence"]["review"] = approval["evidence"]
    return decision


def district_without_point(identity):
    if identity.reason:
        return replace(review(identity.reason, identity.candidate_ids), evidence={"review": identity.evidence})
    candidate = identity.candidate
    if not candidate["coordinates"] and candidate["coordinateCandidates"]:
        return review("invalid_or_conflicting_coordinates", identity.candidate_ids)
    if not candidate["coordinates"]:
        return missing("wikidata_coordinates_missing")
    return missing("anchor_precision_unverified")
