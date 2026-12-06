"""Pilot observation shards and the independent, receipt-based shadow replay."""

from collections import Counter, defaultdict
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from typing import NamedTuple

from .archive import Archive, Receipt
from .codec import IST, decode, digest, encode, parse_iso_date, parse_timestamp, read_json
from .collect import SOURCES, SourceId
from .coverage import Coverage, Registry
from .reporting import CROP_REPORT_WINDOW_DAYS
from .screen import Disposition, MarketCrop, Prices, Quote, ReceiptScreen, SourceLot, screen_receipt

OBSERVATIONS_SHARD = "quote-observations.json"
CARRY_FORWARD_DAYS = 7


@dataclass(frozen=True)
class Observations:
    fetched_at: str
    total: int
    quotes: list[Quote]
    seed: bool = False

    @classmethod
    def from_receipt(cls, receipt: Receipt, quotes: list[Quote]) -> "Observations":
        return cls(receipt.metadata["fetchedAt"], receipt.metadata["total"], quotes,
                   receipt.metadata.get("captureKind") == "seed")

    def is_thinner_than(self, other: "Observations") -> bool:
        return self.total < other.total and len(self.quotes) < len(other.quotes)

    def supersedes_earlier(self, earlier: "Observations") -> bool:
        if earlier.seed:
            return True
        return not self.seed and not self.is_thinner_than(earlier)

    def keeps_priority_over(self, candidate: "Observations") -> bool:
        """Apply the same promotion rule when the original receipt is absent."""
        if parse_timestamp(self.fetched_at) > parse_timestamp(candidate.fetched_at):
            return self.supersedes_earlier(candidate)
        return not candidate.supersedes_earlier(self)


def select_daily_capture(captures: list[Receipt], observations: dict[str, Observations]) -> Receipt:
    ordered = sorted(captures, key=lambda receipt: (
        receipt.metadata.get("captureKind") != "seed", receipt.fetched_at, digest(receipt.metadata),
    ))
    selected = ordered[0]
    for receipt in ordered[1:]:
        candidate = observations[digest(receipt.metadata)]
        previous = observations[digest(selected.metadata)]
        if candidate.supersedes_earlier(previous):
            selected = receipt
    return selected


def load_observations(
    site: Path, manifest: dict | None, through: date, days: int, config: Coverage,
) -> tuple[dict[date, Observations], dict[MarketCrop, date]]:
    if manifest is None:
        return {}, {}
    path = site / manifest["basePath"] / OBSERVATIONS_SHARD
    try:
        previous = read_json(path)
    except FileNotFoundError:
        return {}, {}
    if (previous["schemaVersion"] != 1 or previous["releaseId"] != manifest["releaseId"]
            or previous["throughDate"] != manifest["arrivalDate"]):
        raise ValueError("Quote observations and manifest disagree")
    original_day = parse_iso_date(manifest["arrivalDate"])
    earliest = through - timedelta(days=days - 1)
    older_dates = {(tuple(source), commodity): parse_iso_date(day)
                   for source, commodity, day in previous.get("olderLastQuotes", [])
                   if config.pair(source[0], commodity) is not None}
    result = {}
    for day_text, item in previous["days"].items():
        day = parse_iso_date(day_text)
        if day > original_day:
            raise ValueError("Quote observation is newer than its manifest")
        covered = [row for row in item["quotes"] if config.pair(row[0][0], row[1]) is not None]
        if day < earliest:
            for source, commodity, _, _, _ in covered:
                key = tuple(source), commodity
                older_dates[key] = max(older_dates.get(key, date.min), day)
        else:
            parse_timestamp(item["fetchedAt"])
            result[day] = Observations(item["fetchedAt"], item["total"], [
                Quote(tuple(source), commodity, variety, grade, day, tuple(prices))
                for source, commodity, variety, grade, prices in covered
            ], item.get("captureKind") == "seed")
    return result, older_dates


