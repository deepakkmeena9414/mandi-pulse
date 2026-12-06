"""Rebuild MP-41's national registry and geography from frozen local evidence."""

import argparse
from collections import defaultdict
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from pipeline.archive import atomic_write
from pipeline.codec import ROOT, digest, encode, parse_iso_date, read_json
from pipeline.coverage import FEE_FIELDS, UNKNOWN_FEE, Registry
from pipeline.geography import district_neighbours
from scripts.geo.enrichment import DISTRICT_QUERY, cached_query
from scripts.geo.import_geography import (
    APMC, Importer, PilotEvidence, WikidataDistricts, market_name, missing, review,
)
from scripts.geo.inventory import INVENTORY
from scripts.geo.place_aliases import AuditAliases, append_bindings
from scripts.geo.place_evidence import (
    SettlementCache, cached_osm, district_identity, district_without_point, reviewed_endpoint,
)
from scripts.geo.place_names import (
    PILOT_NAMES, compose_market_hindi, direct_hindi, distinct_hindi, locale_fields, reviewed_places,
)
from scripts.geo.place_report import reports

GEO = Path("config/geo")
REG = Path("config/registry")
REVIEW = GEO / "place-review.json"
ALLOCATION = GEO / "place-ids.json"
ROSTER_FILES = ("states", "commodities")
INVENTORY_EVIDENCE = "data/geo/inventory-2026-12-06.json"
PILOT_ALIASES = "data/snapshots/2026-11-29-district-adjacency.json"
CHANNEL_CONTRACT = "docs/adr/0011-nationwide-registry-and-bundle.md#register-identity-units-and-coverage-separately"


def load_registry(staging, roster, districts, markets, aliases):
    for name, rows in {**roster, "districts": districts, "markets": markets, "aliases": aliases}.items():
        (staging / f"{name}.json").write_bytes(encode(rows))
    return Registry(staging)


def state_aliases(events):
    state_ids = {row["id"] for row in events if row.get("kind") == "state"}
    return [row for row in events if row.get("kind") == "state" or row.get("retires") in state_ids]


def reviewed_rows(document, key):
    rows = {tuple(row["sourceTuple"]): row for row in document[key]}
    if len(rows) != len(document[key]):
        raise ValueError(f"Duplicate source tuple in {key}")
    return rows


def channel_for(raw, prior, day):
    parsed = market_name(raw)
    rules = [rule for rule in parsed.rules if rule in {"Uzhavar Sandhai", "Rythu Bazar", "APMC"}]
    if len(set(rules)) > 1:
        return None, None, "conflicting_channel_descriptors"
    if rules:
        rule = rules[0]
        if rule == "APMC":
            descriptor = APMC.search(raw).group(0)
            channel, channel_type = "wholesale", "regulated_wholesale"
        else:
            descriptor = next(label for label in parsed.descriptors if label.strip().casefold() == rule.casefold())
            channel, channel_type = "other", "farmers_direct_retail"
        return channel, {"descriptor": descriptor, "rule": rule, "evidence": CHANNEL_CONTRACT,
                         "reviewDate": day, "type": channel_type}, None
    if prior and prior["channel"]:
        return prior["channel"], {"evidence": "config/geo/markets.json", "reviewDate": prior["fetchedOn"]}, None
    return None, None, "channel_unreviewed"


def allocator(groups, pinned_rows, prefix):
    """Use stored IDs and require evidence to remain consistent with their original groups."""
    pinned = {tuple(source): key for source, key in pinned_rows} if pinned_rows is not None else None
    if pinned is not None and (len(pinned) != len(pinned_rows) or set(pinned) != set(groups)):
        raise ValueError(f"Review {prefix} ID allocations for the exact inventory")
    assigned, owners = {}, {}
    next_id = 0
    for source, (identity, pilot_id) in sorted(groups.items()):
        if identity not in assigned:
            next_id += int(pilot_id is None)
            assigned[identity] = pinned[source] if pinned is not None else pilot_id or f"{prefix}-{next_id:06}"
        identifier = assigned[identity]
        if ((pinned is not None and identifier != pinned[source]) or (pilot_id and identifier != pilot_id)
                or owners.setdefault(identifier, identity) != identity):
            raise ValueError(f"Conflicting {prefix} review or ID allocation for {source}")
    return {source: assigned[identity] for source, (identity, _) in sorted(groups.items())}


