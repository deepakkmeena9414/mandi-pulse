"""Assemble a validated, shadow-only v2 release for the deployment bridge."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from ..codec import IST, digest, encode, parse_iso_date, parse_timestamp, timestamp
from ..coverage import Registry
from ..observations import CARRY_FORWARD_DAYS, Decision, MergedWindow
from .history import HistoryMarket, Pair, pack_history
from .projection import Projection, PublishingConfig, names
from .state_index import pack_state_index
from .validation import BundleReport, gzip_bytes, measure, validate_bundle

DRAFT_ID = sha256(b"mandi-pulse v2 draft").hexdigest()
GROSS_PART_RAW = 1024 * 1024
GROSS_PART_GZIP = 64 * 1024


@dataclass(frozen=True)
class FeedCheck:
    source: Literal["daily", "historical"]
    target: date
    checked_at: datetime
    status: Literal["awaiting_final", "ok", "empty", "partial", "failed", "unchanged"]

    def record(self) -> dict:
        if self.checked_at.utcoffset() is None:
            raise ValueError("A feed check needs an explicit time zone")
        return {"source": self.source, "targetDate": str(self.target),
                "checkedAt": timestamp(self.checked_at), "status": self.status}


@dataclass(frozen=True)
class AttemptHealth:
    """Supply the real due slot and any feed checks outside the replay inventory."""

    scheduled_at: datetime
    status: Literal["pending", "ok", "late", "failed"]
    feeds: tuple[FeedCheck, ...] = ()
    incidents: tuple[str, ...] = ()


@dataclass(frozen=True)
class PublishedV2:
    manifest: dict
    report: BundleReport


def _shard(**fields) -> dict:
    return {"schemaVersion": 2, "releaseId": DRAFT_ID, **fields}


def _pack_rows(entries: list[tuple[HistoryMarket, Decision]]) -> dict:
    receipts = {}
    rows = []
    for market, item in entries:
        receipt_id = item.winner.receipt
        if receipt_id not in receipts:
            receipts[receipt_id] = (len(receipts), {
                "id": receipt_id, "date": str(item.quote_date),
                "fetchedAt": timestamp(parse_timestamp(item.fetched_at)),
                "source": "daily" if item.source == "seed" else item.source,
            })
        variety, grade = item.lot[2:]
        flags = ["generic_variety"] if variety in ("Other", "I Sort") else []
        if item.source == "seed":
            flags.append("seed_example_only")
        rows.append([market.market_id, variety, grade, *item.prices, receipts[receipt_id][0], flags])
    return {"receipts": [entry for _, entry in receipts.values()], "rows": rows}


def _gross_parts(pair: Pair, entries: list, projection: Projection) -> tuple[list, dict[str, bytes]]:
    # Binary search a deterministic prefix. Every lot is retained even if a
    # market spans several parts. The exact final bytes are gated again below.
    state_id, crop_id = pair
    parts, files = [], {}
    start = 0
    while start < len(entries):
        part_id = f"{len(parts) + 1:03}"
        path = f"gross/{state_id}/{crop_id}/{part_id}.json"

        def candidate(end: int):
            subset = entries[start:end]
            ids = sorted({market.market_id for market, _ in subset})
            return ids, encode(_shard(stateId=state_id, cropId=crop_id, partId=part_id,
                                     markets=[projection.markets[key].gross() for key in ids], **_pack_rows(subset)))

        lower, upper = start, len(entries)
        best = None
        while lower < upper:
            end = upper if best is None and lower == start and upper == len(entries) else (lower + upper + 1) // 2
            ids, raw = candidate(end)
            if len(raw) <= GROSS_PART_RAW and gzip_bytes(raw) <= GROSS_PART_GZIP:
                lower, best = end, (ids, raw)
            else:
                upper = end - 1
        if best is None:
            # Keep the oversized lot intact for the final gate and family report.
            lower = start + 1
            best = candidate(lower)
        ids, raw = best
        parts.append({"id": part_id, "marketIds": ids})
        files[path] = raw
        start = lower
    return parts, files


def _replay_checks(window: MergedWindow, *, include_awaiting: bool = False) -> list[dict]:
    latest = {}
    for day, merged in window.days.items():
        for receipt_id, item in merged.receipts.items():
            receipt = item.receipt
            role = merged.roles[receipt_id]
            if receipt.is_seed or (role != "applicable" and not (include_awaiting and role == "awaiting_refresh")):
                continue
            check = FeedCheck(receipt.source, day, receipt.fetched_at,
                              "awaiting_final" if role == "awaiting_refresh" else "ok")
            key = check.source, check.target
            order = check.checked_at, receipt.version_order
            if key not in latest or order > latest[key][0]:
                latest[key] = order, check
    return [check.record() for _, (_, check) in sorted(latest.items())]


def stable_health_for(pointer: dict, snapshot: dict, health: AttemptHealth, *, replay_checks: tuple[dict, ...] = ()) -> dict:
    """Build mutable health against an existing immutable price revision and its health snapshot."""
    if health.scheduled_at.utcoffset() is None:
        raise ValueError("The due slot needs an explicit time zone")
    last_complete = {key: pointer[key] for key in ("releaseId", "arrivalDate", "fetchedAt")}
    if snapshot["releaseId"] != pointer["releaseId"] or snapshot["lastComplete"] != last_complete:
        raise ValueError("Health snapshot does not match the price pointer")
    through = max(parse_iso_date(pointer["arrivalDate"]), health.scheduled_at.astimezone(IST).date())
    first = str(through - timedelta(days=29))
    checks = {}
    for check in (*snapshot["feeds"], *replay_checks, *(item.record() for item in health.feeds)):
        target = check["targetDate"]
        key = check["source"], target
        if first <= target <= str(through) and (key not in checks or
                parse_timestamp(check["checkedAt"]) >= parse_timestamp(checks[key]["checkedAt"])):
            checks[key] = check
    return {
        "schemaVersion": 2, "lastComplete": last_complete,
        "dueSlot": {"scheduledAt": timestamp(health.scheduled_at), "status": health.status},
        "feeds": [check for _, check in sorted(checks.items())],
        "incidents": sorted(set(snapshot["incidents"]).union(health.incidents)),
    }


def _district_files(projection: Projection, current: dict[Pair, list], latest: dict) -> dict[str, dict]:
    registry = projection.registry
    neighbours = projection.neighbours()
    rows_by_market = defaultdict(list)
    for rows in current.values():
        for market, item in rows:
            rows_by_market[market.market_id].append((market.crop_id, item))
    by_district = defaultdict(list)
    market_docs = {}
    for market_id in sorted(projection.membership):
        if projection.membership[market_id]:
            market = projection.markets[market_id]
            by_district[market.district_id].append(market_id)
            market_docs[market_id] = projection.district_market(market)
    files = {}
    for district_id, district in sorted(registry.districts.items()):
        state_id = district["stateId"]
        anchor = projection.anchors.get(district_id)
        ids = sorted(market_id for local in [district_id, *neighbours[district_id]] for market_id in by_district[local])
        counts = defaultdict(Counter)
        last_by_crop = {}
        lot_counts = defaultdict(Counter)
        for market_id in ids:
            for crop_id in projection.membership[market_id]:
                counts.setdefault(crop_id, Counter())
                known = latest.get(HistoryMarket(state_id, crop_id, market_id))
                if known is not None:
                    last_by_crop[crop_id] = max(last_by_crop.get(crop_id, date.min), known)
            for crop_id, item in rows_by_market[market_id]:
                counts[crop_id]["fresh" if item.quote_date == projection.window.through else "carried"] += 1
                lot_counts[crop_id][item.lot[2:], item.quote_date] += 1
        availability = []
        for crop_id, count in sorted(counts.items()):
            # The reader checks the newest displayed quote when a comparison is available.
            last = max((day for _, day in lot_counts[crop_id]), default=last_by_crop.get(crop_id))
            availability.append({
                "cropId": crop_id, "fresh": count["fresh"], "carried": count["carried"],
                "lastQuoteDate": str(last) if last is not None else None,
                "comparableLots": len({lot for (lot, _), size in lot_counts[crop_id].items() if size >= 2}),
            })
        osm_origin = {"anchorSource": anchor["source"]} if anchor and anchor.get("source") in ("nominatim", "osm") else {}
        files[f"districts/{district_id}.json"] = _shard(
            stateId=state_id, districtId=district_id, anchor=anchor["coordinates"] if anchor else None,
            **osm_origin,
            neighbourIds=neighbours[district_id], markets=[market_docs[key] for key in ids],
            routes=[projection.route(district_id, projection.markets[key]) for key in ids],
            availability=availability, validatedRoutes=[],
        )
    return files


def _indexes(projection: Projection, quotes: dict, gross: dict, history: dict, promoted: dict,
             promoted_market_ids: dict) -> dict:
    registry = projection.registry
    by_state = defaultdict(list)
    for key, row in sorted(registry.districts.items()):
        by_state[row["stateId"]].append({"id": key, "names": names(row),
                                        "searchAliases": sorted({src[1] for src in projection.aliases["district", key]})})
    roster = defaultdict(set)
    supported = projection.supported
    for market_id, crops in projection.membership.items():
        if crops:
            state_id = projection.markets[market_id].state_id
            roster[state_id].add(market_id)
            supported[state_id].update(crops)
    # Gross-only crop names live in the gross directory. A fresh gross-only
    # crop is also included in the state index so state health can name it.
    for state_id, crop_id in promoted:
        supported[state_id].add(crop_id)
    files = {}
    for state_id in sorted(registry.states):
        crops = []
        health_crops = []
        for crop_id in sorted(supported[state_id]):
            pair = state_id, crop_id
            crop = projection.crop(pair)
            crops.append({**crop, "searchAliases": projection.crop_aliases(crop_id, crop["sourceLabel"]),
                          "reportingMarkets": len(projection.reporting[pair] & roster[state_id]),
                          "hasQuotes": pair in quotes, "hasHistoryDirectory": pair in history and pair not in quotes})
            health_crops.append({"cropId": crop_id, "reportingMarkets": len(promoted_market_ids.get(pair, ())),
                                 "rows": promoted.get(pair, 0)})
        crops.sort(key=lambda crop: (-crop["reportingMarkets"], crop["id"]))
        files[f"states/{state_id}.json"] = _shard(
            stateId=state_id, **pack_state_index(by_state[state_id], sorted(roster[state_id]), crops),
        )
        files[f"health/{state_id}.json"] = _shard(
            stateId=state_id, reportingMarkets=len(projection.promoted_markets[state_id]), crops=health_crops,
            exclusions=[{"sourceLabel": label, "reason": reason, "rows": count}
                        for (label, reason), count in sorted(projection.exclusions[state_id].items())],
        )
        if projection.dropped_gates[state_id]:
            files[f"health/{state_id}.json"]["droppedGates"] = projection.dropped_gates[state_id]
        if state_id in gross:
            crops = gross[state_id]
            parts = [part for crop in crops for part in crop["parts"]]
            market_ids = sorted({market_id for part in parts for market_id in part["marketIds"]})
            positions = {market_id: index for index, market_id in enumerate(market_ids)}
            for part in parts:
                part["marketRefs"] = [positions[key] for key in part.pop("marketIds")]
            files[f"gross/{state_id}/index.json"] = _shard(stateId=state_id, marketIds=market_ids, crops=crops)
    return files


def build_bundle(window: MergedWindow, registry: Registry, config: PublishingConfig,
                 health: AttemptHealth) -> tuple[dict, dict[str, bytes]]:
    if window.config_revision != registry.revision:
        raise ValueError("Replay registry revision differs from publication registry")
    if health.scheduled_at.utcoffset() is None:
        raise ValueError("The due slot needs an explicit time zone")
    projection = Projection(window, registry, config)
    days = [{"date": str(day), "dayStatus": item.status, "historicalReceiptId": item.historical,
             "finalizedAt": timestamp(parse_timestamp(item.finalized_at)) if item.finalized_at else None}
            for day, item in sorted(window.days.items()) if item.status is not None]
    clocks = [part.receipt.fetched_at for merged in window.days.values()
              for ref, part in merged.receipts.items() if merged.roles[ref] == "applicable"]
    if not clocks:
        raise ValueError("Cannot publish a window without an applicable capture")
    fetched_at = timestamp(max(clocks))

    accepted = Counter()
    carry_candidates = []
    for day, merged in window.days.items():
        for observation in merged.lots.values():
            if observation.prices is None:
                continue
            market = projection.decision(observation)
            if market is not None:
                accepted[market, observation.lot[2:], observation.quote_date] += 1
                if 0 <= (window.through - day).days <= CARRY_FORWARD_DAYS:
                    carry_candidates.append((market, observation))
    collisions = {key for key, count in accepted.items() if count > 1}

    def eligible(item: Decision) -> bool:
        market = projection.decision(item)
        return market is not None and (market, item.lot[2:], item.quote_date) not in collisions

    def history_market(item: Decision) -> HistoryMarket | None:
        if eligible(item):
            market = projection.decision(item)
            if projection.markets[market.market_id].reason is None:
                return market
        return None

    # Keep the same canonical lot across admitted aliases of a commodity.
    latest = {}
    window.older_last_quotes(lambda observation: projection.older(observation, latest))
    for (market, _, day), count in accepted.items():
        if count == 1 and projection.markets[market.market_id].reason is None:
            projection.membership[market.market_id].add(market.crop_id)
            latest[market] = max(latest.get(market, date.min), day)
    selected = {}
    for market, item in carry_candidates:
        lot = item.lot[2:]
        if (market, lot, item.quote_date) in collisions:
            continue
        key = market, lot
        previous = selected.get(key)
        if previous is None or item.quote_date > previous.quote_date:
            selected[key] = item

    quotes, gross = defaultdict(list), defaultdict(list)
    promoted = Counter()
    promoted_market_ids = defaultdict(set)
    for (market, _), item in sorted(selected.items()):
        pair = market[:2]
        if item.quote_date == window.through:
            promoted[pair] += 1
            promoted_market_ids[pair].add(market.market_id)
            projection.promoted_markets[market.state_id].add(market.market_id)
        output = quotes if projection.markets[market.market_id].reason is None else gross
        output[pair].append((market, item))
    history = pack_history(window, release_id=DRAFT_ID, fetched_at=fetched_at, project=history_market)
    files = dict(history.parts)
    for (state_id, crop_id), entries in sorted(quotes.items()):
        files[f"quotes/{state_id}/{crop_id}.json"] = encode(_shard(
            stateId=state_id, cropId=crop_id, history=history.indexes.get((state_id, crop_id), ()), **_pack_rows(entries)))
    for state_id, crop_id in sorted(history.indexes.keys() - quotes.keys()):
        files[f"history/{state_id}/{crop_id}/index.json"] = history.directory(state_id, crop_id)

    gross_indexes = defaultdict(list)
    for pair, entries in sorted(gross.items()):
        parts, part_files = _gross_parts(pair, entries, projection)
        files.update(part_files)
        gross_indexes[pair[0]].append({**projection.crop(pair), "parts": parts})

    states_with_quotes = {state_id for state_id, _ in quotes}
    states = [{"id": key, "names": names(state), "lgdCode": str(state.get("lgdCode")),
               "kind": state["kind"], "sourceLabels": sorted(src[0] for src in projection.aliases["state", key]),
               "hasComparison": key in states_with_quotes, "hasGross": key in gross_indexes, "hasPolygons": False}
              for key, state in sorted(registry.states.items())]
    rules = {key: config.pilot["rules"][key] for key in ("directionEnabled", "deadbandPct", "minDaysPerWeek")}
    vehicles = [{key: vehicle[key] for key in ("id", "names", "ratePerVehicleKm", "source", "asOf")}
                for vehicle in sorted(config.pilot["vehicles"], key=lambda item: item["id"])]
    documents = _indexes(projection, quotes, gross_indexes, history.indexes, promoted, promoted_market_ids)
    documents.update(_district_files(projection, quotes, latest))
    documents["catalogue.json"] = _shard(configRevision=registry.revision, states=states, vehicles=vehicles,
                                         rules=rules, anchorsPath="geography/anchors.json")
    documents["geography/anchors.json"] = _shard(districts=[
        {"stateId": registry.districts[key]["stateId"], "districtId": key,
         "names": names(registry.districts[key]), "anchor": anchor["coordinates"]}
        for key, anchor in sorted(projection.anchors.items())
    ])
    base = f"data/v2/r/{DRAFT_ID}/"
    manifest = _shard(configRevision=registry.revision, arrivalDate=str(window.through), fetchedAt=fetched_at,
                      basePath=base, cataloguePath=base + "catalogue.json", days=days)
    incidents = set()
    if collisions:
        incidents.add("projected_lot_conflict")
    if projection.unknown_state:
        incidents.add("unmapped_report_state")
    # The immutable fallback reports captured data. Only stable health can confirm a due-slot attempt.
    documents["health.json"] = _shard(
        lastComplete={key: manifest[key] for key in ("releaseId", "arrivalDate", "fetchedAt")},
        dueSlot={"scheduledAt": fetched_at, "status": "pending"},
        feeds=_replay_checks(window), incidents=sorted(incidents), days=days,
        reportingStates=sum(bool(ids) for ids in projection.promoted_markets.values()),
        reportingMarkets=sum(map(len, projection.promoted_markets.values())),
    )
    documents["manifest.json"] = manifest
    files.update({path: encode(body) for path, body in documents.items()})
    release_id = digest({path: sha256(raw).hexdigest() for path, raw in files.items()})
    marker = f'"releaseId":"{DRAFT_ID}"'.encode()
    replacement = f'"releaseId":"{release_id}"'.encode()
    finalized = {path: raw.replace(marker, replacement) for path, raw in files.items()}
    base_path = f"data/v2/r/{release_id}/"
    manifest.update(releaseId=release_id, basePath=base_path, cataloguePath=base_path + "catalogue.json")
    snapshot = documents["health.json"]
    snapshot["releaseId"] = release_id
    snapshot["lastComplete"]["releaseId"] = release_id
    stable_health = stable_health_for(manifest, snapshot, health,
                                      replay_checks=tuple(_replay_checks(window, include_awaiting=True)))
    finalized["manifest.json"] = encode(manifest)
    return manifest, {"data/v2/latest.json": finalized["manifest.json"], "data/v2/health.json": encode(stable_health),
                      **{base_path + path: raw for path, raw in finalized.items()}}


def write_bundle(window: MergedWindow, stage: Path, registry: Registry, config: PublishingConfig,
                 health: AttemptHealth) -> PublishedV2:
    """Prepare a new site-shaped staging directory and return its pointer and byte report."""
    if stage.exists():
        raise FileExistsError("V2 staging directory already exists")
    manifest, files = build_bundle(window, registry, config, health)
    report = measure(files)
    validate_bundle(files, report)
    stage.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=stage.parent) as temporary:
        candidate = Path(temporary) / "stage"
        for path, raw in sorted(files.items()):
            target = candidate / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
        os.rename(candidate, stage)
    return PublishedV2(manifest, report)