def observations_shard(observations: dict[date, Observations], older_dates: dict[MarketCrop, date], through: date) -> dict:
    return {
        "throughDate": through.isoformat(),
        "days": {day.isoformat(): {
            "fetchedAt": item.fetched_at, "total": item.total,
            "quotes": [[q.market, q.commodity, q.variety, q.grade, q.prices] for q in item.quotes],
            **({"captureKind": "seed"} if item.seed else {}),
        } for day, item in observations.items()},
        **({"olderLastQuotes": [[source, commodity, day.isoformat()]
                                for (source, commodity), day in sorted(older_dates.items())]} if older_dates else {}),
    }


# Bump for changes to screening, priority, identity, counts or window semantics.
MERGE_REVISION = "mp36.1"
CHECKPOINT_VERSION = 2
Lot = tuple[tuple[str, ...], str, str, str]  # (reviewed ID,) or exact source market, then exact lot
MergedMarketCrop = tuple[tuple[str, ...], str]


class Reference(NamedTuple):
    receipt: str
    key: SourceLot


@dataclass
class ScreenedReceipt:
    receipt: Receipt
    screen: ReceiptScreen


@dataclass(frozen=True)
class Decision:
    lot: Lot
    source: str
    winner: Reference
    quote_date: date
    fetched_at: str
    prices: Prices | None
    reasons: tuple[str, ...]
    applicable: tuple[Reference, ...]
    superseded: tuple[Reference, ...]
    daily_only: bool

    def record(self) -> dict:
        return {
            "lot": self.lot, "source": self.source, "winner": self.winner,
            "quoteDate": str(self.quote_date), "fetchedAt": self.fetched_at,
            "disposition": "blocked" if self.reasons else "accepted", "prices": self.prices,
            "reasons": self.reasons, "applicable": self.applicable,
            "superseded": self.superseded, "dailyOnly": self.daily_only,
        }


@dataclass
class MergedDay:
    day: date
    config_revision: str
    status: str | None  # None means no selectable receipt, including a historical pre-refresh alone.
    historical: str | None
    finalized_at: str | None
    lots: dict[Lot, Decision]
    receipts: dict[str, ScreenedReceipt]
    roles: dict[str, str]
    withdrawn: dict[SourceLot, tuple[Reference, ...]]
    # Feed and exact market survive resolution for registry/unit review and crop overrides.
    reports: set[tuple[str, tuple[str, str, str], str, tuple[str, ...]]]
    counts: dict

    def record(self) -> dict:
        return {
            "algorithmRevision": MERGE_REVISION, "configRevision": self.config_revision,
            "quoteDate": str(self.day), "dayStatus": self.status, "finalizedAt": self.finalized_at,
            "historicalReceipt": self.historical, "counts": self.counts,
            "receipts": {ref: {
                "role": self.roles[ref], "metadata": part.receipt.metadata, "counts": part.screen.counts,
                "incomplete": _pack_dispositions(part.screen.incomplete),
            } for ref, part in self.receipts.items()},
            "withdrawn": [[key, self.withdrawn[key]] for key in sorted(self.withdrawn)],
            "reports": sorted(self.reports),
            "lots": [self.lots[lot].record() for lot in sorted(self.lots)],
        }


def _read_screens(archive: Archive, day: date, needed: set[str] | None = None) -> dict[str, ScreenedReceipt]:
    return {
        receipt.receipt_sha256: ScreenedReceipt(receipt, screen_receipt(rows, day, adapt=SOURCES[receipt.source].adapt))
        for receipt, rows in archive.iter_complete_receipts(day, receipt_ids=needed)
    }


def _source(receipt: Receipt) -> str:
    return "seed" if receipt.is_seed else receipt.source