class PlaceBuild:
    def __init__(self, root, baseline, inventory, review_input, pinned, *, wikidata_dir=None, pending_sources=()):
        self.root = root
        self.baseline = baseline
        self.pilot = PilotEvidence(root)
        self.pilot_names = read_json(root / PILOT_NAMES)
        self.day = parse_iso_date(review_input["reviewDate"]).isoformat()
        self.frozen = wikidata_dir or root / "data/geo/wikidata"
        entry = cached_query(self.frozen, DISTRICT_QUERY, None)
        if not entry:
            raise ValueError("The frozen MP-40 district response is required")
        self.wikidata = WikidataDistricts(entry)
        self.settlements = SettlementCache(self.frozen)
        self.inventory = inventory
        self.audit_aliases = AuditAliases(inventory)
        self.importer = Importer(inventory, baseline, self.pilot, {}, {}, None, self.frozen)
        self.aliases = reviewed_rows(review_input, "districtAliases")
        self.holds = reviewed_rows(review_input, "districtHolds")
        self.overrides = reviewed_rows(review_input, "locations")
        self.osm_approvals = reviewed_rows(review_input, "cachedOsm")
        self.market_displays = reviewed_rows(review_input, "marketDisplays")
        self.pinned = pinned
        self.pending_sources = pending_sources
        self.pilot_config = {row["id"]: row for row in read_json(root / "config/coverage.json")["markets"]}

    def point(self, source, scope, prior, *, market=False, place=None, anchor=None):
        override = self.overrides.get(source)
        if override and (override["coordinates"] is None or override["precision"] == "surveyed_gate"):
            return reviewed_endpoint(override, scope, market=market, anchor=anchor)
        if prior and market:
            if self.pilot_config.get(prior["id"], {}).get("verifiedOn"):
                config = self.pilot_config[prior["id"]]
                return reviewed_endpoint({"stateId": scope.state["id"], "districtId": scope.district_id,
                                          "names": {}, "coordinates": config["gate"], "precision": "surveyed_gate",
                                          "date": config["verifiedOn"], "entityId": prior["id"],
                                          "evidence": "config/coverage.json"}, scope, market=True, anchor=anchor)
        if override:
            return reviewed_endpoint(override, scope, market=market, anchor=anchor)
        if prior:
            approved = self.pilot.accepted(prior, scope, market=market, anchor=anchor)
            if approved.location:
                if not market:
                    return replace(approved, location={**approved.location, "coordinates": prior["anchor"]})
                return approved
        else:
            approved = None
        if source in self.osm_approvals:
            grant = self.osm_approvals[source]
            if (grant["stateId"], grant["districtId"]) != (scope.state["id"], scope.district_id):
                return review("reviewed_osm_identity_mismatch")
            return cached_osm(self.root, grant, scope, market=market, place=place, anchor=anchor)
        return approved

    def state_bindings(self):
        by_label = defaultdict(list)
        for row in self.inventory["districts"]:
            by_label[row["sourceTuple"][0]].extend(row["observations"])
        for label, observations in sorted(by_label.items()):
            state, error = self.importer.state_for({"sourceTuple": (label,), "observations": observations})
            if error:
                raise ValueError(f"Missing reviewed state for {label}")
            for event in self.audit_aliases.bindings(
                    "state", state["id"], (label,), observations, "identity", INVENTORY_EVIDENCE):
                yield event, None

    def resolve_districts(self):
        observed = {tuple(row["sourceTuple"]): row for row in self.inventory["districts"]}
        extras = {prior["id"] for prior in self.pilot.districts.values()} - {
            self.pilot.district_id(*source) for source in observed}
        for key in sorted(extras):
            prior = self.pilot.districts[key]
            state = next(label for label, state_id in self.pilot.states.items() if state_id == prior["stateId"])
            source = (state, prior["sourceLabel"])
            observed[source] = {"sourceTuple": source, "observations": []}
        if (self.aliases.keys() | self.holds.keys()) - observed.keys() or self.aliases.keys() & self.holds.keys():
            raise ValueError("District review must refer to one known exact tuple")
        work, groups = {}, {}
        for source, row in sorted(observed.items()):
            state, error = self.importer.state_for(row) if row["observations"] else (
                self.importer.state_for({"sourceTuple": source, "observations": [
                    {"feed": "daily", "arrivalDate": self.day}]}))
            if error:
                raise ValueError(f"Missing reviewed state for {source}")
            scope, error = self.importer.scope_for(row, state)
            if error:
                raise ValueError(f"Unexpected baseline district binding for {source}")
            aliases = self.pilot.aliases.get(source)
            if aliases:
                scope = replace(scope, names=tuple(sorted(set((*scope.names, aliases)))))
            identity = district_identity(self.wikidata, scope, source[1],
                                         alias=self.aliases.get(source), hold=self.holds.get(source))
            prior = self.pilot.districts.get(scope.district_id)
            pending = bool(identity.reason and (not prior or identity.reason in {"state_mismatch", "district_homonym"}))
            key = (state["id"], identity.lgd) if identity.lgd else source
            groups[source] = key, scope.district_id
            work[source] = (row, scope, identity, prior, pending)

        keys = allocator(groups, self.pinned["districts"] if self.pinned else None, "district")
        entities, output, contexts, events = {}, {}, {}, {}
        for source, (row, scope, identity, prior, pending) in work.items():
            state_id, key = scope.state["id"], keys[source]
            name = prior["names"]["en"] if prior else identity.name
            scope = replace(scope, district={"id": key, "names": {"en": name}},
                            names=tuple(sorted({*scope.names, identity.name, name})))
            point = (self.point(source, scope, prior) if not pending else None) or district_without_point(identity)
            hindi = direct_hindi(name, point, self.pilot, state_id, prior, self.pilot_names,
                                 identity.hindi, identity.evidence, self.day, district=True)
            hindi = distinct_hindi(name, hindi)
            row_evidence = identity.evidence
            if prior:
                row_evidence += f'; config/geo/districts.json ({key})'
            if source in self.pilot.aliases:
                row_evidence += f"; {PILOT_ALIASES}"
            district = {"id": key, "stateId": state_id, "succession": None, "lgdCode": identity.lgd,
                        **locale_fields(name, hindi)}
            if key in entities and entities[key] != district:
                raise ValueError(f"Inconsistent canonical district for {source}")
            entities[key] = district
            contexts[key] = (scope, identity, point.location)
            output[source] = {"entityId": key, "stateId": state_id, "sourceTuple": source,
                              "observed": bool(row["observations"]), "names": {"en": name, "hi": hindi},
                              "lgdCode": identity.lgd, "identityStatus": "pending" if pending else "registered",
                              "identityEvidence": row_evidence, "candidateIds": identity.candidate_ids,
                              "wikidataCandidate": identity.candidate, "anchor": point.location,
                              "anchorReason": point.reason, "anchorReview": point.evidence}
            if pending:
                output[source]["identityReason"] = identity.reason
            reviewed_on = None
            if not pending and source in self.pending_sources:
                owner_review = self.aliases.get(source, {})
                reviewed_on = parse_iso_date(owner_review.get("effectiveFrom", self.day)).isoformat()
            canonical = (source[0], name)
            established = not pending and canonical != source and (
                canonical not in work or keys.get(canonical) == key)
            if established:
                for event in self.audit_aliases.bindings("district", key, canonical, row["observations"],
                                                        "identity", row_evidence, start=reviewed_on):
                    slot = event["feed"], canonical
                    if slot not in events or event["effectiveFrom"] < events[slot][0]["effectiveFrom"]:
                        events[slot] = event, None
            for event in self.audit_aliases.bindings("district", key, source, row["observations"],
                                                    "pending" if pending else "identity", row_evidence):
                events[event["feed"], source] = event, reviewed_on
        plain = {key: {"stateId": scope.state["id"], "anchor": anchor and anchor["coordinates"]}
                 for key, (scope, _, anchor) in contexts.items()}
        neighbours = district_neighbours(plain)
        for row in output.values():
            row["neighbourIds"] = neighbours[row["entityId"]]
        events = [plan for _, plan in sorted(events.items())]
        return entities, output, contexts, events, keys

    def resolve_markets(self, districts, contexts):
        inventory = {tuple(row["sourceTuple"]): row for row in self.inventory["markets"]}
        groups = {source: (source, self.pilot.markets.get(source, {}).get("id")) for source in inventory}
        if self.market_displays.keys() - groups.keys():
            raise ValueError("Display review references an unknown exact market tuple")
        if self.pilot.markets.keys() - groups.keys():
            raise ValueError("The inventory omitted a pilot market")
        keys = allocator(groups, self.pinned["markets"] if self.pinned else None, "market")
        if (self.overrides.keys() | self.osm_approvals.keys()) - (districts.keys() | inventory.keys()):
            raise ValueError("Point review references a tuple outside the place registry")
        entities, output, events = {}, {}, []
        for source, row in sorted(inventory.items()):
            key = keys[source]
            parent = districts[source[:2]]
            state_id = parent["stateId"]
            prior = self.pilot.markets.get(source)
            district_id = (prior["displayDistrictId"] if prior else
                           parent["entityId"] if parent["identityStatus"] == "registered" else None)
            names = market_name(source[2])
            channel, channel_review, channel_reason = channel_for(source[2], prior, self.day)
            display_review = self.market_displays.get(source)
            display = (display_review["name"] if display_review else
                       prior["names"]["en"] if prior else source[2].strip())
            anchor, endpoint = self.market_endpoint(source, prior, contexts.get(district_id), names)
            label = direct_hindi(display, endpoint, self.pilot, state_id, prior, self.pilot_names,
                                 None, None, self.day)
            entity = {"id": key, "stateId": state_id, "displayDistrictId": district_id,
                      "channel": channel, "succession": None}
            fee = {**self.pilot_config.get(key, {}), **(prior or {})}
            if any(field in fee for field in FEE_FIELDS):
                entity["fee"] = {field: fee.get(field) for field in FEE_FIELDS}
            elif not prior and state_id in {"mp", "up"} and channel == "wholesale":
                entity["fee"] = {**UNKNOWN_FEE, "feeSource": "Covered sale at this market awaits review"}
            entities[key] = entity
            evidence = "config/geo/markets.json" if prior else INVENTORY_EVIDENCE
            if prior and district_id != parent["entityId"]:
                evidence += f"; {PILOT_ALIASES} (reviewed display district)"
            events.extend((event, None) for event in self.audit_aliases.bindings(
                "market", key, source, row["observations"], "identity", evidence))
            output[source] = {"entityId": key, "stateId": state_id, "sourceTuple": source,
                              "displayDistrictId": district_id, "names": {"en": display, "hi": label},
                              "status": "source_only" if district_id is None or not prior else "pilot",
                              "channel": channel, "channelReview": channel_review, "channelReason": channel_reason,
                              "anchor": endpoint.location, "endpointStatus": endpoint.status,
                              "endpointReason": endpoint.reason, "endpointReview": endpoint.evidence,
                              "endpointCandidateIds": endpoint.candidates,
                              "districtFallback": anchor if not endpoint.location else None,
                              "gate": endpoint.location if endpoint.location and
                              endpoint.location["precision"] == "surveyed_gate" else None,
                              "rightToTrade": None, "identityEvidence": evidence}
            if display_review:
                output[source]["displayNameEvidence"] = display_review["evidence"]
        same_state_places = reviewed_places(districts, output)
        for row in output.values():
            english, hindi = row["names"]["en"], row["names"]["hi"]
            if not hindi["text"]:
                hindi = compose_market_hindi(english, row["stateId"], self.pilot.transliterations,
                                             same_state_places, self.day)
            row["names"]["hi"] = distinct_hindi(english, hindi)
            entities[row["entityId"]].update(locale_fields(english, row["names"]["hi"]))
        return entities, output, events, keys

    def market_endpoint(self, source, prior, context, names):
        if not context:
            return None, missing("district_identity_unresolved")
        scope, identity, anchor = context
        prior_result = self.point(source, scope, prior, market=True, place=names.place, anchor=anchor)
        if prior_result and (prior_result.location or source in self.overrides or source in self.osm_approvals
                             or prior_result.reason == "over_60_km_from_district_anchor"):
            return anchor, prior_result
        if "review_brackets" in names.rules:
            return anchor, review("market_place_qualifier")
        if not names.place:
            return anchor, missing("market_place_name_empty")
        result = self.settlements.endpoint(identity, names.place, anchor)
        return anchor, prior_result if prior_result and result.reason == "wikidata_settlement_cache_missing" else result


