"""Dated unit, identity and geography projection shared by v2 prices and history."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache
from itertools import combinations
from pathlib import Path

from ..codec import digest, read_json
from ..coverage import COMPARABLE, Registry, Resolution
from ..geography import MARKET_REVIEW_LIMIT_KM, NEIGHBOUR_LIMIT_KM, ROAD_DISTANCE_FACTOR, district_route, haversine_km
from ..observations import Decision, MergedWindow, OlderObservation
from .history import ID, HistoryMarket, Pair
from .validation import gate_issue

GATE_PRECISION = "surveyed_gate"
ENDPOINT_METHODS = {GATE_PRECISION: "field_verified", "locality": "osm_town", "market_site": "osm_market"}
ENDPOINT_LABELS = {"field_verified": "field-surveyed market gate", "osm_town": "town centre",
                   "osm_market": "market site", "district_fallback": "destination district centre fallback"}
ENDPOINT_SOURCES = {"wikidata": "Wikidata", "nominatim": "OpenStreetMap via Nominatim", "osm": "OpenStreetMap",
                    "reviewed_override": "reviewed coordinates"}


def names(entity: dict) -> dict:
    en = entity["names"]["en"]
    return {"en": en, "hi": entity["names"]["hi"] or en}


@dataclass(frozen=True)
class PublishingConfig:
    district_geo: dict
    market_geo: dict
    aliases: list
    pilot: dict

    @classmethod
    def load(cls, root: Path, registry: Registry) -> "PublishingConfig":
        geography = {}
        for family in ("districts", "markets"):
            document = read_json(root / f"config/geo/national-{family}.json")
            if document["registryRevision"] != registry.revision:
                raise ValueError(f"national-{family}.json: geography registry revision differs")
            rows = document["rows"]
            index = {row["entityId"]: row for row in rows}
            if len(index) != len(rows) or index.keys() - getattr(registry, family).keys():
                raise ValueError(f"national-{family}.json: invalid geography identity")
            geography[family] = index
        return cls(geography["districts"], geography["markets"],
                   read_json(root / "config/registry/aliases.json"), read_json(root / "config/coverage.json"))

    def alias_labels(self, first: date, through: date) -> dict:
        bounds = {row["retires"]: row["effectiveUntil"] for row in self.aliases if "retires" in row}
        labels = defaultdict(set)
        for row in self.aliases:
            if "retires" in row or row["decision"] == "pending":
                continue
            end = bounds.get(row["id"], row["effectiveUntil"])
            if row["effectiveFrom"] <= str(through) and (end is None or end > str(first)):
                labels[row["kind"], row["entityId"]].add(tuple(row["sourceTuple"]))
        return labels


@dataclass(frozen=True)
class Market:
    id: str
    state_id: str
    source: tuple[str, str, str]
    names: dict
    district_id: str | None
    channel: str | None
    reason: str | None

    def gross(self) -> dict:
        return {"id": self.id, "names": self.names, "sourceTuple": self.source,
                "districtId": self.district_id, "channel": self.channel, "reason": self.reason}


class Projection:
    def __init__(self, window: MergedWindow, registry: Registry, config: PublishingConfig):
        self.window = window
        self.registry = registry
        self.config = config
        self.first = window.through - timedelta(days=29)
        self.aliases = config.alias_labels(self.first, window.through)
        self.anchors = {}
        for district_id, row in config.district_geo.items():
            anchor = row["anchor"]
            if anchor is not None and anchor["precision"] == "district_anchor":
                if row["stateId"] != registry.districts[district_id]["stateId"]:
                    raise ValueError(f"District anchor state differs for {district_id}")
                self.anchors[district_id] = anchor
        self.from_source = lru_cache(maxsize=None)(self._from_source)
        self.admit = lru_cache(maxsize=None)(self._admit)
        self.projected = {}
        self.membership = defaultdict(set)
        self.reporting = defaultdict(set)
        self.promoted_markets = defaultdict(set)
        self.exclusions = defaultdict(Counter)
        self.gates = {}
        self.gate_issues = {}
        self.dropped_gates = Counter()
        for market_id, geo in config.market_geo.items():
            gate = geo.get("gate")
            if gate is not None and gate.get("precision") == GATE_PRECISION:
                reason = gate_issue(gate.get("coordinates"), gate.get("date"))
                if reason is None:
                    self.gates[market_id] = gate
                else:
                    self.gate_issues[market_id] = reason
                    self.dropped_gates[registry.markets[market_id]["stateId"]] += 1
        self.unknown_state = False
        self.markets: dict[str, Market] = {}
        self._collect_reports()
        self._apply_overrides()

    def _from_source(self, source: tuple[str, str, str], feed: str, day: date) -> Market | None:
        state_id = self.registry.resolve_state(source[0], feed=feed, on=day).entity_id
        if state_id is None:
            return None
        result = self.registry.resolve_market(source, feed=feed, on=day)
        if result.entity_id is None:
            district_id = self.registry.resolve_district(source[:2], feed=feed, on=day).entity_id
            pending_id = result.pending.entity_id if result.pending else None
            # A registered ID can become effective later in the same replay.
            market_id = f"{state_id}-provisional-{digest((pending_id, source, district_id))[:24]}"
            return Market(market_id, state_id, source, {"en": source[2], "hi": source[2]},
                          district_id, None, "district_unknown" if district_id is None else "channel_unverified")
        market_id = result.entity_id
        entity = self.registry.markets[market_id]
        district_id, channel = entity["displayDistrictId"], entity["channel"]
        if district_id is None:
            reason = "district_unknown"
        elif channel is None:
            reason = "channel_unverified"
        elif channel != "wholesale":
            reason = "comparison_unavailable"
        else:
            reason = None
        aliases = self.aliases["market", market_id]
        # One exact tuple represents a stable market in district and gross metadata.
        return Market(market_id, state_id, min(aliases, default=source), names(entity),
                      district_id, channel, reason)

    def _admit(self, source: tuple[str, str, str], crop: str, feed: str, day: date,
               codes: tuple[str, ...]) -> tuple[Market | None, Resolution]:
        market = self.from_source(source, feed, day)
        state_id = market.state_id if market else None
        # Provisional IDs are useful for counts and gross listings. Only a confirmed
        # market identity can satisfy a market-specific unit decision.
        market_id = self.registry.resolve_market(source, feed=feed, on=day).entity_id if market else None
        results = [self.registry.resolve_commodity(crop, feed=feed, on=day, state_id=state_id,
                                                   market_id=market_id, code=code)
                   for code in codes or (None,)]
        return market, next((result for result in results if not result.comparable), results[0])

    def _remember(self, market: Market):
        previous = self.markets.setdefault(market.id, market)
        if previous != market and (previous.state_id, previous.district_id, previous.channel, previous.reason) != (
                market.state_id, market.district_id, market.channel, market.reason):
            raise ValueError(f"Market {market.id} has inconsistent publication scope")
        if market.source < previous.source:
            self.markets[market.id] = market

    def _collect_reports(self):
        for day, merged in sorted(self.window.days.items()):
            if merged.status is None:
                continue
            # Inspect the newest applicable disposition for each feed and exact key.
            # Separate feeds may each carry unit evidence. Repeated captures must not
            # multiply counts for the same source row.
            seen = set()
            parts = sorted(merged.receipts.items(), key=lambda item: item[1].receipt.version_order, reverse=True)
            for receipt_id, part in parts:
                if merged.roles[receipt_id] != "applicable":
                    continue
                feed = part.receipt.source
                for keys in (part.screen.lots, part.screen.incomplete):
                    for key, disposition in keys.items():
                        if not all(isinstance(label, str) and label.strip() for label in key[:4]):
                            continue
                        if len(key) == 7:
                            if key[-1] != day.strftime("%d/%m/%Y"):
                                continue
                        marker = (feed, *key[:6])
                        if marker in seen:
                            continue
                        seen.add(marker)
                        source, label = key[:3], key[3]
                        market, resolution = self.admit(source, label, feed, day,
                                                        tuple(sorted(disposition.commodity_codes)))
                        if market is None:
                            self.unknown_state = True
                            continue
                        if day == self.window.through:
                            self.promoted_markets[market.state_id].add(market.id)
                        if not resolution.comparable:
                            detail = (resolution.review or {}).get("reason") or ""
                            code = detail.partition(":")[0]
                            reason = code if ID.fullmatch(code) else resolution.reason_code
                            self.exclusions[market.state_id][label, reason] += disposition.rows
                        elif market.reason is None:
                            self._remember(market)
                            crop_id = resolution.entity_id
                            self.membership[market.id].add(crop_id)
                            self.reporting[market.state_id, crop_id].add(market.id)

    def _apply_overrides(self):
        self.excluded = defaultdict(set)
        self.supported = defaultdict(set)
        day = str(self.window.through)
        for crop_id, crop in sorted(self.registry.commodities.items()):
            for source in crop["sources"]:
                if source["effectiveFrom"] > day or (source["effectiveUntil"] and source["effectiveUntil"] <= day):
                    continue
                for rule in source["decisions"]:
                    if rule["basis"] == COMPARABLE:
                        for state_id in rule["stateIds"] or self.registry.states:
                            if self.registry._confirmed_on("state", source["feed"], state_id, self.window.through):
                                self.supported[state_id].add(crop_id)
        for market_id, override in self.config.pilot.get("marketCropOverrides", {}).items():
            self.excluded[market_id].update(override.get("exclude", ()))
        pins = {market["id"]: set(market.get("cropIds", ())) for market in self.config.pilot["markets"]}
        for market_id, override in self.config.pilot.get("marketCropOverrides", {}).items():
            pins.setdefault(market_id, set()).update(override.get("pin", ()))
        for market_id, crops in pins.items():
            entity = self.registry.markets.get(market_id)
            if not entity or not crops:
                continue
            market = self.markets.get(market_id)
            if market is None:
                for source in sorted(self.aliases["market", market_id]):
                    for feed in ("daily", "historical"):
                        resolved = self.from_source(source, feed, self.window.through)
                        if resolved and resolved.id == market_id:
                            market = resolved
                            break
                    if market is not None:
                        break
            if market is None or market.reason is not None:
                continue
            # A pin can provide membership only in an admitted unit scope for this market.
            for crop_id in sorted(crops & self.registry.commodities.keys()):
                crop = self.registry.commodities[crop_id]
                for source in crop["sources"]:
                    if self._pin_admitted(market, crop_id, source):
                        self._remember(market)
                        self.membership[market_id].add(crop_id)
                        break
        for market_id, crops in self.membership.items():
            crops.difference_update(self.excluded[market_id])

    def _pin_admitted(self, market: Market, crop_id: str, crop_source: dict) -> bool:
        feed = crop_source["feed"]
        day = self.window.through
        for source in sorted(self.aliases["market", market.id]):
            confirmed = self.registry.resolve_market(source, feed=feed, on=day)
            if confirmed.entity_id == market.id:
                _, result = self.admit(source, crop_source["label"], feed, day, ())
                if result.comparable and result.entity_id == crop_id:
                    return True
        return False

    def decision(self, decision: Decision) -> HistoryMarket | None:
        key = decision.quote_date, decision.lot
        if key not in self.projected:
            receipts = self.window.days[decision.quote_date].receipts
            admissions = []
            for reference in decision.applicable:
                part = receipts[reference.receipt]
                source = reference.key
                codes = part.screen.lots[source].commodity_codes
                admissions.append(self.admit(source[:3], source[3], part.receipt.source, decision.quote_date,
                                             tuple(sorted(codes))))
            market, result = admissions[0]
            # Coalescing equal triples keeps every applicable reference. Price the
            # lot only if they all verify the same canonical market and commodity.
            verified = market is not None and all(
                candidate is not None and candidate.id == market.id and
                unit.comparable and unit.entity_id == result.entity_id for candidate, unit in admissions
            )
            self.projected[key] = self._eligible(market, result) if verified else None
        return self.projected[key]

    def _eligible(self, market: Market | None, result: Resolution) -> HistoryMarket | None:
        if market is None or not result.comparable:
            return None
        if market.reason is None and result.entity_id in self.excluded[market.id]:
            return None
        self._remember(market)
        return HistoryMarket(market.state_id, result.entity_id, market.id)

    def older(self, observation: OlderObservation, latest: dict[HistoryMarket, date]) -> bool:
        label = observation.market_crop[1]
        provenance = observation.provenance
        day = observation.quote_date
        market, result = self.admit(provenance.source_market, label, provenance.feed, day,
                                    provenance.commodity_codes)
        projected = self._eligible(market, result)
        if projected and market.reason is None and projected.crop_id in self.membership[market.id]:
            latest[projected] = max(latest.get(projected, date.min), day)
            return True
        return False

    def crop(self, pair: Pair) -> dict:
        crop = self.registry.commodities[pair[1]]
        labels = sorted({source["label"] for source in crop["sources"]})
        primary = next((source["label"] for source in crop["sources"] if source["feed"] == "daily"),
                       labels[0] if labels else crop["names"]["en"])
        return {"id": crop["id"], "names": names(crop), "sourceLabel": primary,
                "category": crop["category"].replace(" ", "-")}

    def crop_aliases(self, crop_id: str, primary: str) -> list[str]:
        return sorted({source["label"] for source in self.registry.commodities[crop_id]["sources"]} - {primary})

    def neighbours(self) -> dict[str, list[str]]:
        result = {key: [] for key in self.registry.districts}
        by_state = defaultdict(list)
        for key, anchor in sorted(self.anchors.items()):
            by_state[self.registry.districts[key]["stateId"]].append((key, anchor["coordinates"]))
        for group in by_state.values():
            for (first, origin), (second, destination) in combinations(group, 2):
                if haversine_km(origin, destination) <= NEIGHBOUR_LIMIT_KM:
                    result[first].append(second)
                    result[second].append(first)
        return {key: sorted(values) for key, values in result.items()}

    def district_market(self, market: Market) -> dict:
        geo = self.config.market_geo.get(market.id, {})
        gate = self.gates.get(market.id)
        return {"id": market.id, "names": market.names, "sourceTuple": market.source,
                "displayDistrictId": market.district_id, "channel": market.channel,
                "searchAliases": sorted({source[2] for source in self.aliases["market", market.id]} - {market.source[2]}),
                "cropIds": sorted(self.membership[market.id]),
                "gate": gate["coordinates"] if gate else None, "verifiedOn": gate["date"] if gate else None,
                "reviewReason": self.gate_issues.get(market.id, geo.get("endpointReason")),
                **self.registry.market_fee(market.id, on=self.window.through)}

    def route(self, origin_id: str, market: Market) -> dict:
        origin = self.anchors.get(origin_id)
        if origin is None:
            return {"marketId": market.id, "oneWayKm": None, "method": "unknown", "asOf": None,
                    "destinationMethod": None, "source": None, "reason": "origin_anchor_missing"}
        destination = self.anchors[market.district_id]
        geo = self.config.market_geo.get(market.id, {})
        endpoint = self.gates.get(market.id) or geo.get("anchor")
        method = ENDPOINT_METHODS.get(endpoint["precision"]) if endpoint else None
        if (not method or (method != "field_verified" and
                           haversine_km(destination["coordinates"], endpoint["coordinates"]) > MARKET_REVIEW_LIMIT_KM)):
            endpoint, method = destination, "district_fallback"
        route = district_route({"anchor": origin["coordinates"], "fetchedOn": origin["date"]},
                               {"id": market.id, "routePoint": endpoint["coordinates"],
                                "routePointFetchedOn": endpoint["date"], "method": method})
        if route["method"] == "unknown":
            return {"source": None, **route}
        provider = ENDPOINT_SOURCES.get(endpoint.get("source"))
        label = ENDPOINT_LABELS[method]
        if provider:
            label = f"{label} ({provider})"
        return {**route, "source": f"Great-circle distance × {ROAD_DISTANCE_FACTOR} to {label}", "reason": None}
