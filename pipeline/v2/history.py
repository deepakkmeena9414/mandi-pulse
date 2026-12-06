"""Build immutable v2 history files from MP-36's selected actual observations."""

from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
import gzip
from itertools import groupby
from math import isfinite
import re
from typing import NamedTuple, TypedDict

from ..codec import IST, decode, encode, parse_timestamp, timestamp
from ..observations import Decision, MergedWindow
from ..screen import Prices, SourceLot

WINDOW_DAYS = 30
TARGET_GZIP_BYTES = 32 * 1024
MAX_GZIP_BYTES = 64 * 1024
MAX_PART_RAW_BYTES = 1024 * 1024
MAX_DIRECTORY_RAW_BYTES = 64 * 1024
ID = re.compile(r"[a-z0-9][a-z0-9_-]*")
CHECKSUM = re.compile(r"[a-f0-9]{64}")
# ECMAScript String.trim whitespace used by the handset's lot validator.
LABEL_WHITESPACE = (
    "\t\n\v\f\r \xa0\u1680\u2000\u2001\u2002\u2003\u2004\u2005"
    "\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"
)

Pair = tuple[str, str]
ExactLot = tuple[str, str, str]
HistoryReference = tuple[str, str, str, tuple[str, str] | None]
PairIndex = tuple[HistoryReference, ...]


class HistoryMarket(NamedTuple):
    """Reviewed publication IDs. Variety and grade always come from the decision."""

    state_id: str
    crop_id: str
    market_id: str


class ReceiptEntry(TypedDict):
    id: str
    date: str
    fetchedAt: str
    source: str


@dataclass(frozen=True)
class HistoryCollision:
    market: HistoryMarket
    variety: str
    grade: str
    offset: int
    source_keys: tuple[SourceLot, ...]


class HistorySizeError(ValueError):
    """No usable candidate can be returned under the per-file bounds."""


@dataclass(frozen=True)
class PackedHistory:
    release_id: str
    parts: dict[str, bytes]
    indexes: dict[Pair, PairIndex]
    quarantined: tuple[HistoryCollision, ...] = ()
    skipped_by_reason: dict[str, int] = field(default_factory=dict)

    def directory(self, state_id: str, crop_id: str) -> bytes:
        """Encode a history-only pair's index.json. An absent pair raises KeyError."""
        pair = state_id, crop_id
        refs = self.indexes[pair]
        raw = encode({**_scope(self.release_id, pair), "parts": refs})
        if len(raw) > MAX_DIRECTORY_RAW_BYTES:
            raise HistorySizeError(f"History directory {state_id}/{crop_id} exceeds 64 KiB raw")
        return raw


@dataclass(frozen=True)
class ByteTotals:
    files: int = 0
    raw_bytes: int = 0
    gzip_bytes: int = 0

    def __add__(self, other: "ByteTotals") -> "ByteTotals":
        return ByteTotals(self.files + other.files, self.raw_bytes + other.raw_bytes,
                          self.gzip_bytes + other.gzip_bytes)


@dataclass(frozen=True)
class HistorySizeReport:
    total: ByteTotals
    by_pair: dict[Pair, ByteTotals]
    largest_parts: tuple[tuple[str, ByteTotals], ...]
    skipped_by_reason: dict[str, int] = field(default_factory=dict)


class _Point(NamedTuple):
    offset: int
    prices: Prices
    receipt_id: str


_Groups = dict[Pair, dict[ExactLot, dict[int, _Point]]]
_PublicationKey = tuple[Pair, ExactLot, int]


@dataclass(frozen=True)
class _Series:
    lot: ExactLot
    points: tuple[_Point, ...]


def _scope(release_id: str, pair: Pair) -> dict:
    return {"schemaVersion": 2, "releaseId": release_id, "stateId": pair[0], "cropId": pair[1]}


def _receipt(window: MergedWindow, decision: Decision, release_fetched_at: datetime) -> ReceiptEntry:
    receipt_id = decision.winner.receipt
    captured = parse_timestamp(decision.fetched_at)
    day = decision.quote_date
    merged = window.days[day]
    captured_day = captured.astimezone(IST).date()
    if not CHECKSUM.fullmatch(receipt_id) or captured_day < day or captured > release_fetched_at:
        raise ValueError("History receipt disagrees with release provenance")
    if decision.source == "historical":
        if (merged.status != "final" or merged.historical != receipt_id or captured_day <= day
                or merged.finalized_at is None or captured > parse_timestamp(merged.finalized_at)):
            raise ValueError("History receipt disagrees with final day")
    elif decision.source != "daily" or merged.status not in ("so_far", "final"):
        raise ValueError("History requires a promoted daily or historical observation")
    return ReceiptEntry(id=receipt_id, date=day.isoformat(), fetchedAt=timestamp(captured), source=decision.source)


