"""Load the shared coverage, exact label mappings and geography evidence."""

import re
from datetime import datetime, time, timedelta
from pathlib import Path

from .codec import IST, digest, read_json, timestamp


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


class Coverage:
    def __init__(self, root: Path):
        config = read_json(root / "config/coverage.json")
        geography = read_json(root / config["geographySource"])
        self.revision = digest([config, geography])
        states = _entities(config["states"])
        state_labels = _index(config["states"], "sourceLabel")
        crops = _entities(config["crops"])
        _index(config["crops"], "sourceLabel")
        districts = _entities(config["districts"])
        markets = _entities(config["markets"])
        _entities(config["vehicles"])
        self.states = {key: state for key, state in states.items() if state.get("enabled", True)}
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
                self.districts[key] = district.copy()
        for district in self.districts.values():
            state = states[district["stateId"]]["sourceLabel"]
            district["neighbourIds"] = sorted(
                other["id"] for other in self.districts.values()
                if other["stateId"] == district["stateId"]
                and (state, *sorted((district["sourceLabel"], other["sourceLabel"]))) in self.neighbors
            )
        self.markets = {}
        for key, market in markets.items():
            source = tuple(market["sourceTuple"])
            if len(source) != 3 or source[0] not in state_labels or not all(
                isinstance(label, str) and label.strip() for label in source
            ):
                raise ValueError("Invalid market source tuple")
            state_id = state_labels[source[0]]["id"]
            district = districts.get(market["displayDistrictId"])
            if not district or district["stateId"] != state_id or set(market["cropIds"]) - crops.keys():
                raise ValueError("Market references unknown crop or district")
            if state_id in self.states:
                market = {**market, "cropIds": sorted(
                    crop_id for crop_id in market["cropIds"] if (state_id, crop_id) in self.pairs
                )}
                if source in self.markets:
                    raise ValueError("Duplicate market source tuple")
                self.markets[source] = market
        self.defaults = config["defaults"]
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

    def market(self, source: tuple[str, str, str], state_id: str) -> dict:
        if source in self.markets:
            return self.markets[source]
        return {
            "id": f"{state_id}-source-{digest(source)[:24]}",
            "sourceTuple": source, "displayDistrictId": None,
            "names": {"en": source[2], "hi": source[2]}, "cropIds": [],
            "channel": None, "gate": None, "verifiedOn": None,
            "feePct": None, "feeSource": None, "feeAsOf": None,
            "reason": "market_identity_unreviewed",
        }

    def next_attempt(self, attempted_at: datetime) -> str:
        local = attempted_at.astimezone(IST)
        for slot in self.schedule:
            candidate = datetime.combine(local.date(), slot, IST)
            if candidate > local:
                return timestamp(candidate)
        return timestamp(datetime.combine(local.date() + timedelta(days=1), self.schedule[0], IST))