def _roles(parts: dict[str, ScreenedReceipt], ordered: list[str], day: date, execution_day: date):
    live = any(not item.receipt.is_seed for item in parts.values())
    final = None
    roles = {}
    for ref in ordered:
        receipt = parts[ref].receipt
        role = "applicable"
        if receipt.is_seed:
            if live:
                role = "inactive_seed"
        elif receipt.source == "historical":
            updated, captured, _ = receipt.version_order
            if (day == execution_day or updated.astimezone(IST).date() <= day
                    or captured.astimezone(IST).date() <= day):
                role = "awaiting_refresh"
            elif final is None:
                final = ref
            else:
                role = "replaced_historical"
        roles[ref] = role
    return final, roles


def _resolve_lot(day: date, lot: Lot, links: list[Reference], parts: dict[str, ScreenedReceipt],
                 superseded: dict[SourceLot, list[Reference]], final: str | None) -> Decision:
    """Links are the selected spellings, in stable source and version order."""
    entries = [parts[link.receipt].screen.lots[link.key] for link in links]
    reasons = {reason for entry in entries for reason in entry.reasons}
    winner = links[0]
    if reasons:
        winner = next(link for link, entry in zip(links, entries) if entry.reasons)
    elif any(entry.prices != entries[0].prices for entry in entries):
        reasons.add("conflicting_market_alias")
    receipt = parts[winner.receipt].receipt
    return Decision(
        lot, _source(receipt), winner, day, receipt.metadata["fetchedAt"],
        None if reasons else entries[0].prices, tuple(sorted(reasons)), tuple(links),
        tuple(r for link in links for r in superseded.get(link.key, ())),
        daily_only=bool(final and not reasons and receipt.source == "daily"),
    )


def _distinct_counts(totals, seen, displaced, selected):
    totals["distinctKeys"] = len(seen)
    totals["supersededKeys"] = len(displaced)
    totals["supersededOnlyKeys"] = len(displaced - selected)
    totals["inactiveOnlyKeys"] = len(seen - displaced - selected)


