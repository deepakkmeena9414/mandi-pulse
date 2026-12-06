"""Assemble and atomically promote immutable v1 releases."""

import os
import tempfile
from collections import defaultdict
from datetime import date, datetime, timedelta
from itertools import combinations
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from .archive import Receipt, write_json
from .codec import ROOT, digest, encode, parse_iso_date, parse_timestamp, read_json, timestamp
from .collect import CaptureError
from .coverage import Coverage
from .geography import district_route
from .observations import (CARRY_FORWARD_DAYS, OBSERVATIONS_SHARD, Observations, load_observations,
                           observations_shard, select_daily_capture)
from .reporting import CROP_REPORT_WINDOW_DAYS, MarketCropReports
from .screen import MarketCrop, Quote

if TYPE_CHECKING:
    from .coverage import Registry
    from .observations import MergedWindow
    from .v2.comparison import AttemptHealth, PublishedV2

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


def _shards(day: date, observations: dict[date, Observations], older_dates: dict[MarketCrop, date], config: Coverage,
            reports: MarketCropReports) -> tuple[dict, list[dict], int]:
    arrival = day.isoformat()
    markets = defaultdict(dict)
    for source, market in config.markets.items():
        markets[config.states_by_label[source[0]]["id"]][market["id"]] = market
    current = defaultdict(list)
    latest = defaultdict(dict)
    history = defaultdict(lambda: defaultdict(dict))
    for quote_day, observation in sorted(observations.items()):
        for quote in observation.quotes:
            pair = config.pair(quote.market[0], quote.commodity)
            if pair is None:
                continue
            state_id, crop_id = pair
            market = config.market(quote.market, state_id)
            market_id = market["id"]
            markets[state_id][market_id] = market
            if quote_day == day:
                current[pair].append(quote)
            latest[pair][market_id, quote.variety, quote.grade] = quote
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
        OBSERVATIONS_SHARD: observations_shard(observations, older_dates, day),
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
    carried = 0
    latest_market_dates = defaultdict(dict)
    for (source, commodity), last in older_dates.items():
        pair = config.pair(source[0], commodity)
        if pair is not None:
            latest_market_dates[pair][config.market(source, pair[0])["id"]] = last
    for state_id, crop_id in sorted(config.pairs):
        pair = state_id, crop_id
        rows = []
        carried_rows = []
        for (market_id, _, _), quote in sorted(latest[pair].items()):
            quote_day = quote.arrival_date
            previous_date = latest_market_dates[pair].get(market_id, date.min)
            latest_market_dates[pair][market_id] = max(previous_date, quote_day)
            if (day - quote_day).days > CARRY_FORWARD_DAYS:
                continue
            row = quote.public(market_id)
            if quote_day < day:
                row.update(arrivalDate=quote_day.isoformat(), carriedForward=True,
                           fetchedAt=observations[quote_day].fetched_at)
                carried_rows.append(row)
            else:
                rows.append(row)
        carried += len(carried_rows)
        shards[f"quotes/{state_id}/{crop_id}.json"] = {
            "stateId": state_id, "cropId": crop_id, "arrivalDate": arrival, "quotes": rows,
            **({"carriedQuotes": carried_rows} if carried_rows else {}),
        }
        coverage.append(_coverage_row(pair, current[pair], config))
    _district_availability(shards, config, latest_market_dates)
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
    return shards, coverage, carried


def _district_availability(shards: dict, config: Coverage, latest_market_dates: dict) -> None:
    counts = {}
    quoted_counts = {}
    for district_id, district in config.districts.items():
        comparison = f"comparison/{district_id}"
        markets = shards[f"{comparison}/markets.json"]["markets"]
        local_ids = {market["id"] for market in markets}
        routed_ids = {route["marketId"] for route in shards[f"routes/{district_id}.json"]["routes"]
                      if route["oneWayKm"] is not None}
        available = []
        for state_id, crop_id in sorted(config.pairs):
            if state_id != district["stateId"]:
                continue
            shard = shards[f"quotes/{state_id}/{crop_id}.json"]
            rows = [quote for quote in shard["quotes"] if quote["marketId"] in local_ids]
            carried_rows = [quote for quote in shard.get("carriedQuotes", []) if quote["marketId"] in local_ids]
            local_quotes = rows + carried_rows
            eligible = {market["id"] for market in markets if market["channel"] == "wholesale"
                        and crop_id in market["cropIds"]}
            rankable = eligible & routed_ids
            groups = defaultdict(int)
            for quote in local_quotes:
                if quote["marketId"] in rankable:
                    groups[quote["variety"], quote["grade"]] += 1
            count = max(groups.values(), default=0)
            if count:
                counts[district_id, crop_id] = count
            quoted = {quote["marketId"] for quote in local_quotes if quote["marketId"] in eligible}
            if quoted:
                available.append(crop_id)
                quoted_counts[district_id, crop_id] = len(quoted)
            dates = latest_market_dates[state_id, crop_id]
            last = max((dates[market["id"]] for market in markets
                        if market["channel"] == "wholesale" and market["id"] in dates), default=None)
            shards[f"{comparison}/quotes/{crop_id}.json"] = {
                "stateId": state_id, "cropId": crop_id, "arrivalDate": shard["arrivalDate"],
                "districtId": district_id, "quotes": rows,
                **({"carriedQuotes": carried_rows} if carried_rows else {}),
                "availableCropIds": available, "lastQuoteDate": last.isoformat() if last else None,
            }
    defaults = config.defaults.copy()
    preferred = defaults.get("districtId"), defaults.get("cropId")
    candidates = counts or quoted_counts
    if candidates:
        district_id, crop_id = preferred if preferred in candidates else min(
            candidates, key=lambda pair: (pair[0] != preferred[0], -candidates[pair], pair),
        )
        defaults.update(districtId=district_id, cropId=crop_id, rankableMandis=counts.get((district_id, crop_id), 0))
    shards["catalogue.json"]["defaults"] = defaults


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
    return _with_attempt(health, previous)


