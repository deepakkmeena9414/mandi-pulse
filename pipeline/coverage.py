"""Load the shared coverage, exact label mappings and geography evidence."""

import json
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Literal, overload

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


# The opt-in registry has its own validation and never enters v1 revision inputs.
COMPARABLE = "INR_per_quintal_comparable"
PENDING = "pending_review"
FEEDS = ("daily", "historical")
TUPLE_LENGTH = {"state": 1, "district": 2, "market": 3}


class RegistryError(ValueError):
    def __init__(self, code: str, detail: str):
        self.code = code
        super().__init__(f"{code}: {detail}")


def _require(condition, code: str, detail: str):
    if not condition:
        raise RegistryError(code, str(detail))


def _fields(row, required: str, optional: str = ""):
    _require(isinstance(row, dict), "invalid_object", required)
    missing = set(required.split()) - row.keys()
    extra = row.keys() - set((required + " " + optional).split())
    _require(not missing, "missing_field", sorted(missing))
    _require(not extra, "unknown_field", sorted(extra))


def _array(value, field):
    _require(isinstance(value, list), "invalid_array", field)
    return value


def _string(value, field):
    _require(isinstance(value, str) and value.strip(), "invalid_string", field)
    return value


def _id(value):
    _require(isinstance(value, str) and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value),
             "invalid_id", value)
    return value


def _date(value):
    try:
        return parse_iso_date(value)
    except (TypeError, ValueError) as exc:
        raise RegistryError("invalid_date", str(value)) from exc


@dataclass(frozen=True)
class _Window:
    start: date
    until: date | None

    def contains(self, day):
        return self.start <= day and (self.until is None or day < self.until)

    def overlaps(self, other):
        return self.contains(other.start) or other.contains(self.start)


def _window(row):
    start = _date(row["effectiveFrom"])
    end = row["effectiveUntil"]
    until = None if end is None else _date(end)
    _require(until is None or start < until, "empty_date_range", start)
    return _Window(start, until)


def _tuple(value, size):
    _require(isinstance(value, (list, tuple)) and len(value) == size, "invalid_source_tuple", value)
    return tuple(_string(item, "source label") for item in value)


def _feed(value):
    _require(value in FEEDS, "unknown_feed", value)
    return value


def _ref(index, key):
    _require(_id(key) in index, "dangling_reference", key)
    return index[key]