def _merge(day: date, parts: dict[str, ScreenedReceipt], registry: Registry,
           execution_day: date) -> MergedDay:
    if day > execution_day:
        raise ValueError("Arrival date is after the IST execution day")
    # One priority order for source selection and for primary attribution of equal aliases.
    ordered = sorted(parts, key=lambda ref: parts[ref].receipt.version_order, reverse=True)
    ordered.sort(key=lambda ref: {"historical": 0, "daily": 1, "seed": 2}[_source(parts[ref].receipt)])
    final, roles = _roles(parts, ordered, day, execution_day)

    @lru_cache(maxsize=None)
    def market(feed, source):
        resolved = registry.resolve_market(source, feed=feed, on=day)
        return (resolved.entity_id,) if resolved.entity_id is not None else source

    selected = {}
    superseded = defaultdict(list)
    reports = set()
    counts = {source: Counter() for source in ("historical", "daily", "seed")}
    seen = defaultdict(set)
    displaced = defaultdict(set)
    for ref in ordered:
        part = parts[ref]
        feed = part.receipt.source
        source = _source(part.receipt)
        counts[source].update(part.screen.counts)
        seen[source].update(part.screen.lots)
        counts[source]["keyEntries"] += len(part.screen.lots)
        role = roles[ref]
        if role == "applicable":
            for place, crop in part.screen.reports:
                reports.add((feed, place, crop, market(feed, place)))
        if role in ("inactive_seed", "awaiting_refresh"):
            counts[source]["inactiveEntries"] += len(part.screen.lots)
            continue
        for key in part.screen.lots:
            link = Reference(ref, key)
            if role == "replaced_historical" or key in selected:
                superseded[key].append(link)
                displaced[source].add(key)
                counts[source]["supersededEntries"] += 1
            else:
                selected[key] = link

    groups = defaultdict(list)
    for key, link in selected.items():
        feed = parts[link.receipt].receipt.source
        lot = (market(feed, key[:3]), *key[3:])
        groups[lot].append(link)

    decisions = {}
    priority = {ref: i for i, ref in enumerate(ordered)}
    chosen = defaultdict(set)
    for lot in sorted(groups):
        links = sorted(groups[lot], key=lambda link: (priority[link.receipt], link.key))
        decision = _resolve_lot(day, lot, links, parts, superseded, final)
        decisions[lot] = decision
        for link in links:
            part = parts[link.receipt]
            chosen[_source(part.receipt)].add(link.key)
            entry = part.screen.lots[link.key]
            source_counts = counts[_source(part.receipt)]
            source_counts["acceptedKeys" if decision.prices is not None else "blockedKeys"] += 1
            if decision.reasons:
                source_counts["blockedRows"] += entry.rows
            if "conflicting_business_key" in decision.reasons or "conflicting_market_alias" in decision.reasons:
                source_counts["blockedConflictKeys"] += 1
                source_counts["blockedConflictRows"] += entry.rows
            if decision.daily_only:
                source_counts["dailyOnlyKeys"] += 1

    fields = (
        "rawRows", "acceptedRows", "exactCopies", "equivalentRows", "quarantinedRows", "invalidPriceRows",
        "receiptConflictKeys", "incompleteRows", "keyEntries", "distinctKeys", "acceptedKeys", "blockedKeys",
        "blockedRows", "blockedConflictKeys", "blockedConflictRows", "dailyOnlyKeys", "supersededKeys",
        "supersededEntries", "inactiveEntries", "supersededOnlyKeys", "inactiveOnlyKeys",
    )
    for source, totals in counts.items():
        _distinct_counts(totals, seen[source], displaced[source], chosen[source])
    aggregate = sum(counts.values(), Counter())
    _distinct_counts(aggregate, set().union(*seen.values()), superseded.keys(), selected.keys())
    aggregate["canonicalLots"] = len(decisions)
    aggregate["acceptedLots"] = sum(d.prices is not None for d in decisions.values())
    aggregate["blockedLots"] = len(decisions) - aggregate["acceptedLots"]
    quality = {k: aggregate[k] for k in [*fields, "canonicalLots", "acceptedLots", "blockedLots"]}
    quality["bySource"] = {s: {k: c[k] for k in fields} for s, c in counts.items()}
    status = "final" if final else "so_far" if "applicable" in roles.values() else None
    withdrawn = {key: tuple(links) for key, links in superseded.items() if key not in selected}
    return MergedDay(day, registry.revision, status, final, parts[final].receipt.metadata["fetchedAt"] if final else None,
                     decisions, parts, roles, withdrawn, reports, quality)


def merge_day(archive: Archive, day: date, registry: Registry, *, execution_day: date,
              receipt_ids: Collection[str] | None = None) -> MergedDay:
    """Inspect all verified receipts, or exactly the IDs admitted by the promotion journal."""
    needed = None if receipt_ids is None else set(receipt_ids)
    return _merge(day, _read_screens(archive, day, needed), registry, execution_day)


def _pack_dispositions(groups):
    # Positional rows avoid repeating labels and counter names for every lot.
    return [[key, item.prices, sorted(item.reasons), item.rows, item.copies, item.equivalents,
             item.invalid_prices, sorted(item.commodity_codes)]
            for key, item in sorted(groups.items(), key=lambda pair: tuple(
                (v is not None, v) for v in pair[0]))]


def _unpack_dispositions(rows):
    return {tuple(key): Disposition(None if prices is None else tuple(prices), set(reasons),
                                    count, copies, equivalents, invalid, set(codes))
            for key, prices, reasons, count, copies, equivalents, invalid, codes in rows}


def _pack_receipt(part: ScreenedReceipt) -> dict:
    screen = part.screen
    keyed_reports = {(key[:3], key[3]) for key in screen.lots}
    return {"metadata": part.receipt.metadata, "lots": _pack_dispositions(screen.lots),
            "incomplete": _pack_dispositions(screen.incomplete), "counts": screen.counts,
            "additionalReports": sorted(screen.reports - keyed_reports)}