def sorted_entities(entities):
    return [row for _, row in sorted(entities.items())]


def build(root=ROOT, *, wikidata_dir=None, allocate=False):
    roster = {name: read_json(root / REG / f"{name}.json") for name in ROSTER_FILES}
    accepted = read_json(root / REG / "aliases.json")
    previous = Registry(root / REG)
    inventory = read_json(root / INVENTORY.relative_to(ROOT))
    review_input = read_json(root / REVIEW)
    allocation_path = root / ALLOCATION
    if allocate and allocation_path.exists():
        raise ValueError("Place IDs are already allocated")
    pinned = None if allocate else read_json(allocation_path)
    if pinned and pinned["inventoryDigest"] != digest(inventory):
        raise ValueError("The frozen inventory changed. Review new ID allocations before rebuilding.")

    with TemporaryDirectory() as temporary:
        staging = Path(temporary)
        baseline = load_registry(staging, roster, [], [], state_aliases(accepted))
        pending_sources = {tuple(event["sourceTuple"]) for event in accepted
                           if event.get("kind") == "district" and event["decision"] == "pending"}
        builder = PlaceBuild(root, baseline, inventory, review_input, pinned, wikidata_dir=wikidata_dir,
                             pending_sources=pending_sources)
        districts, geo_districts, contexts, district_events, district_ids = builder.resolve_districts()
        markets, geo_markets, market_events, market_ids = builder.resolve_markets(geo_districts, contexts)
        registry = {
            "districts": sorted_entities(districts), "markets": sorted_entities(markets),
            "aliases": append_bindings(accepted, [*builder.state_bindings(), *district_events, *market_events]),
        }
        candidate = load_registry(staging, roster, **registry)
        candidate.validate_successor(previous)
        for row in geo_markets.values():
            row["fee"] = candidate.market_fee(row["entityId"], on=parse_iso_date(builder.day))
        files = {REG / f"{name}.json": record_lines(rows) for name, rows in registry.items()}
        files.update({
            ALLOCATION: encode({"inventoryDigest": digest(inventory), "districts": list(district_ids.items()),
                                "markets": list(market_ids.items())}),
            GEO / "national-districts.json": sidedata(candidate, geo_districts),
            GEO / "national-markets.json": sidedata(candidate, geo_markets),
        })
        files.update(reports(root, builder, candidate, geo_districts, geo_markets, registry["aliases"]))
        return files


def record_lines(rows):
    return b"[\n" + b",\n".join(b"  " + encode(row).rstrip(b"\n") for row in rows) + b"\n]\n"


def sidedata(registry, rows):
    return (b'{\n  "registryRevision": ' + encode(registry.revision).rstrip(b"\n")
            + b',\n  "rows": ' + record_lines(sorted_entities(rows)).rstrip(b"\n")
            + b',\n  "schema": 1\n}\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT, help="Write derived paths below this directory")
    parser.add_argument("--allocate", action="store_true", help="Bootstrap IDs for the frozen inventory once")
    args = parser.parse_args()
    for path, content in build(allocate=args.allocate).items():
        atomic_write(args.output / path, content)


if __name__ == "__main__":
    main()
