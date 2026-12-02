"""Assemble and atomically promote immutable v1 releases."""

import os
import tempfile
from collections import defaultdict
from datetime import date, datetime, timedelta
from itertools import combinations
from pathlib import Path

from .archive import Archive, Receipt, write_json
from .codec import digest, encode, parse_iso_date, parse_timestamp, read_json, timestamp
from .collect import CaptureError
from .coverage import Coverage
from .geography import district_route
from .reporting import CROP_REPORT_WINDOW_DAYS, MarketCropReports
from .screen import Quote, Screened

REPORT_SHARD = "market-crop-reports.json"


def _history_days(day: date) -> list[str]:
    return [(day - timedelta(days=offset)).isoformat()
            for offset in range(CROP_REPORT_WINDOW_DAYS - 1, -1, -1)]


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


def _public_market(market: dict, crop_ids: list[str]) -> dict:
    fields = ("id", "sourceTuple", "displayDistrictId", "names", "channel", "gate",
              "verifiedOn", "feePct", "feeSource", "feeAsOf", "reason")
    result = {**{field: market[field] for field in fields}, "cropIds": crop_ids}
    if market.get("searchAliases"):
        result["searchAliases"] = market["searchAliases"]
    if "method" in market:
        result.update({
            "locationMethod": market["method"], "locationConfidence": market["confidence"],
            "locationSource": market["routePointSource"], "locationAsOf": market["routePointFetchedOn"],
            "locationReviewReason": market["reviewReason"],
        })
    return result


def _public_district(district: dict, market_aliases: list[str]) -> dict:
    fields = ("id", "stateId", "sourceLabel", "names", "anchor", "neighbourIds")
    aliases = list(dict.fromkeys([*district.get("searchAliases", []), *market_aliases]))
    return {
        **{field: district[field] for field in fields},
        **({"searchAliases": aliases} if aliases else {}),
        "anchorSource": district.get("source") if district["anchor"] is not None else None,
        "anchorAsOf": district.get("fetchedOn") if district["anchor"] is not None else None,
        "anchorReason": district.get("anchorReason"),
    }


