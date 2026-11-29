"""Assemble and atomically promote immutable v1 releases."""

import os
import tempfile
from collections import defaultdict
from datetime import date, datetime, timedelta
from itertools import combinations
from pathlib import Path

from .archive import Archive, Receipt, write_json
from .codec import digest, encode, parse_iso_date, read_json, timestamp
from .collect import CaptureError
from .coverage import Coverage
from .screen import Quote, Screened


def _history_days(day: date) -> list[str]:
    return [(day - timedelta(days=offset)).isoformat() for offset in range(29, -1, -1)]


def _coverage_row(pair: tuple[str, str], quotes: list[Quote], config: Coverage) -> dict:
    groups = defaultdict(list)
    for quote in quotes:
        groups[quote.variety, quote.grade].append(quote)
    matches = [group for group in groups.values() if len({q.market for q in group}) > 1]
    positive = 0
    for group in matches:
        for a, b in combinations(group, 2):
            if a.market == b.market or a.prices[1] == b.prices[1]:
                continue
            first = config.geography_district(a.market)
            second = config.geography_district(b.market)
            if first == second or (a.market[0], *sorted((first, second))) in config.neighbors:
                positive += 1
    return dict(stateId=pair[0], cropId=pair[1], markets=len({q.market for q in quotes}),
                groups=len(matches), matchedQuotes=sum(map(len, matches)), positiveLocalPairs=positive)


def _shards(active: dict[date, Receipt], config: Coverage) -> tuple[dict, Screened, list[dict]]:
    day = max(active)
    arrival = day.isoformat()
    markets = defaultdict(dict)
    for source, market in config.markets.items():
        markets[config.states_by_label[source[0]]["id"]][market["id"]] = market
    current = defaultdict(list)
    history = defaultdict(lambda: defaultdict(dict))
    last = None
    for quote_day, receipt in active.items():
        screened = receipt.screened(config)
        if quote_day == day:
            last = screened
        for quote in screened.quotes:
            pair = config.pair(quote.market[0], quote.commodity)
            if pair is None:
                continue
            state_id, crop_id = pair
            market = config.market(quote.market, state_id)
            market_id = market["id"]
            markets[state_id][market_id] = market
            if quote_day == day:
                current[pair].append(quote)
            low, modal, high = quote.prices
            history[state_id, crop_id, market_id][quote.variety, quote.grade][quote_day.isoformat()] = {
                "min": low, "modal": modal, "max": high,
            }
    shards = {
        "catalogue.json": {
            "states": sorted(config.states.values(), key=lambda row: row["id"]),
            "crops": sorted(config.crops.values(), key=lambda row: row["id"]),
            "districts": sorted(config.districts.values(), key=lambda row: row["id"]),
            "vehicles": config.vehicles, "boundaryPath": "boundaries.geojson", "rulesPath": "rules.json",
            "defaults": config.defaults, "configRevision": config.revision,
        },
        "rules.json": config.rules,
        "boundaries.geojson": {"type": "FeatureCollection", "features": []},
    }
    for state_id in sorted(config.states):
        shards[f"markets/{state_id}.json"] = {"markets": sorted(markets[state_id].values(), key=lambda m: m["id"])}
    for district_id, district in config.districts.items():
        # Publish route rows only for reviewed registry entries, independent of reported prices.
        district_ids = {district_id, *district["neighbourIds"]}
        route_markets = [m for m in config.markets.values()
                         if m["displayDistrictId"] in district_ids and m["cropIds"]
                         and m["channel"] == "wholesale"]
        shards[f"routes/{district_id}.json"] = {
            "districtId": district_id, "anchor": district["anchor"],
            "anchorReason": district.get("anchorReason"),
            "routes": [
                {"marketId": market["id"], "oneWayKm": None, "method": "unknown",
                 "asOf": None, "reason": "distance_unverified"}
                for market in sorted(route_markets, key=lambda m: m["id"])
            ],
        }

    coverage = []
    for state_id, crop_id in sorted(config.pairs):
        quotes = current[state_id, crop_id]
        rows = [quote.public(config.market(quote.market, state_id)["id"]) for quote in quotes]
        shards[f"quotes/{state_id}/{crop_id}.json"] = {
            "stateId": state_id, "cropId": crop_id, "arrivalDate": arrival,
            "quotes": sorted(rows, key=lambda q: (q["marketId"], q["variety"], q["grade"])),
        }
        coverage.append(_coverage_row((state_id, crop_id), quotes, config))
    days = _history_days(day)
    for (state_id, crop_id, market_id), series in history.items():
        shards[f"history/{state_id}/{crop_id}/{market_id}.json"] = {
            "stateId": state_id, "cropId": crop_id, "marketId": market_id, "throughDate": arrival,
            "series": [
                {"variety": variety, "grade": grade, "days": [
                    {"date": day_text, **prices.get(day_text, {"min": None, "modal": None, "max": None})}
                    for day_text in days
                ]}
                for (variety, grade), prices in sorted(series.items())
            ],
        }
    assert last is not None
    return shards, last, coverage


