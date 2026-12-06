#!/usr/bin/env python3
"""One-off geocoding of public pilot labels from the saved price snapshots."""

import argparse
import fcntl
import json
import os
import re
import sys
import time
import unicodedata
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from pipeline.archive import atomic_write, write_json
from pipeline.codec import IST, digest, encode, read_json
from pipeline.geography import MARKET_REVIEW_LIMIT_KM, district_neighbours, haversine_km

ENDPOINT = "https://nominatim.openstreetmap.org/search"
POLICY = "https://operations.osmfoundation.org/policies/nominatim/"
ATTRIBUTION = "© OpenStreetMap contributors"
USER_AGENT = "geo-import-script/1.0"
REQUEST_INTERVAL_SECONDS = 15.1
DISTRICT_TYPES = {"state_district", "county", "district"}
TOWN_TYPES = {"city", "town", "village", "hamlet", "suburb", "locality", "municipality", "city_district"}
MARKET_NAME_WORDS = {
    "agricultural", "anaj", "anajmandi", "apmc", "commission", "committee", "dana", "danamandi",
    "f", "fruit", "galla", "gallamandi", "grain", "krishi", "m", "mandee", "mandi", "market",
    "naveen", "new", "produce", "sabji", "sabjimandi", "sabzi", "sabzimandi", "samiti", "sthal",
    "upaj", "v", "vegetable",
}