def _shards(active: dict[date, Receipt], receipts: dict[date, list[Receipt]],
            config: Coverage, reports: MarketCropReports) -> tuple[dict, Screened, list[dict]]:
    day = max(active)
    arrival = day.isoformat()
    markets = defaultdict(dict)
    for source, market in config.markets.items():
        markets[config.states_by_label[source[0]]["id"]][market["id"]] = market
    current = defaultdict(list)
    history = defaultdict(lambda: defaultdict(dict))
    last = None
    for quote_day, captures in receipts.items():
        selected = active[quote_day]
        screened = selected.screened(config)
        for receipt in captures:
            revision = screened if receipt is selected else receipt.screened(config)
            reports.add(quote_day, revision.crop_reports)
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
    reported = reports.active(config)
    for source in reported:
        state_id = config.states_by_label[source[0]]["id"]
        market = config.market(source, state_id)
        markets[state_id][market["id"]] = market
    markets_by_district = defaultdict(list)
    for market in config.markets.values():
        markets_by_district[market["displayDistrictId"]].append(market)
    shards = {
        "catalogue.json": {
            "states": sorted(config.states.values(), key=lambda row: row["id"]),
            "crops": sorted(config.crops.values(), key=lambda row: row["id"]),
            "districts": [
                _public_district(district, [
                    alias for market in markets_by_district[key] for alias in market.get("searchAliases", [])
                ])
                for key, district in sorted(config.districts.items())
            ],
            "vehicles": config.vehicles, "boundaryPath": "boundaries.geojson", "rulesPath": "rules.json",
            "defaults": config.defaults, "geographyAttribution": config.geo_attribution,
            "configRevision": config.revision, "districtComparisons": True,
        },
        "rules.json": config.rules,
        "boundaries.geojson": {"type": "FeatureCollection", "features": []},
        REPORT_SHARD: reports.shard(config),
    }
    for state_id in sorted(config.states):
        state_markets = sorted(markets[state_id].items())
        shards[f"markets/{state_id}.json"] = {
            "markets": [
                _public_market(market, config.serving_crops(
                    state_id, market_id, reported.get(tuple(market["sourceTuple"]), set())
                ))
                for market_id, market in state_markets
            ],
        }
    for district_id, district in config.districts.items():
        route_markets = [market for local in (district_id, *district["neighbourIds"])
                         for market in markets_by_district[local]]
        shards[f"routes/{district_id}.json"] = {
            "districtId": district_id, "anchor": district["anchor"],
            "anchorReason": district.get("anchorReason"),
            "routes": [
                district_route(district, market)
                for market in sorted(route_markets, key=lambda m: m["id"])
            ],
        }
        state_id = district["stateId"]
        local_ids = {market["id"] for market in route_markets}
        shards[f"comparison/{district_id}/markets.json"] = {
            "districtId": district_id,
            "markets": [market for market in shards[f"markets/{state_id}.json"]["markets"]
                        if market["id"] in local_ids],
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
    for district_id, district in config.districts.items():
        local_ids = {market["id"] for market in shards[f"comparison/{district_id}/markets.json"]["markets"]}
        for state_id, crop_id in sorted(config.pairs):
            if state_id == district["stateId"]:
                shard = shards[f"quotes/{state_id}/{crop_id}.json"]
                shards[f"comparison/{district_id}/quotes/{crop_id}.json"] = {
                    **shard, "districtId": district_id,
                    "quotes": [quote for quote in shard["quotes"] if quote["marketId"] in local_ids],
                }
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
    return {field: manifest[field] for field in ("releaseId", "arrivalDate", "fetchedAt", "captureKind")
            if field in manifest}


def _attempt_health(attempted_at: datetime, target: date, status: str, reason: str | None,
                    expected: int | None, received: int, updated: str | None, config: Coverage) -> dict:
    return {
        "schemaVersion": 1, "attemptedAt": timestamp(attempted_at), "targetDate": target.isoformat(),
        "status": status, "reason": reason, "expectedRows": expected, "receivedRows": received,
        "sourceUpdatedAt": updated, "nextAttemptAt": config.next_attempt(attempted_at),
    }


def _read_optional(path: Path) -> dict | None:
    try:
        return read_json(path)
    except FileNotFoundError:
        return None


def _load_crop_reports(site: Path, manifest: dict | None, day: date) -> MarketCropReports:
    if manifest is not None and parse_iso_date(manifest["arrivalDate"]) <= day:
        previous = _read_optional(site / manifest["basePath"] / REPORT_SHARD)
        if previous is not None:
            if (previous["schemaVersion"] != 1 or previous["releaseId"] != manifest["releaseId"]
                    or previous["throughDate"] != manifest["arrivalDate"]):
                raise ValueError("Market crop reports and manifest disagree")
            return MarketCropReports(day, previous["reports"])
    return MarketCropReports(day)


def _attempt_order(health: dict) -> tuple[date, datetime]:
    return parse_iso_date(health["targetDate"]), parse_timestamp(health["attemptedAt"])


def _attempt_gaps(missing_dates: list[str], arrival: str, target: date) -> list[str]:
    if target <= parse_iso_date(arrival):
        return missing_dates
    return [day for day in _history_days(target) if day > arrival or day in missing_dates]


def _resolve_health(site: Path, manifest: dict | None) -> dict | None:
    health = _read_optional(site / "data/v1/health.json")
    last = health["lastComplete"] if health else None
    if manifest is None:
        return health if last is None else None
    if last and last["releaseId"] == manifest["releaseId"]:
        return health
    complete = read_json(site / manifest["basePath"] / "health.json")
    return _preserve_newer_attempt(complete, health)


def _preserve_newer_attempt(health: dict, previous: dict | None) -> dict:
    if previous is None or _attempt_order(previous) <= _attempt_order(health):
        return health
    target = parse_iso_date(previous["targetDate"])
    return {
        **health,
        **{field: previous[field] for field in (
            "attemptedAt", "targetDate", "status", "reason", "expectedRows",
            "receivedRows", "sourceUpdatedAt", "nextAttemptAt",
        )},
        "missingDates": _attempt_gaps(health["missingDates"], health["lastComplete"]["arrivalDate"], target),
    }


def read_health(site: Path) -> dict | None:
    """Resolve public attempt health against the active manifest."""
    return _resolve_health(site, _read_optional(site / "data/v1/latest.json"))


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
    receipts = archive.receipts(CROP_REPORT_WINDOW_DAYS)
    day = max(receipts)
    active = {
        capture_day: max(captures, key=lambda r: (r.fetched_at, digest(r.metadata)))
        for capture_day, captures in receipts.items()
    }
    current = active[day]
    stable = site / "data/v1"
    latest_path = stable / "latest.json"
    prior_manifest = _read_optional(latest_path)
    reports = _load_crop_reports(site, prior_manifest, day)
    shards, screened, coverage = _shards(active, receipts, config, reports)
    metadata = current.metadata
    days = _history_days(day)
    provenance = {
        "arrivalDate": metadata["arrivalDate"], "fetchedAt": metadata["fetchedAt"],
        "sourceUpdatedAt": metadata["sourceUpdatedAt"], "configRevision": config.revision,
        "captureSha256": metadata["recordsSha256"],
    }
    if "captureKind" in metadata:
        provenance["captureKind"] = metadata["captureKind"]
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
    health = _preserve_newer_attempt(health, _resolve_health(site, prior_manifest))
    write_json(latest_path, manifest)
    # After the pointer commits, the release's own health is available if this write is interrupted.
    try:
        write_json(stable / "health.json", health)
    except OSError:
        if prior_manifest is None:
            latest_path.unlink()
        else:
            write_json(latest_path, prior_manifest)
        raise
    return manifest


def record_failure(site: Path, config: Coverage, attempted_at: datetime,
                   target: date, error: CaptureError) -> None:
    stable = site / "data/v1"
    report = {
        "lastComplete": None, "quality": None, "coverage": [],
        "qualityReleaseId": None, "coverageReleaseId": None, "missingDates": _history_days(target),
    }
    manifest = _read_optional(stable / "latest.json")
    previous = _resolve_health(site, manifest)
    if previous and _attempt_order(previous) > (target, attempted_at):
        return
    if manifest is not None:
        complete = read_json(site / manifest["basePath"] / "health.json")
        report = {field: complete[field] for field in report}
        report["missingDates"] = _attempt_gaps(complete["missingDates"], manifest["arrivalDate"], target)
    health = {
        **_attempt_health(attempted_at, target, error.status, str(error), error.expected,
                          error.received, timestamp(error.updated) if error.updated else None, config),
        **report,
    }
    write_json(stable / "health.json", health)