def _group(
    window: MergedWindow, project: Callable[[Decision], HistoryMarket | None], release_fetched_at: datetime,
) -> tuple[_Groups, dict[str, ReceiptEntry], tuple[HistoryCollision, ...], dict[str, int]]:
    first = window.through - timedelta(days=WINDOW_DAYS - 1)
    groups: _Groups = {}
    receipts: dict[str, ReceiptEntry] = {}
    seen: dict[_PublicationKey, SourceLot] = {}
    collisions: dict[_PublicationKey, list[SourceLot]] = {}
    skipped: dict[str, int] = {}
    for (_, _, variety, grade), days in window.history().items():
        for day, decision in days.items():
            if decision.source == "seed":
                skipped["seed_example_only"] = skipped.get("seed_example_only", 0) + 1
                continue
            if decision.source not in ("daily", "historical"):
                raise ValueError("History requires a promoted daily or historical observation")
            market = project(decision)
            if market is None:
                continue
            if not all(ID.fullmatch(identifier) for identifier in market):
                raise ValueError("Invalid history publication ID")
            if not (variety.strip(LABEL_WHITESPACE) and grade.strip(LABEL_WHITESPACE)):
                raise ValueError("History requires nonempty exact lot labels")
            offset = (day - first).days
            if not 0 <= offset < WINDOW_DAYS or day != decision.quote_date:
                raise ValueError("History observation outside its window or original date")
            prices = decision.prices
            if prices is None or not all(type(price) in (int, Decimal) and isfinite(price) for price in prices):
                raise ValueError("History requires finite price triples")
            low, modal, high = prices
            if not 0 <= low <= modal <= high or modal < 100:
                raise ValueError("Invalid history price range")
            pair = market.state_id, market.crop_id
            lot = market.market_id, variety, grade
            key = pair, lot, offset
            receipt_id = decision.winner.receipt
            receipt = receipts.get(receipt_id)
            if receipt is None:
                receipts[receipt_id] = _receipt(window, decision, release_fetched_at)
            elif (receipt["date"] != day.isoformat() or receipt["source"] != decision.source
                  or (receipt["fetchedAt"] != decision.fetched_at
                      and parse_timestamp(receipt["fetchedAt"]) != parse_timestamp(decision.fetched_at))):
                raise ValueError("Conflicting history receipt metadata")
            source_key = decision.winner.key
            if key in collisions:
                collisions[key].append(source_key)
                continue
            previous = seen.pop(key, None)
            if previous is not None:
                collisions[key] = [previous, source_key]
                points = groups[pair][lot]
                del points[offset]
                if not points:
                    del groups[pair][lot]
                    if not groups[pair]:
                        del groups[pair]
                continue
            seen[key] = source_key
            groups.setdefault(pair, {}).setdefault(lot, {})[offset] = _Point(offset, prices, receipt_id)
    quarantined = tuple(
        HistoryCollision(HistoryMarket(*pair, market_id), variety, grade, offset, tuple(sorted(sources)))
        for (pair, (market_id, variety, grade), offset), sources in sorted(collisions.items())
    )
    return groups, receipts, quarantined, skipped


def _part_bytes(scope: dict, part_id: str, series: Sequence[_Series], receipts: dict[str, ReceiptEntry]) -> bytes:
    ids = sorted({point.receipt_id for item in series for point in item.points})
    indices = {receipt_id: index for index, receipt_id in enumerate(ids)}
    return encode({
        **scope, "partId": part_id, "receipts": [receipts[receipt_id] for receipt_id in ids],
        "lots": [
            {"marketId": item.lot[0], "variety": item.lot[1], "grade": item.lot[2],
             "points": [(p.offset, *p.prices, indices[p.receipt_id]) for p in item.points]}
            for item in series
        ],
    })


def _gzip_bytes(raw: bytes) -> int:
    return len(gzip.compress(raw, compresslevel=6, mtime=0))


def _pack_prefix(
    count: int, render: Callable[[int], bytes],
) -> tuple[int, bytes]:
    """Grow a prefix while targeting 32 KiB. Return zero if even its first unit needs splitting."""
    first = render(1)
    first_size = _gzip_bytes(first)
    if first_size > MAX_GZIP_BYTES or len(first) > MAX_PART_RAW_BYTES:
        return 0, first
    if first_size > TARGET_GZIP_BYTES or count == 1:
        return 1, first

    accepted, raw = 1, first
    # Exponential probes keep large pairs from repeatedly encoding giant suffixes.
    probe = min(count, 2)
    while True:
        candidate = render(probe)
        if len(candidate) > MAX_PART_RAW_BYTES or _gzip_bytes(candidate) > TARGET_GZIP_BYTES:
            break
        accepted, raw = probe, candidate
        if accepted == count:
            return accepted, raw
        probe = min(count, probe * 2)
    while accepted + 1 < probe:
        middle = (accepted + probe) // 2
        candidate = render(middle)
        if len(candidate) <= MAX_PART_RAW_BYTES and _gzip_bytes(candidate) <= TARGET_GZIP_BYTES:
            accepted, raw = middle, candidate
        else:
            probe = middle
    return accepted, raw