def _unpack_receipt(archive, day, ref, item):
    receipt = Receipt(archive.path / str(day), item["metadata"])
    if receipt.receipt_sha256 != ref:
        raise ValueError("Checkpoint receipt checksum mismatch")
    lots = _unpack_dispositions(item["lots"])
    reports = {(key[:3], key[3]) for key in lots}
    reports.update((tuple(market), crop) for market, crop in item["additionalReports"])
    screen = ReceiptScreen(lots, _unpack_dispositions(item["incomplete"]), reports, item["counts"])
    if sum(group.rows for rows in (screen.lots, screen.incomplete) for group in rows.values()) != receipt.total:
        raise ValueError("Incomplete checkpoint dispositions")
    return ScreenedReceipt(receipt, screen)


@dataclass(frozen=True)
class CurrentQuote:
    through_date: date
    observation: Decision

    @property
    def carried(self) -> bool:
        return self.through_date != self.observation.quote_date


class OlderProvenance(NamedTuple):
    feed: SourceId
    source: str
    source_market: tuple[str, str, str]
    commodity_codes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class OlderObservation:
    market_crop: MergedMarketCrop
    quote_date: date
    provenance: OlderProvenance


@dataclass
class MergedWindow:
    through: date
    days: dict[date, MergedDay]
    _older_quotes: dict[tuple[MergedMarketCrop, OlderProvenance], date]
    older_inventory: dict[str, list[str]]
    config_revision: str

    def history(self, eligible: Callable[[Decision], bool] | None = None) -> dict[Lot, dict[date, Decision]]:
        """Sparse actual observations. A missing date has a null price in the expanded series."""
        series = defaultdict(dict)
        for day, merged in self.days.items():
            for lot, decision in merged.lots.items():
                if decision.prices is not None and (eligible is None or eligible(decision)):
                    series[lot][day] = decision
        return dict(series)

    def current(self, eligible: Callable[[Decision], bool] | None = None) -> dict[Lot, CurrentQuote]:
        """Most recent eligible actual observation per exact lot, through age seven inclusive."""
        current = {}
        for day in sorted(self.days):
            if (self.through - day).days <= CARRY_FORWARD_DAYS:
                for lot, decision in self.days[day].lots.items():
                    if decision.prices is not None and (eligible is None or eligible(decision)):
                        current[lot] = CurrentQuote(self.through, decision)
        return current

    def older_last_quotes(
        self, eligible: Callable[[OlderObservation], bool] | None = None,
    ) -> dict[MergedMarketCrop, date]:
        """Newest eligible older date per market and exact crop label.

        The predicate can read market_crop, quote_date and provenance (winning feed,
        source, exact source market labels and supplied commodity codes). Without a
        predicate, any accepted price qualifies. Only the newest date per provenance
        is retained. If a dated policy rejects it but would admit an earlier date of
        that same provenance, replay returns no older date for that provenance.
        """
        latest = {}
        for (market_crop, provenance), day in self._older_quotes.items():
            if eligible is None or eligible(OlderObservation(market_crop, day, provenance)):
                latest[market_crop] = max(latest.get(market_crop, date.min), day)
        return latest

    def pilot_serving_crops(self, coverage: Coverage) -> dict[str, list[str]]:
        """Apply the pilot's exact pins and exclusions to reports, including unquoted markets."""
        reported = defaultdict(set)
        markets = {m["id"]: coverage.states_by_label[place[0]]["id"] for place, m in coverage.markets.items()}
        for merged in self.days.values():
            for _, place, crop, canonical in merged.reports:
                pair = coverage.pair(place[0], crop)
                if pair is not None:
                    state_id, crop_id = pair
                    market_id = canonical[0] if len(canonical) == 1 else coverage.market(place, state_id)["id"]
                    markets[market_id] = state_id
                    reported[market_id].add(crop_id)
        return {mid: coverage.serving_crops(state, mid, reported[mid]) for mid, state in markets.items()}

    def checkpoint(self) -> bytes:
        """Canonical private Release asset. The Release index pins SHA-256 of these bytes."""
        return encode({
            "schemaVersion": CHECKPOINT_VERSION, "algorithmRevision": MERGE_REVISION,
            "configRevision": self.config_revision, "throughDate": str(self.through),
            "olderInventory": self.older_inventory,
            "olderLastQuotes": [[market, crop, provenance, str(day)]
                                for ((market, crop), provenance), day in sorted(self._older_quotes.items())],
            "days": {str(day): {
                "historicalReceipt": merged.historical,
                "receipts": {ref: _pack_receipt(part) for ref, part in merged.receipts.items()},
            } for day, merged in self.days.items()},
        })


