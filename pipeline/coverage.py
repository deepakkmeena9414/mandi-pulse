"""Load the shared coverage, exact label mappings and geography evidence."""

import re
from datetime import datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

from .codec import IST, digest, parse_iso_date, read_json, timestamp
from .geography import MARKET_REVIEW_LIMIT_KM, district_neighbours, haversine_km

FEE_FIELDS = ("feePct", "feeSource", "feeAsOf")
UNKNOWN_FEE = dict.fromkeys(FEE_FIELDS)


def _index(entries, field):
    indexed = {entry[field]: entry for entry in entries}
    if len(indexed) != len(entries):
        raise ValueError(f"Duplicate config field {field}")
    return indexed


def _entities(entries):
    indexed = _index(entries, "id")
    for key, entry in indexed.items():
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", key):
            raise ValueError("Invalid config ID")
        if not all(entry["names"][lang].strip() for lang in ("en", "hi")):
            raise ValueError("Missing localized name")
        if "sourceLabel" in entry and not (
            isinstance(entry["sourceLabel"], str) and entry["sourceLabel"].strip()
        ):
            raise ValueError("Missing exact source label")
    return indexed


def _validate_point(point):
    if point is not None and not (
        isinstance(point, list) and len(point) == 2
        and all(type(value) in (int, float, Decimal) and -limit <= value <= limit
                for value, limit in zip(point, (180, 90)))
    ):
        raise ValueError("Invalid geography coordinates")


def _fee(entry: dict) -> dict:
    fee = {field: entry.get(field) for field in FEE_FIELDS}
    percentage, source, as_of = (fee[field] for field in FEE_FIELDS)
    if source is not None and not (isinstance(source, str) and source.strip()):
        raise ValueError("Invalid fee source")
    if as_of is not None:
        parse_iso_date(as_of)
    if percentage is not None and (
        type(percentage) not in (int, float, Decimal) or not 0 <= percentage <= 100
        or source is None or as_of is None
    ):
        raise ValueError("A published fee requires a valid percentage, source and date")
    return fee


def _geography_registry(config: dict, root: Path) -> tuple[dict, dict]:
    sources = config.get("geographyRegistry")
    if sources is None:
        return {}, {}
    districts = read_json(root / sources["districts"])
    markets = read_json(root / sources["markets"])
    return districts, markets


def _with_hindi_name(entity: dict, names: dict | None) -> dict:
    if names is None:
        return entity.copy()
    entry = names[entity["id"]]
    name = entry["hi"]
    if not re.search(r"[\u0900-\u097f]", name) or re.search(r"[a-z]", name, re.IGNORECASE):
        raise ValueError(f"Invalid Hindi name for {entity['id']}")
    return {**entity, "names": {**entity["names"], "hi": name},
            **({"searchAliases": entry["searchAliases"]} if entry.get("searchAliases") else {})}