class GeocodeError(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@contextmanager
def exclusive_run(cache_dir: Path):
    """Hold one lock for both network and output operations with this cache."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    with (cache_dir / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


class Nominatim:
    def __init__(self, cache_dir: Path, *, online: bool, endpoint: str = ENDPOINT):
        self.cache_dir = cache_dir
        self.online = online
        self.endpoint = endpoint
        self.opener = build_opener(NoRedirect())
        self.last_request_finished = None
        self.requests = 0

    def search(self, query: str) -> tuple[list[dict], str]:
        url = self.endpoint + "?" + urlencode({
            "format": "jsonv2", "countrycodes": "in", "limit": 1, "q": query,
            "addressdetails": 1, "namedetails": 1, "accept-language": "en",
        })
        path = self.cache_dir / (digest(url) + ".json")
        if path.exists():
            entry = read_json(path)
        elif not self.online:
            raise GeocodeError(f"Offline cache miss for {query!r}")
        else:
            entry = self._fetch(url, query)
            write_json(path, entry)

        if entry["status"] != 200:
            raise GeocodeError(f"Cached HTTP {entry['status']} for {query!r}. Collection stopped.")
        results = entry["response"]
        if not isinstance(results, list) or len(results) > 1 or any(not isinstance(r, dict) for r in results):
            raise GeocodeError(f"Unexpected cached Nominatim response for {query!r}")
        return results, entry["fetchedOn"]

    def _fetch(self, url: str, query: str) -> dict:
        contact = os.getenv("GEO_IMPORT_CONTACT", "").strip()
        if not contact:
            raise GeocodeError("Set GEO_IMPORT_CONTACT before an owner-run Nominatim request")
        if self.last_request_finished is not None:
            remaining = REQUEST_INTERVAL_SECONDS - (time.monotonic() - self.last_request_finished)
            if remaining > 0:
                time.sleep(remaining)

        self.requests += 1
        try:
            with self.opener.open(Request(url, headers={"User-Agent": f"{USER_AGENT} ({contact})"}),
                                  timeout=25) as response:
                status, data = response.status, response.read()
        except HTTPError as error:
            with error:
                status, data = error.code, error.read()
        except (OSError, URLError) as error:
            raise GeocodeError(f"Request failed for {query!r}: {error}") from error
        finally:
            self.last_request_finished = time.monotonic()
        print(f"{self.requests}: HTTP {status} {query}", flush=True)
        try:
            body = json.loads(data)
        except (ValueError, UnicodeDecodeError):
            body = data.decode("utf-8", errors="replace")
        return {"url": url, "query": query, "status": status, "response": body,
                "fetchedOn": datetime.now(IST).date().isoformat()}


def slug(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")


def market_name(label: str) -> str:
    return re.sub(r"\s*\bAPMC\b", "", label, flags=re.IGNORECASE).strip()


def name_words(label: str) -> tuple[str, ...]:
    plain = unicodedata.normalize("NFKD", label).encode("ascii", "ignore").decode()
    return tuple(re.findall(r"[a-z0-9]+", plain.casefold()))


def names_of(result: dict) -> list[str]:
    details = result.get("namedetails") or {}
    alternates = [details.get(key, "") for key in ("name:en", "official_name", "alt_name")]
    return [result.get("name") or "", *(name for value in alternates for name in value.split(";"))]


def district_name_key(label: str) -> str:
    return "".join(word for word in name_words(label) if word != "district")


def registry(root: Path) -> tuple[dict, dict]:
    config = read_json(root / "config/coverage.json")
    geography = read_json(root / config["geographySource"])
    overrides_path = root / "config/geo/search-overrides.json"
    search_overrides = read_json(overrides_path) if overrides_path.exists() else {}
    district_search_names = search_overrides.get("districts", {})
    market_search_overrides = search_overrides.get("markets", {})
    aliases = {(state, raw): canonical for state, raw, canonical in geography["district_aliases"]}
    overrides = {tuple(source): district for source, district in geography["market_districts"]}
    states = {state["sourceLabel"]: state["id"] for state in config["states"]}
    crops = {crop["sourceLabel"]: crop for crop in config["crops"]}
    existing_districts = {(district["stateId"], district["sourceLabel"]): district
                          for district in config["districts"]}
    existing_markets = {tuple(market["sourceTuple"]): market for market in config["markets"]}
    raw_markets = defaultdict(set)
    for path in sorted((root / "data/snapshots").glob("????-??-??.json")):
        snapshot = read_json(path)
        for row in snapshot.get("records", []):
            if row["state"] in states:
                raw_markets[row["state"], row["district"], row["market"]].add(row["commodity"])
    if not raw_markets:
        raise GeocodeError("No pilot market records found in the snapshots")

    districts, markets = {}, {}

    def add_district(state: str, raw_name: str) -> dict:
        state_id = states[state]
        label = aliases.get((state, raw_name), raw_name)
        existing = existing_districts.get((state_id, label), {})
        district_id = existing.get("id", f"{state_id}-{slug(label)}")
        district = districts.setdefault(district_id, {
            "id": district_id, "stateId": state_id, "state": state,
            "sourceLabel": label, "names": existing.get("names", {"en": label, "hi": label}),
            "searchLabels": [label, *district_search_names.get(district_id, [])],
        })
        return district

    for source, commodities in sorted(raw_markets.items()):
        state, raw_district, raw_market = source
        district = add_district(state, raw_district)
        if source in overrides:
            district = add_district(state, overrides[source])
        existing = existing_markets.get(source, {})
        market_id = existing.get("id", f"{states[state]}-source-{digest(source)[:24]}")
        name = market_name(raw_market)
        crop_ids = sorted(crop["id"] for label, crop in crops.items()
                          if label in commodities and states[state] in crop.get("stateIds", states.values()))
        markets[market_id] = {
            "id": market_id, "sourceTuple": source, "displayDistrictId": district["id"],
            "names": existing.get("names", {"en": name, "hi": name}), "cropIds": crop_ids,
            "channel": "wholesale" if re.search(r"\bAPMC\b|^Krishi Upaj Mandi Samiti\b", raw_market) else None,
        }
        if market_id in market_search_overrides:
            markets[market_id]["searchOverride"] = market_search_overrides[market_id]
    return districts, markets


def point(result: dict) -> list[float] | None:
    try:
        lon, lat = float(result["lon"]), float(result["lat"])
    except (KeyError, TypeError, ValueError):
        return None
    return [lon, lat] if -180 <= lon <= 180 and -90 <= lat <= 90 else None


@lru_cache(maxsize=1)
def pilot_state_codes() -> dict[str, str]:
    codes = {row["id"]: row["adminCode"] for row in read_json(ROOT / "config/registry/states.json")}
    return {row["sourceLabel"]: codes[row["id"]] for row in read_json(ROOT / "config/coverage.json")["states"]}


def review_location(result: dict, state: str, district_anchor: list[float] | None = None) -> str | None:
    address = result.get("address") or {}
    if address.get("country_code") != "in":
        return "country_mismatch"
    state_code = pilot_state_codes().get(state)
    if state_code and address.get("ISO3166-2-lvl4", state_code) != state_code:
        return "state_mismatch"
    if address.get("state", "").casefold() != state.casefold():
        return "state_mismatch"
    coordinates = point(result)
    if coordinates is None:
        return "invalid_coordinates"
    if district_anchor is not None and haversine_km(district_anchor, coordinates) > MARKET_REVIEW_LIMIT_KM:
        return "over_60_km_from_district_anchor"
    return None


def source_record(query: str, result: dict, fetched_on: str, endpoint: str) -> dict:
    osm_type, osm_id = result.get("osm_type"), result.get("osm_id")
    source = (f"https://www.openstreetmap.org/{osm_type}/{osm_id}"
              if osm_type in {"node", "way", "relation"} and isinstance(osm_id, int) else endpoint)
    return {"query": query, "source": source, "matchedName": result.get("display_name"),
            "fetchedOn": fetched_on}


def resolve_district(district: dict, client: Nominatim) -> dict:
    state = district["state"]
    label = district["sourceLabel"]
    search_labels = district.get("searchLabels", [label])
    attempted = []
    for search_label in search_labels:
        query = f"{search_label} district, {state}, India"
        attempted.append(query)
        results, fetched_on = client.search(query)
        match = results[0] if results else {}
        reason = review_location(match, state) if match else "no_district_match"
        official_name = (match.get("namedetails") or {}).get("official_name", "")
        is_district = (match.get("category") == "boundary" and match.get("type") == "administrative"
                       and match.get("place_rank") == 10
                       and (match.get("addresstype") in DISTRICT_TYPES or official_name.endswith(" District")))
        if reason is not None:
            continue
        if not is_district:
            reason = "not_a_district_boundary"
        elif district_name_key(search_label) not in {district_name_key(name) for name in names_of(match)}:
            reason = "district_identity_unconfirmed"
        else:
            break
    names = district["names"].copy()
    hindi = (match.get("namedetails") or {}).get("name:hi")
    if reason is None and hindi:
        names["hi"] = hindi
    row = {key: value for key, value in district.items() if key not in {"state", "searchLabels"}}
    row.update(source_record(query, match, fetched_on, client.endpoint))
    return {**row, "names": names, "attemptedQueries": attempted, "anchor": point(match) if reason is None else None,
            "confidence": "osm_district" if reason is None else "needs_review",
            "anchorReason": reason}


def place_match(name: str, result: dict) -> bool:
    """Match the distinctive name or an explicit source alias, as whole words."""
    variants = re.split(r"[()]", name)
    wanted = {tuple(word for word in name_words(variant) if word not in MARKET_NAME_WORDS)
              for variant in variants} - {()}
    matched = {tuple(word for word in name_words(variant) if word not in MARKET_NAME_WORDS)
               for variant in names_of(result)} - {()}
    return bool(wanted & matched)


def location_method(result: dict) -> str | None:
    category, kind = result.get("category"), result.get("type")
    matched = (result.get("name") or "").casefold()
    if kind == "marketplace" or (category in {"landuse", "building"}
                                 and re.search(r"\b(?:mandi|apmc|mandee)\b|मंडी", matched)):
        return "osm_market"
    if result.get("addresstype") in TOWN_TYPES:
        return "osm_town"
    return None


def match_method(name: str, result: dict) -> str | None:
    return location_method(result) if place_match(name, result) else None


def resolve_market(market: dict, district: dict, client: Nominatim) -> dict:
    state = market["sourceTuple"][0]
    name = market_name(market["sourceTuple"][2])
    label = district["sourceLabel"]
    selected = None
    rejected = None
    attempted = []
    review_reason = None
    override = market.get("searchOverride")
    queries = [(f"{name} mandi, {label}, {state}, India", None), (f"{name}, {label}, {state}", None)]
    if override:
        queries = [(query, reviewed) for query, reviewed in queries if query != override["query"]]
        queries.append((override["query"], override))
    for query, reviewed in queries:
        if not reviewed and selected and selected[3] == "osm_market":
            continue
        attempted.append(query)
        results, fetched_on = client.search(query)
        if not results:
            continue
        match = results[0]
        if reviewed and source_record(query, match, fetched_on, client.endpoint)["source"] != reviewed["osmSource"]:
            continue
        reason = review_location(match, state, district["anchor"])
        if reason is None and district["anchor"] is None:
            reason = "district_anchor_unresolved"
        address_district = (match.get("address") or {}).get("state_district")
        if reason is None and address_district:
            resolved_name = (district.get("matchedName") or label).split(",", 1)[0]
            if district_name_key(address_district) not in {district_name_key(label), district_name_key(resolved_name)}:
                reason = "district_mismatch"
        if reason is not None:
            review_reason = reason
            rejected = (query, match, fetched_on, None)
            continue
        method = location_method(match) if reviewed else match_method(name, match)
        if reviewed and method != reviewed["method"]:
            continue
        if method is None:
            if rejected is None:
                review_reason = "market_identity_unconfirmed"
                rejected = (query, match, fetched_on, None)
            continue
        if method == "osm_market" or reviewed or selected is None:
            selected = (query, match, fetched_on, method)
        if method == "osm_market" and not override:
            break

    query, match, fetched_on, method = selected or rejected or (attempted[-1], {}, fetched_on, None)
    metadata = source_record(query, match, fetched_on, client.endpoint)
    market = {key: value for key, value in market.items() if key != "searchOverride"}
    if override and query == override["query"] and method is not None:
        metadata["identitySource"] = override["identitySource"]
    if method is None:
        return {**market, **metadata, "attemptedQueries": attempted,
                "gate": None, "routePoint": district["anchor"], "method": "district_fallback",
                "confidence": "needs_review" if review_reason else "fallback",
                "reviewReason": review_reason, "routePointSource": district["source"] if district["anchor"] else None,
                "routePointFetchedOn": district["fetchedOn"] if district["anchor"] else None}
    hindi = (match.get("namedetails") or {}).get("name:hi")
    if hindi and market["names"]["hi"] == market["names"]["en"]:
        market["names"] = {**market["names"], "hi": hindi}
    return {**market, **metadata, "attemptedQueries": attempted,
            "gate": point(match) if method == "osm_market" else None, "routePoint": point(match),
            "method": method, "confidence": "approximate" if method == "osm_town" else "osm_match",
            "reviewReason": None, "routePointSource": metadata["source"], "routePointFetchedOn": fetched_on}


def write_registry(path: Path, key: str, rows: list[dict]) -> None:
    lines = b",\n".join(b"    " + encode(row).rstrip() for row in rows)
    data = (b'{\n  "attribution": ' + encode(ATTRIBUTION).rstrip()
            + f',\n  "{key}": [\n'.encode() + lines + b"\n  ]\n}\n")
    atomic_write(path, data)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog=f"Public Nominatim is for this bounded one-time collection only. Run on one machine, "
               f"use the shared cache and keep the attribution. Usage policy: {POLICY}",
    )
    parser.add_argument("--online", action="store_true", help="Allow this one-off, sequential Nominatim collection")
    parser.add_argument("--endpoint", default=ENDPOINT, help="Override the Nominatim-compatible search endpoint")
    args = parser.parse_args()
    cache = ROOT / "data/geo/cache"
    try:
        with exclusive_run(cache):
            client = Nominatim(cache, online=args.online, endpoint=args.endpoint)
            district_rows, market_rows = registry(ROOT)
            print(f"Resolving {len(district_rows)} districts and {len(market_rows)} markets", flush=True)
            districts = {key: resolve_district(row, client) for key, row in sorted(district_rows.items())}
            neighbours = district_neighbours(districts)
            markets = [resolve_market(row, districts[row["displayDistrictId"]], client)
                       for _, row in sorted(market_rows.items())]
            output = ROOT / "config/geo"
            write_registry(output / "districts.json", "districts", [
                {**row, "neighbourIds": neighbours[key]} for key, row in districts.items()
            ])
            write_registry(output / "markets.json", "markets", markets)
    except (GeocodeError, OSError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Used {client.requests} network requests. {ATTRIBUTION}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