def _verified_checkpoint(checkpoint: tuple[str, bytes] | None, registry: Registry) -> dict:
    if checkpoint is not None:
        expected, content = checkpoint
        if sha256(content).hexdigest() == expected:
            value = decode(content)
            if (isinstance(value, dict) and value.get("schemaVersion") == CHECKPOINT_VERSION
                    and value.get("algorithmRevision") == MERGE_REVISION
                    and value.get("configRevision") == registry.revision):
                return value
    return {}


def replay_window(archive: Archive, through: date, registry: Registry, *, execution_day: date,
                  inventory: Mapping[date, Collection[str]],
                  checkpoint: tuple[str, bytes] | None = None) -> MergedWindow:
    """Rebuild from the admitted Release inventory. Explicit empty dates are genuine gaps.

    Supply every date through age 29, and older contributing dates for last-quote context.
    Pin the newest promoted arrival date even when repairing an older date. An error returns
    no candidate window. This function does not write a checkpoint or move a pointer.
    """
    first = through - timedelta(days=CROP_REPORT_WINDOW_DAYS - 1)
    window_dates = {first + timedelta(days=n) for n in range(CROP_REPORT_WINDOW_DAYS)}
    if through > execution_day or window_dates - inventory.keys() or any(d > through for d in inventory):
        raise ValueError("Incomplete or misdated replay inventory")
    cache = _verified_checkpoint(checkpoint, registry)
    older_inventory = {str(day): sorted(set(ids)) for day, ids in inventory.items() if day < first and ids}
    older_last = {}
    covered_before = date.min
    if cache:
        previous_through = parse_iso_date(cache["throughDate"])
        if through < previous_through:
            raise ValueError("Replay would backdate the checkpoint window")
        old_first = previous_through - timedelta(days=CROP_REPORT_WINDOW_DAYS - 1)
        prefix = {d: ids for d, ids in older_inventory.items() if d < str(old_first)}
        if old_first <= first and cache["olderInventory"] == prefix:
            older_last = {
                ((tuple(market), crop), OlderProvenance(feed, source, tuple(source_market), tuple(codes))):
                parse_iso_date(day)
                for market, crop, (feed, source, source_market, codes), day in cache["olderLastQuotes"]
            }
            covered_before = old_first

    days = {}
    for day in sorted(inventory):
        if day < covered_before:
            continue
        needed = set(inventory[day])
        cached = cache.get("days", {}).get(str(day), {}).get("receipts", {})
        parts = {ref: _unpack_receipt(archive, day, ref, cached[ref]) for ref in needed & cached.keys()}
        missing = needed - parts.keys()
        if missing:
            parts.update(_read_screens(archive, day, missing))
        merged = _merge(day, parts, registry, execution_day)
        if day >= first:
            days[day] = merged
        else:
            for decision in merged.lots.values():
                if decision.prices is not None:
                    winner = decision.winner
                    part = parts[winner.receipt]
                    codes = part.screen.lots[winner.key].commodity_codes
                    provenance = OlderProvenance(part.receipt.source, decision.source, winner.key[:3],
                                                 tuple(sorted(codes)))
                    older_last[decision.lot[:2], provenance] = day
    if days[through].status is None:
        raise ValueError("Window must end on an observed arrival date")
    return MergedWindow(through, days, older_last, older_inventory, registry.revision)