class Coverage:
    def __init__(self, root: Path):
        config = read_json(root / "config/coverage.json")
        geography = read_json(root / config["geographySource"])
        geo_districts, geo_markets = _geography_registry(config, root)
        names_path = root / "config/geo/names.json"
        names = read_json(names_path) if names_path.exists() else None
        self.place_names = names or {}
        revision_inputs = [config, geography, geo_districts, geo_markets]
        if names is not None:
            revision_inputs.append(names)
        self.revision = digest(revision_inputs)
        states = _entities(config["states"])
        state_fees = {key: _fee(entry) for key, entry in states.items()}
        state_labels = _index(config["states"], "sourceLabel")
        crops = _entities(config["crops"])
        _index(config["crops"], "sourceLabel")
        districts = _entities(config["districts"])
        configured_markets = _entities(config["markets"])
        markets = configured_markets.copy()
        for key, row in _entities(geo_districts.get("districts", [])).items():
            if key in districts and any(districts[key][field] != row[field] for field in ("stateId", "sourceLabel")):
                raise ValueError("Geography changes a configured district identity")
            _validate_point(row["anchor"])
            parse_iso_date(row["fetchedOn"])
            if (row["anchor"] is None) != (row["confidence"] == "needs_review"):
                raise ValueError("Inconsistent district geography")
            districts[key] = {**districts.get(key, {}), **row}
        districts_by_anchor = district_neighbours(districts)
        for row in geo_districts.get("districts", []):
            if row["neighbourIds"] != districts_by_anchor[row["id"]]:
                raise ValueError("Geography contains inconsistent district neighbours")
        for key, row in _entities(geo_markets.get("markets", [])).items():
            if key in markets and markets[key]["sourceTuple"] != row["sourceTuple"]:
                raise ValueError("Geography changes a configured market identity")
            district = districts.get(row["displayDistrictId"])
            _validate_point(row["gate"])
            _validate_point(row["routePoint"])
            parse_iso_date(row["fetchedOn"])
            if row["routePoint"] is not None:
                parse_iso_date(row["routePointFetchedOn"])
            method = row["method"]
            anchor = district["anchor"] if district is not None else None
            if method == "osm_market":
                valid = row["gate"] is not None and row["gate"] == row["routePoint"]
            elif method == "osm_town":
                valid = row["gate"] is None and row["routePoint"] is not None
            else:
                valid = (method == "district_fallback" and district is not None and row["gate"] is None
                         and row["routePoint"] == anchor)
            if valid and method != "district_fallback":
                valid = anchor is not None and haversine_km(anchor, row["routePoint"]) <= MARKET_REVIEW_LIMIT_KM
            if not valid or row["confidence"] == "needs_review" and method != "district_fallback":
                raise ValueError("Inconsistent market geography")
            markets[key] = {
                "reason": "field_verification_pending", **markets.get(key, {}), **row,
            }
        self.geo_attribution = ({
            "text": geo_districts["attribution"], "url": "https://www.openstreetmap.org/copyright",
            "licence": "ODbL 1.0",
        } if geo_districts else None)
        _entities(config["vehicles"])
        self.states = {key: {field: value for field, value in state.items() if field not in FEE_FIELDS}
                       for key, state in states.items() if state.get("enabled", True)}
        self.states_by_label = _index(self.states.values(), "sourceLabel")
        self.crops = {}
        for key, crop in crops.items():
            allowed = crop.get("stateIds", states)
            if set(allowed) - states.keys():
                raise ValueError("Crop references unknown state")
            if crop.get("enabled", True):
                self.crops[key] = {**crop, "stateIds": sorted(set(allowed) & self.states.keys())}
        self.crops_by_label = _index(self.crops.values(), "sourceLabel")
        self.pairs = {(state, crop["id"]) for crop in self.crops.values() for state in crop["stateIds"]}
        self.aliases = {(s, raw): name for s, raw, name in geography["district_aliases"]}
        self.overrides = {tuple(raw): name for raw, name in geography["market_districts"]}
        self.neighbors = {(s, *sorted((a, b))) for s, a, b in geography["neighbors"]}
        self.districts = {}
        for key, district in districts.items():
            if district["stateId"] not in states:
                raise ValueError("District references unknown state")
            if district["stateId"] in self.states:
                self.districts[key] = _with_hindi_name(district, names)
        for district in self.districts.values():
            if "neighbourIds" in district:
                district["neighbourIds"] = [key for key in district["neighbourIds"] if key in self.districts]
                continue
            state = states[district["stateId"]]["sourceLabel"]
            district["neighbourIds"] = sorted(
                other["id"] for other in self.districts.values()
                if other["stateId"] == district["stateId"]
                and (state, *sorted((district["sourceLabel"], other["sourceLabel"]))) in self.neighbors
            )
        self.markets = {}
        for key, market in markets.items():
            configured = configured_markets.get(key, {})
            verified_on = configured.get("verifiedOn")
            market = {**market, "verifiedOn": verified_on}
            if verified_on is not None:
                gate = configured.get("gate")
                parse_iso_date(verified_on)
                _validate_point(gate)
                if gate is None:
                    raise ValueError("Verified market requires a field-surveyed gate")
                market.update(
                    gate=gate, routePoint=gate, method="field_verified", confidence="field_verified",
                    routePointSource="Field-surveyed market gate", routePointFetchedOn=verified_on,
                    reviewReason=None,
                )
            source = tuple(market["sourceTuple"])
            if len(source) != 3 or source[0] not in state_labels or not all(
                isinstance(label, str) and label.strip() for label in source
            ):
                raise ValueError("Invalid market source tuple")
            state_id = state_labels[source[0]]["id"]
            district = districts.get(market["displayDistrictId"])
            if not district or district["stateId"] != state_id:
                raise ValueError("Market references unknown district")
            if state_id in self.states:
                if source in self.markets:
                    raise ValueError("Duplicate market source tuple")
                if market.get("channel") in (None, "wholesale") and not any(field in market for field in FEE_FIELDS):
                    fee = state_fees[state_id]
                else:
                    fee = _fee(market)
                market.update(fee)
                self.markets[source] = _with_hindi_name(market, names)
        self.market_crop_overrides: dict[str, tuple[set[str], set[str]]] = {}
        overrides = config.get("marketCropOverrides", {})
        if not isinstance(overrides, dict) or overrides.keys() - markets.keys():
            raise ValueError("Crop coverage override references unknown market")
        for market_id in sorted(configured_markets.keys() | overrides.keys()):
            override = overrides.get(market_id, {})
            if not isinstance(override, dict) or override.keys() - {"pin", "exclude"}:
                raise ValueError("Invalid market crop coverage override")
            legacy_pins = configured_markets.get(market_id, {}).get("cropIds", [])
            pin = override.get("pin", [])
            exclude = override.get("exclude", [])
            if not all(isinstance(ids, list) and all(isinstance(key, str) and key in crops for key in ids)
                       for ids in (legacy_pins, pin, exclude)):
                raise ValueError("Crop coverage override references unknown crop")
            self.market_crop_overrides[market_id] = (set(legacy_pins) | set(pin), set(exclude))
        self.defaults = config["defaults"].copy()
        if "districtId" in self.defaults or "cropId" in self.defaults:
            district = districts.get(self.defaults.get("districtId"))
            crop_id = self.defaults.get("cropId")
            if district is None or crop_id not in crops:
                raise ValueError("Default region references unknown entities")
            if (district["stateId"], crop_id) not in self.pairs:
                self.defaults.pop("districtId")
                self.defaults.pop("cropId")
        self.vehicles = config["vehicles"]
        self.rules = {**config["rules"], "validatedRoutes": []}
        for route in config["rules"]["validatedRoutes"]:
            if (route["baselineId"] not in markets or route["marketId"] not in markets
                    or route["districtId"] not in districts or route["cropId"] not in crops):
                raise ValueError("Validated route references unknown entities")
            state_id = districts[route["districtId"]]["stateId"]
            if any(districts[markets[route[field]]["displayDistrictId"]]["stateId"] != state_id
                   for field in ("baselineId", "marketId")):
                raise ValueError("Validated route crosses state coverage")
            if (state_id, route["cropId"]) in self.pairs:
                self.rules["validatedRoutes"].append(route)
        self.schedule = sorted(time.fromisoformat(slot) for slot in config["scheduleIST"])
        if not self.schedule or any(slot.tzinfo is not None for slot in self.schedule):
            raise ValueError("Expected local IST schedule slots")

    def pair(self, state_label: str, crop_label: str) -> tuple[str, str] | None:
        state = self.states_by_label.get(state_label)
        crop = self.crops_by_label.get(crop_label)
        if state and crop and (state["id"], crop["id"]) in self.pairs:
            return state["id"], crop["id"]
        return None

    def geography_district(self, source: tuple[str, str, str]) -> str:
        district = self.overrides.get(source, source[1])
        return self.aliases.get((source[0], district), district)

    def serving_crops(self, state_id: str, market_id: str, reported: set[str]) -> list[str]:
        pinned, excluded = self.market_crop_overrides.get(market_id, (set(), set()))
        return sorted(crop for crop in (reported | pinned) - excluded if (state_id, crop) in self.pairs)

    def market(self, source: tuple[str, str, str], state_id: str) -> dict:
        if source in self.markets:
            return self.markets[source]
        market = {
            "id": f"{state_id}-source-{digest(source)[:24]}",
            "sourceTuple": source, "displayDistrictId": None,
            "names": {"en": source[2], "hi": source[2]},
            "channel": None, "gate": None, "verifiedOn": None,
            **UNKNOWN_FEE,
            "reason": "market_identity_unreviewed",
        }
        return _with_hindi_name(market, self.place_names if market["id"] in self.place_names else None)

    def next_attempt(self, attempted_at: datetime) -> str:
        local = attempted_at.astimezone(IST)
        for slot in self.schedule:
            candidate = datetime.combine(local.date(), slot, IST)
            if candidate > local:
                return timestamp(candidate)
        return timestamp(datetime.combine(local.date() + timedelta(days=1), self.schedule[0], IST))