def _with_attempt(health: dict, previous: dict) -> dict:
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


class PublicationInputs(Protocol):
    def receipts(self, window_days: int) -> dict[date, list[Receipt]]: ...


def publish(archive: PublicationInputs, site: Path, config: Coverage, attempted_at: datetime,
            receipt: Receipt, *, final_dates: frozenset[date] | None = None,
            preserve_attempt: bool = False) -> dict:
    """Rebuild v1, allowing slot callers to apply already-admitted finals and preserve live health."""
    receipts = archive.receipts(CROP_REPORT_WINDOW_DAYS)
    archived_day = max(receipts)
    stable = site / "data/v1"
    latest_path = stable / "latest.json"
    prior_manifest = _read_optional(latest_path)
    prior_health = _resolve_health(site, prior_manifest)
    prior_day = parse_iso_date(prior_manifest["arrivalDate"]) if prior_manifest else archived_day
    day = max(archived_day, prior_day)
    observations, older_dates = load_observations(site, prior_manifest, day, CROP_REPORT_WINDOW_DAYS, config)
    reports = _load_crop_reports(site, prior_manifest, day)
    if final_dates:
        replaced_dates = {capture_day for capture_day in final_dates.intersection(receipts)
                          if (day - capture_day).days < CROP_REPORT_WINDOW_DAYS}
        # Preserve the uncorrected dates proven by the prior spans. The replay below adds
        # reports from the replacement finals and any other dates with available receipts.
        for key, (first, last) in list(reports.spans.items()):
            remaining = {first, last} - replaced_dates
            if remaining:
                reports.spans[key] = min(remaining), max(remaining)
            else:
                del reports.spans[key]
    active_day_quality = {}
    active = {}
    retained_days = set()
    for capture_day, captures in receipts.items():
        if (day - capture_day).days >= CROP_REPORT_WINDOW_DAYS:
            continue
        candidates = {}
        for capture in captures:
            revision = capture.screened(config)
            capture_id = digest(capture.metadata)
            if capture_day == day:
                active_day_quality[capture_id] = revision.quality
            candidates[capture_id] = Observations.from_receipt(capture, [
                quote for quote in revision.quotes if config.pair(quote.market[0], quote.commodity) is not None
            ])
            reports.add(capture_day, revision.crop_reports)
        selected = select_daily_capture(captures, candidates)
        active[capture_day] = selected
        candidate = candidates[digest(selected.metadata)]
        restored = observations.get(capture_day)
        if restored and capture_day not in (final_dates or ()) and restored.keeps_priority_over(candidate):
            retained_days.add(capture_day)
        else:
            observations[capture_day] = candidate
            if (restored and prior_health and prior_health["status"] == "ok"
                    and prior_health["targetDate"] == capture_day.isoformat()
                    and prior_health["receivedRows"] == restored.total
                    and selected.fetched_at < parse_timestamp(restored.fetched_at)
                    and restored.is_thinner_than(candidate)):
                prior_health = {**prior_health, "reason": "same_day_thinner_capture"}

    attempt = receipt.metadata
    selected = active.get(receipt.day)
    retained = receipt.day in retained_days or (selected is not None and receipt.fetched_at > selected.fetched_at
                                                and receipt.metadata.get("captureKind") != "seed")
    attempt_health = _attempt_health(
        attempted_at, receipt.day, "ok", "same_day_thinner_capture" if retained else None,
        attempt["total"], attempt["total"], attempt["sourceUpdatedAt"], config,
    )
    if prior_manifest and (day not in observations or
                           (receipt.day == day and day in retained_days and final_dates is None)):
        # Keep the pointer for a retained current-day attempt or a legacy restore without active observations.
        assert prior_health is not None
        health = prior_health if preserve_attempt else _preserve_newer_attempt(
            {**prior_health, **attempt_health}, prior_health
        )
        write_json(stable / "health.json", health)
        return prior_manifest

    shards, coverage, carried = _shards(day, observations, older_dates, config, reports)
    days = _history_days(day)
    current = None if day in retained_days else active.get(day)
    if current is None:
        # Rebuild history beneath the restored active capture and its original quality counters.
        assert prior_manifest is not None
        previous_complete = read_json(site / prior_manifest["basePath"] / "health.json")
        provenance = {field: prior_manifest[field] for field in (
            "arrivalDate", "fetchedAt", "sourceUpdatedAt", "captureSha256", "captureKind",
        ) if field in prior_manifest}
        quality = previous_complete["quality"]
    else:
        metadata = current.metadata
        provenance = {
            "arrivalDate": metadata["arrivalDate"], "fetchedAt": metadata["fetchedAt"],
            "sourceUpdatedAt": metadata["sourceUpdatedAt"], "captureSha256": metadata["recordsSha256"],
            **({"captureKind": metadata["captureKind"]} if "captureKind" in metadata else {}),
        }
        quality = active_day_quality[digest(metadata)]
    provenance["configRevision"] = config.revision
    missing_dates = sorted(set(days) - {d.isoformat() for d in observations})
    total = observations[day].total
    complete_health = {
        **_attempt_health(parse_timestamp(provenance["fetchedAt"]), day, "ok", None, total, total,
                          provenance["sourceUpdatedAt"], config),
        "quality": quality, "coverage": coverage, "missingDates": missing_dates,
    }
    # Hash the payload before adding its release ID so every reference can be verified consistently.
    release_id = digest([1, provenance, complete_health, shards])
    base_path = f"data/v1/r/{release_id}/"
    manifest = {
        "schemaVersion": 1, "releaseId": release_id, **provenance,
        "basePath": base_path, "cataloguePath": base_path + "catalogue.json",
    }
    report = {
        "lastComplete": _last_complete(manifest), "quality": quality, "coverage": coverage,
        "qualityReleaseId": release_id, "coverageReleaseId": release_id, "missingDates": missing_dates,
        "carriedForwardQuotes": carried,
    }
    shards["health.json"] = {
        **complete_health, **report,
    }
    shards["manifest.json"] = manifest
    _install_release(site / base_path, release_id, shards)

    health = {**attempt_health, **report}
    if preserve_attempt and prior_health is not None:
        health = _with_attempt(health, prior_health)
    else:
        health = _preserve_newer_attempt(health, prior_health)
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
                   target: date, error: CaptureError, *, record_historical_attempt: bool = False) -> None:
    stable = site / "data/v1"
    report = {
        "lastComplete": None, "quality": None, "coverage": [],
        "qualityReleaseId": None, "coverageReleaseId": None, "missingDates": _history_days(target),
    }
    manifest = _read_optional(stable / "latest.json")
    previous = _resolve_health(site, manifest)
    if previous and not record_historical_attempt and _attempt_order(previous) > (target, attempted_at):
        return
    if manifest is not None:
        complete = read_json(site / manifest["basePath"] / "health.json")
        report = {field: complete[field] for field in report}
        if "carriedForwardQuotes" in complete:
            report["carriedForwardQuotes"] = complete["carriedForwardQuotes"]
        report["missingDates"] = _attempt_gaps(complete["missingDates"], manifest["arrivalDate"], target)
        if (record_historical_attempt and previous
                and any(day > target.isoformat() for day in previous["missingDates"])):
            # Keep the newer gap window when recording a failed historical dispatch.
            report["missingDates"] = previous["missingDates"]
    health = {
        **_attempt_health(attempted_at, target, error.status, str(error), error.expected,
                          error.received, timestamp(error.updated) if error.updated else None, config),
        **report,
    }
    write_json(stable / "health.json", health)


def publish_v2(window: "MergedWindow", stage: Path, registry: "Registry", *,
               health: "AttemptHealth", root: Path = ROOT) -> "PublishedV2":
    """Write a validated site-shaped shadow release for MP-44's staging step."""
    from .v2.comparison import write_bundle
    from .v2.projection import PublishingConfig

    target = stage.resolve()
    if any(parent == "data" and child in ("v1", "v2") for parent, child in zip(target.parts, target.parts[1:])) or any(
            target.is_relative_to(root.resolve() / "web" / directory) for directory in ("public", "dist")):
        raise ValueError("Use a staging directory outside published data paths")
    return write_bundle(window, stage, registry, PublishingConfig.load(root, registry), health)