def _check_utf8(value):
    if isinstance(value, str):
        value.encode("utf-8")
    elif isinstance(value, list):
        for item in value:
            _check_utf8(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            _check_utf8(key)
            _check_utf8(item)


def _read_registry(path):
    def unique_keys(pairs):
        obj = {}
        for key, value in pairs:
            _require(key not in obj, "duplicate_field", key)
            obj[key] = value
        return obj

    def invalid_number(value):
        raise RegistryError("invalid_number", value)

    try:
        rows = json.loads(path.read_bytes(), object_pairs_hook=unique_keys, parse_float=Decimal,
                          parse_constant=invalid_number)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise RegistryError("unreadable_registry_file", path.name) from exc
    try:
        _check_utf8(rows)
    except UnicodeEncodeError as exc:
        raise RegistryError("unencodable_registry_text", path.name) from exc
    return _array(rows, path.name)


def _check_lgd_codes(rows):
    codes = set()
    for row in rows:
        code = row.get("lgdCode")
        if code is None:
            continue
        _require(type(code) is int and code > 0, "invalid_lgd_code", row["id"])
        _require(code not in codes, "duplicate_lgd_code", row["id"])
        codes.add(code)


# RFC 5646 syntax. Registration and translations are reviewed with the locale evidence.
_GRANDFATHERED = frozenset("""
    en-gb-oed i-ami i-bnn i-default i-enochian i-hak i-klingon i-lux i-mingo i-navajo
    i-pwn i-tao i-tay i-tsu sgn-be-fr sgn-be-nl sgn-ch-de art-lojban cel-gaulish
    no-bok no-nyn zh-guoyu zh-hakka zh-min zh-min-nan zh-xiang
""".split())
_LANGUAGE_TAG = re.compile(
    r"(?:[a-z]{2,3}(?:-[a-z]{3}){0,3}|[a-z]{4,8})(?:-[a-z]{4})?(?:-[a-z]{2}|-[0-9]{3})?"
    r"(?P<variants>(?:-(?:[a-z0-9]{5,8}|[0-9][a-z0-9]{3}))*)"
    r"(?P<extensions>(?:-[a-wy-z0-9](?:-[a-z0-9]{2,8})+)*)"
    r"(?:-x(?:-[a-z0-9]{1,8})+)?"
)


def _locale(tag):
    _require(tag.isascii(), "invalid_locale", tag)
    lower = tag.lower()
    if lower in _GRANDFATHERED or re.fullmatch(r"x(?:-[a-z0-9]{1,8})+", lower):
        return lower
    match = _LANGUAGE_TAG.fullmatch(lower)
    _require(match, "invalid_locale", tag)
    variants = match["variants"].split("-")[1:]
    singletons = [part for part in match["extensions"].split("-") if len(part) == 1]
    _require(len(variants) == len(set(variants)) and len(singletons) == len(set(singletons)),
             "invalid_locale", tag)
    return lower


def _registry_names(row, place):
    names = row["names"]
    _fields(names, "en hi")
    english = _string(names["en"], "names.en")

    def check_hindi(name):
        def normalized(text):
            return " ".join(unicodedata.normalize("NFKC", text).casefold().split())
        _require(normalized(english) != normalized(name), "copied_hindi_name", row["id"])

    if not place or names["hi"] is not None:
        check_hindi(_string(names["hi"], "names.hi"))
    locales = row.get("locales", {})
    _require(isinstance(locales, dict), "invalid_locales", row["id"])
    seen = set()
    for tag, label in locales.items():
        key = _locale(tag)
        _require(key not in seen, "duplicate_locale", tag)
        seen.add(key)
        _fields(label, "name evidence reviewed")
        name = _string(label["name"], "locales.name")
        if tag.lower() in names:
            _require(name == names[tag.lower()], "locale_name_mismatch", tag)
        _string(label["evidence"], "locales.evidence")
        _require(type(label["reviewed"]) is bool, "invalid_review_status", tag)
        if label["reviewed"] and tag.lower().split("-")[0] == "hi":
            check_hindi(name)


def _registry_fee(row):
    _fields(row, "feePct feeSource feeAsOf")
    if row["feePct"] is not None:
        _require(isinstance(row["feeSource"], str) and row["feeSource"].strip()
                 and row["feeAsOf"] is not None, "undated_fee", "feeSource/feeAsOf")
    if row["feeAsOf"] is not None:
        _date(row["feeAsOf"])
    try:
        _fee(row)
    except ValueError as exc:
        raise RegistryError("invalid_fee", str(exc)) from exc


@dataclass(frozen=True)
class PendingRecord:
    kind: str
    feed: str
    on: date
    source_tuple: tuple[str, ...]
    reason_code: str
    entity_id: str | None
    state_id: str | None
    market_id: str | None
    code: str | None


@dataclass(frozen=True)
class Resolution:
    entity_id: str | None
    basis: str | None = None
    reason_code: str | None = None
    review: dict | None = None
    pending: PendingRecord | None = None

    @property
    def comparable(self) -> bool:
        return self.basis == COMPARABLE


@dataclass(frozen=True)
class _Alias:
    entity_id: str
    window: _Window
    decision: str


class Registry:
    """Validated MP-38 snapshot. Use one instance per inventory or publication run."""

    def __init__(self, directory: Path):
        files = {name: _read_registry(directory / f"{name}.json")
                 for name in ("states", "commodities", "districts", "markets", "aliases")}
        self.revision = digest(files)
        self._alias_log = files["aliases"]
        self._pending: set[PendingRecord] = set()
        self._aliases = defaultdict(list)
        self._sources = defaultdict(list)
        self.states = self._entities(files["states"], "kind adminCode fee", "lgdCode")
        self.commodities = self._entities(files["commodities"], "category sources")
        self.districts = self._entities(files["districts"], "stateId succession", "lgdCode", place=True)
        self.markets = self._entities(files["markets"], "stateId displayDistrictId channel succession",
                                      "fee", place=True)
        self._tables = {"state": self.states, "district": self.districts, "market": self.markets}
        codes = set()
        for state in self.states.values():
            _require(state["kind"] in ("state", "ut"), "invalid_state_kind", state["id"])
            code = _string(state["adminCode"], "adminCode")
            _require(re.fullmatch(r"IN-[A-Z]{2}", code), "invalid_admin_code", code)
            _require(code not in codes, "duplicate_admin_code", code)
            codes.add(code)
            _registry_fee(state["fee"])
        _check_lgd_codes(self.states.values())
        _check_lgd_codes(self.districts.values())
        self._places(self.districts)
        market_end_dates = self._places(self.markets)
        for market in self.markets.values():
            if market["displayDistrictId"] is not None:
                district = _ref(self.districts, market["displayDistrictId"])
                _require(district["stateId"] == market["stateId"], "district_state_mismatch", market["id"])
            _require(market["channel"] in (None, "wholesale", "other"), "invalid_channel", market["id"])
            if "fee" in market:
                _registry_fee(market["fee"])
                _require(market["channel"] == "wholesale" or market["fee"]["feePct"] is None,
                         "unverified_market_fee", market["id"])
        self._load_aliases(market_end_dates)
        for crop in self.commodities.values():
            self._commodity(crop)

    @staticmethod
    def _entities(rows, required, optional="", *, place=False):
        index = {}
        for row in rows:
            _fields(row, "id names " + required, "locales " + optional)
            key = _id(row["id"])
            _require(key not in index, "duplicate_id", key)
            _registry_names(row, place)
            index[key] = row
        return index

    def _places(self, places):
        end_dates = {}
        for place in places.values():
            _ref(self.states, place["stateId"])
            succession = place["succession"]
            if succession is None:
                continue
            _fields(succession, "kind effectiveFrom predecessorIds evidence")
            _require(succession["kind"] in ("split", "merge", "changed_premises"), "invalid_succession", place["id"])
            _string(succession["evidence"], "succession.evidence")
            day = _date(succession["effectiveFrom"])
            parents = _array(succession["predecessorIds"], "predecessorIds")
            for parent in parents:
                prior = _ref(places, parent)
                predecessor_event = prior["succession"]
                if predecessor_event is not None:
                    _fields(predecessor_event, "kind effectiveFrom predecessorIds evidence")
                    _require(_date(predecessor_event["effectiveFrom"]) < day, "invalid_succession_order", parent)
                end_dates[parent] = min(day, end_dates.get(parent, day))
            _require(len(set(parents)) == len(parents) and
                     (len(parents) >= 2 if succession["kind"] == "merge" else len(parents) == 1),
                     "invalid_predecessors", place["id"])
        return end_dates

    def _load_aliases(self, market_end_dates):
        bindings = {}
        for row in self._alias_log:
            if isinstance(row, dict) and "retires" in row:
                _fields(row, "retires effectiveUntil evidence")
                _string(row["evidence"], "retirement.evidence")
                prior = _ref(bindings, row["retires"])
                _require(prior["effectiveUntil"] is None, "alias_already_closed", row["retires"])
                _date(row["effectiveUntil"])
                prior["effectiveUntil"] = row["effectiveUntil"]
                continue
            _fields(row, "id kind entityId feed sourceTuple effectiveFrom effectiveUntil decision evidence")
            key = _id(row["id"])
            _require(key not in bindings, "duplicate_id", key)
            bindings[key] = row.copy()

        self._confirmed = defaultdict(list)
        entity_windows = defaultdict(list)
        pending_sources = {}
        state_labels = defaultdict(list)
        for row in bindings.values():
            kind = _string(row["kind"], "kind")
            _require(kind in TUPLE_LENGTH, "invalid_alias_kind", kind)
            target = _ref(self._tables[kind], row["entityId"])
            source = _tuple(row["sourceTuple"], TUPLE_LENGTH[kind])
            feed = _feed(row["feed"])
            _string(row["evidence"], "alias.evidence")
            _require(row["decision"] in ("identity", "rename", "pending"), "invalid_alias_decision", row["id"])
            window = _window(row)
            if target.get("succession"):
                _require(_date(target["succession"]["effectiveFrom"]) <= window.start,
                         "alias_before_succession", row["id"])
            if kind == "market" and (end := market_end_dates.get(target["id"])) is not None:
                _require(window.until is not None and window.until <= end,
                         "predecessor_alias_open", row["id"])
            slot = self._aliases[kind, feed, source]
            _require(not any(a.window.overlaps(window) for a in slot), "overlapping_alias", row["id"])
            alias = _Alias(target["id"], window, row["decision"])
            slot.append(alias)
            if alias.decision != "pending":
                self._confirmed[kind, feed, alias.entity_id].append(window)
            identity = (kind, alias.entity_id)
            if alias.decision == "pending":
                _require(pending_sources.setdefault(identity, source) == source,
                         "pending_identity_reused", row["id"])
            if alias.decision == "rename":
                _require(any(prior.decision != "pending" and prior.window.start <= window.start
                             for prior in entity_windows[identity]), "rename_without_identity", row["id"])
            entity_windows[identity].append(alias)
            if kind == "state":
                for other in state_labels[source]:
                    _require(other.entity_id == alias.entity_id or not other.window.overlaps(window),
                             "ambiguous_state_label", source)
                state_labels[source].append(alias)

        self._pending_windows = {}
        for identity, aliases in entity_windows.items():
            pending = [a.window for a in aliases if a.decision == "pending"]
            if pending:
                confirmed = [a.window for a in aliases if a.decision != "pending"]
                _require(not any(p.overlaps(c) for p in pending for c in confirmed),
                         "pending_identity_reused", identity)
                self._pending_windows[identity] = pending

        # Every day of a place mapping must have its reviewed source state.
        for (kind, feed, source), aliases in self._aliases.items():
            if kind == "state":
                continue
            states = sorted(self._aliases.get(("state", feed, source[:1]), ()), key=lambda a: a.window.start)
            for alias in aliases:
                state_id = self._tables[kind][alias.entity_id]["stateId"]
                cursor = alias.window.start
                for state in states:
                    if state.entity_id == state_id and state.decision != "pending" and state.window.contains(cursor):
                        cursor = state.window.until
                        if cursor is None or (alias.window.until is not None and cursor >= alias.window.until):
                            break
                else:
                    raise RegistryError("alias_state_mismatch", str(source))

    def _commodity(self, crop):
        _string(crop["category"], "category")
        for source in _array(crop["sources"], "sources"):
            _fields(source, "feed label code effectiveFrom effectiveUntil decisions")
            key = (_feed(source["feed"]), _string(source["label"], "label"))
            if source["code"] is not None:
                _string(source["code"], "code")
            window = _window(source)
            versions = self._sources[key]
            _require(not any(w.overlaps(window) for w, _, _ in versions), "overlapping_commodity_label", key)
            versions.append((window, crop["id"], source))
            decisions = _array(source["decisions"], "decisions")
            _require(decisions, "missing_basis_decision", key)
            scopes = []
            for decision in decisions:
                _fields(decision, "stateIds marketId basis reason reviewDate evidence")
                _require(decision["basis"] in (COMPARABLE, "excluded", PENDING), "invalid_basis", key)
                _date(decision["reviewDate"])
                _string(decision["evidence"], "decision.evidence")
                reason = decision["reason"]
                if decision["basis"] == "excluded":
                    _require(isinstance(reason, str) and reason.strip(), "missing_exclusion_reason", key)
                if reason is not None:
                    _string(reason, "reason")
                states = decision["stateIds"]
                if states is not None:
                    _array(states, "stateIds")
                    for state in states:
                        _ref(self.states, state)
                    _require(states and len(states) == len(set(states)), "invalid_state_scope", key)
                market_id = decision["marketId"]
                if market_id is not None:
                    market = _ref(self.markets, market_id)
                    _require(states == [market["stateId"]], "invalid_market_scope", market_id)
                for other_states, other_market in scopes:
                    same_state = states is None or other_states is None or not set(states).isdisjoint(other_states)
                    same_market = market_id is None or other_market is None or market_id == other_market
                    _require(not (same_state and same_market), "conflicting_scopes", key)
                scopes.append((states, market_id))

    def validate_successor(self, previous: "Registry") -> None:
        """Check cross-revision invariants against the previously accepted snapshot."""
        _require(self._alias_log[:len(previous._alias_log)] == previous._alias_log,
                 "alias_history_rewritten", "aliases.json")
        for name in ("states", "commodities", "districts", "markets"):
            _require(getattr(previous, name).keys() <= getattr(self, name).keys(), "removed_id", name)

        # A later review may close a label period or change its unit decision.
        # Keep the stored owner of each dated label when accepting roster edits.
        for key, versions in previous._sources.items():
            current = {w.start: (w.until, owner) for w, owner, _ in self._sources.get(key, ())}
            for window, owner, _ in versions:
                _require(window.start in current, "commodity_identity_rewritten", key)
                until, new_owner = current[window.start]
                _require(owner == new_owner and (window.until is None or window.until == until),
                         "commodity_identity_rewritten", key)

    @property
    def pending(self) -> frozenset[PendingRecord]:
        return frozenset(self._pending)

    def _withhold(self, kind, feed, on, source, reason, entity_id=None, state_id=None, market_id=None,
                  code=None, review=None):
        record = PendingRecord(kind, feed, on, source, reason, entity_id, state_id, market_id, code)
        self._pending.add(record)
        if kind == "commodity":
            return Resolution(entity_id, PENDING, reason, review, record)
        return Resolution(None, reason_code=reason, pending=record)

    def _alias_on(self, kind, feed, source, on):
        return next((alias for alias in self._aliases.get((kind, feed, source), ())
                     if alias.window.contains(on)), None)

    def _place(self, kind, source, feed, on):
        _require(type(on) is date, "invalid_date", on)
        key = _tuple(source, TUPLE_LENGTH[kind])
        alias = self._alias_on(kind, _feed(feed), key, on)
        if alias and alias.decision != "pending":
            return Resolution(alias.entity_id)

        state_id = None
        if kind != "state":
            state = self._alias_on("state", feed, key[:1], on)
            if state and state.decision != "pending":
                state_id = state.entity_id
        if alias:
            return self._withhold(kind, feed, on, key, "ambiguous_" + kind, alias.entity_id, state_id=state_id)
        return self._withhold(kind, feed, on, key, "unknown_" + kind, state_id=state_id)

    def resolve_state(self, label: str, *, feed: str, on: date) -> Resolution:
        return self._place("state", (label,), feed, on)

    def resolve_district(self, source: tuple[str, str], *, feed: str, on: date) -> Resolution:
        return self._place("district", source, feed, on)

    def resolve_market(self, source: tuple[str, str, str], *, feed: str, on: date) -> Resolution:
        return self._place("market", source, feed, on)

    def _confirmed_on(self, kind, feed, entity_id, on):
        return any(w.contains(on) for w in self._confirmed.get((kind, feed, entity_id), ()))

    def resolve_commodity(self, label: str, *, feed: str, on: date, state_id: str | None,
                          market_id: str | None = None, code: str | None = None) -> Resolution:
        _require(type(on) is date, "invalid_date", on)
        key = (_feed(feed), _string(label, "label"))
        if code is not None:
            _string(code, "code")
        if state_id is not None:
            _string(state_id, "state_id")
        if market_id is not None:
            _string(market_id, "market_id")

        def pending(reason, entity_id=None, review=None):
            return self._withhold("commodity", feed, on, (label,), reason, entity_id, state_id, market_id, code, review)

        for window, entity_id, source in self._sources.get(key, ()):
            if not window.contains(on):
                continue
            if code is not None and code != source["code"]:
                return pending("commodity_code_unreviewed", entity_id)
            if not self._confirmed_on("state", feed, state_id, on):
                return pending("unknown_state", entity_id)
            if market_id is not None:
                if any(w.contains(on) for w in self._pending_windows.get(("market", market_id), ())):
                    return pending("ambiguous_market", entity_id)
                if (not self._confirmed_on("market", feed, market_id, on)
                        or self.markets[market_id]["stateId"] != state_id):
                    return pending("invalid_market_context", entity_id)
            for decision in source["decisions"]:
                if decision["stateIds"] is not None and state_id not in decision["stateIds"]:
                    continue
                if decision["marketId"] is not None and decision["marketId"] != market_id:
                    continue
                if decision["basis"] == PENDING:
                    return pending("unit_pending_review", entity_id, decision)
                reason = "commodity_excluded" if decision["basis"] == "excluded" else None
                return Resolution(entity_id, decision["basis"], reason, decision)
            return pending("outside_reviewed_scope", entity_id)
        return pending("unknown_commodity")

    def market_fee(self, market_id: str, *, on: date) -> dict:
        _require(type(on) is date, "invalid_date", on)
        market = _ref(self.markets, market_id)
        default = self.states[market["stateId"]]["fee"] if market["channel"] == "wholesale" else UNKNOWN_FEE
        fee = market.get("fee", default)
        if not any(self._confirmed_on("market", feed, market_id, on) for feed in FEEDS):
            return UNKNOWN_FEE.copy()
        if fee["feePct"] is not None and _date(fee["feeAsOf"]) > on:
            return UNKNOWN_FEE.copy()
        return fee.copy()


@overload
def load_coverage(root: Path, *, use_registry: Literal[False] = False) -> Coverage: ...


@overload
def load_coverage(root: Path, *, use_registry: Literal[True]) -> Registry: ...


def load_coverage(root: Path, *, use_registry: bool = False) -> Coverage | Registry:
    _require(type(use_registry) is bool, "invalid_selector", use_registry)
    if use_registry:
        return Registry(root / "config/registry")
    return Coverage(root)