def _last_complete(manifest: dict) -> dict:
    return {field: manifest[field] for field in ("releaseId", "arrivalDate", "fetchedAt")}


def _attempt_health(attempted_at: datetime, target: date, status: str, reason: str | None,
                    expected: int | None, received: int, updated: str | None, config: Coverage) -> dict:
    return {
        "schemaVersion": 1, "attemptedAt": timestamp(attempted_at), "targetDate": target.isoformat(),
        "status": status, "reason": reason, "expectedRows": expected, "receivedRows": received,
        "sourceUpdatedAt": updated, "nextAttemptAt": config.next_attempt(attempted_at),
    }


def _install_release(directory: Path, release_id: str, shards: dict) -> None:
    if directory.exists():
        return
    directory.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory.parent) as staging:
        staged = Path(staging) / "release"
        for path, body in sorted(shards.items()):
            destination = staged / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(encode({"schemaVersion": 1, "releaseId": release_id, **body}))
        os.rename(staged, directory)


def publish(archive: Archive, site: Path, config: Coverage, attempted_at: datetime,
            receipt: Receipt) -> dict:
    active = archive.window()
    day = max(active)
    current = active[day]
    shards, screened, coverage = _shards(active, config)
    metadata = current.metadata
    days = _history_days(day)
    provenance = {
        "arrivalDate": metadata["arrivalDate"], "fetchedAt": metadata["fetchedAt"],
        "sourceUpdatedAt": metadata["sourceUpdatedAt"], "configRevision": config.revision,
        "captureSha256": metadata["recordsSha256"],
    }
    quality = screened.quality
    missing_dates = sorted(set(days) - {d.isoformat() for d in active})
    complete_health = {
        **_attempt_health(current.fetched_at, day, "ok", None, metadata["total"], metadata["total"],
                          metadata["sourceUpdatedAt"], config),
        "quality": quality, "coverage": coverage, "missingDates": missing_dates,
    }
    # Hash the payload before adding its release ID so every reference can be verified consistently.
    release_id = digest([1, provenance, [r.metadata for r in active.values()], complete_health, shards])
    base_path = f"data/v1/r/{release_id}/"
    manifest = {
        "schemaVersion": 1, "releaseId": release_id, **provenance,
        "basePath": base_path, "cataloguePath": base_path + "catalogue.json",
    }
    report = {
        "lastComplete": _last_complete(manifest), "quality": quality, "coverage": coverage,
        "qualityReleaseId": release_id, "coverageReleaseId": release_id, "missingDates": missing_dates,
    }
    shards["health.json"] = {
        **complete_health, **report,
    }
    shards["manifest.json"] = manifest
    _install_release(site / base_path, release_id, shards)

    attempt = receipt.metadata
    health = {
        **_attempt_health(attempted_at, receipt.day, "ok", None, attempt["total"], attempt["total"],
                          attempt["sourceUpdatedAt"], config),
        **report,
    }
    stable = site / "data/v1"
    # Commit the pointer last. If it fails, run() rebuilds attempt health from the old pointer.
    write_json(stable / "health.json", health)
    write_json(stable / "latest.json", manifest)
    return manifest


def record_failure(site: Path, config: Coverage, attempted_at: datetime,
                   target: date, error: CaptureError) -> None:
    stable = site / "data/v1"
    report = {
        "lastComplete": None, "quality": None, "coverage": [],
        "qualityReleaseId": None, "coverageReleaseId": None, "missingDates": _history_days(target),
    }
    try:
        manifest = read_json(stable / "latest.json")
    except FileNotFoundError:
        pass
    else:
        complete = read_json(site / manifest["basePath"] / "health.json")
        report = {field: complete[field] for field in report}
        arrival = parse_iso_date(manifest["arrivalDate"])
        if target > arrival:
            window = _history_days(target)
            report["missingDates"] = [
                day for day in window if day > manifest["arrivalDate"] or day in complete["missingDates"]
            ]
    health = {
        **_attempt_health(attempted_at, target, error.status, str(error), error.expected,
                          error.received, timestamp(error.updated) if error.updated else None, config),
        **report,
    }
    write_json(stable / "health.json", health)