def _pack_pair(
    release_id: str, pair: Pair, lots: dict[ExactLot, dict[int, _Point]], receipts: dict[str, ReceiptEntry],
) -> tuple[dict[str, bytes], PairIndex]:
    scope = _scope(release_id, pair)
    path = f"history/{pair[0]}/{pair[1]}"
    series = [_Series(lot, tuple(points[offset] for offset in sorted(points)))
              for lot, points in sorted(lots.items())]
    markets = [list(items) for _, items in groupby(series, key=lambda item: item.lot[0])]
    files: dict[str, bytes] = {}
    refs: list[HistoryReference] = []
    market_index = 0
    while market_index < len(markets):
        part_id = f"{len(files) + 1:03d}"

        def render_markets(count: int) -> bytes:
            selected = markets[market_index:market_index + count]
            return _part_bytes(scope, part_id, [item for market in selected for item in market], receipts)

        count, raw = _pack_prefix(len(markets) - market_index, render_markets)
        market = markets[market_index]
        first = market[0].lot[0]
        if count:
            last = markets[market_index + count - 1][0].lot[0]
            refs.append((first, last, part_id, None))
            files[f"{path}/{part_id}.json"] = raw
            market_index += count
            continue

        lot_index = 0
        while lot_index < len(market):
            part_id = f"{len(files) + 1:03d}"

            def render_lots(count: int) -> bytes:
                return _part_bytes(scope, part_id, market[lot_index:lot_index + count], receipts)

            count, raw = _pack_prefix(len(market) - lot_index, render_lots)
            if not count:
                raise HistorySizeError(f"History lot in {pair}/{first} exceeds part limit "
                                       f"({len(raw)} raw bytes, {_gzip_bytes(raw)} gzip bytes)")
            for item in market[lot_index:lot_index + count]:
                _, variety, grade = item.lot
                refs.append((first, first, part_id, (variety, grade)))
            files[f"{path}/{part_id}.json"] = raw
            lot_index += count
        market_index += 1
    return files, tuple(refs)


def pack_history(
    window: MergedWindow, *, release_id: str, fetched_at: str, project: Callable[[Decision], HistoryMarket | None],
) -> PackedHistory:
    """Pack the replay window. Project eligible decisions to IDs shared with MP-42's state roster.

    Return release-relative part bytes and references for each occupied pair. The caller owns
    the release pointer, manifest day metadata, and the choice of inline or directory index.
    """
    if not CHECKSUM.fullmatch(release_id):
        raise ValueError("Invalid history release ID")
    release_fetched_at = parse_timestamp(fetched_at)
    if release_fetched_at.astimezone(IST).date() < window.through:
        raise ValueError("History release fetched before its promoted date")
    groups, receipts, quarantined, skipped = _group(window, project, release_fetched_at)
    files: dict[str, bytes] = {}
    indexes: dict[Pair, PairIndex] = {}
    for pair, lots in sorted(groups.items()):
        parts, indexes[pair] = _pack_pair(release_id, pair, lots, receipts)
        files.update(parts)
    return PackedHistory(release_id, files, indexes, quarantined, skipped)


def expand_part(raw: bytes, through: date) -> dict[ExactLot, dict[date, Prices | None]]:
    """Read emitted history bytes into exact Decimal triples and 30 calendar dates per lot."""
    first = through - timedelta(days=WINDOW_DAYS - 1)
    dates = [first + timedelta(days=offset) for offset in range(WINDOW_DAYS)]
    result = {}
    for lot in decode(raw)["lots"]:
        days = dict.fromkeys(dates)
        for offset, low, modal, high, _ in lot["points"]:
            days[dates[offset]] = (low, modal, high)
        result[lot["marketId"], lot["variety"], lot["grade"]] = days
    return result


def size_report(files: Mapping[str, bytes] | PackedHistory) -> HistorySizeReport:
    """Measure supplied files at gzip level 6, including skip counts when given a pack."""
    skipped = {}
    if isinstance(files, PackedHistory):
        skipped = dict(files.skipped_by_reason)
        files = files.parts
    total = ByteTotals()
    pairs = defaultdict(ByteTotals)
    parts = []
    for path, raw in sorted(files.items()):
        _, state, crop, filename = path.split("/")
        size = ByteTotals(1, len(raw), _gzip_bytes(raw))
        total += size
        pairs[state, crop] += size
        if filename != "index.json":
            parts.append((path, size))
    parts.sort(key=lambda item: (-item[1].gzip_bytes, item[0]))
    return HistorySizeReport(total, dict(pairs), tuple(parts[:10]), skipped)
