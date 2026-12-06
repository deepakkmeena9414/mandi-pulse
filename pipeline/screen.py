"""Screen exact source identities and nominal rupees per quintal."""

from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from difflib import SequenceMatcher
from itertools import combinations
from re import fullmatch

from .codec import encode, parse_arrival
from .coverage import Coverage

KEY_FIELDS = ("state", "district", "market", "commodity", "variety", "grade", "arrival_date")
PRICE_FIELDS = ("min_price", "modal_price", "max_price")
# At this binary64 rounding boundary, JSON.parse returns infinity.
BROWSER_OVERFLOW = 2**1024 - 2**970

MarketCrop = tuple[tuple[str, str, str], str]
Prices = tuple[int | Decimal, int | Decimal, int | Decimal]
SourceLot = tuple[str, str, str, str, str, str]


@dataclass(frozen=True)
class Quote:
    market: tuple[str, str, str]
    commodity: str
    variety: str
    grade: str
    arrival_date: date
    prices: Prices

    def public(self, market_id: str) -> dict:
        low, modal, high = self.prices
        return {
            "marketId": market_id, "variety": self.variety, "grade": self.grade,
            "min": low, "modal": modal, "max": high,
            "flags": ["generic_variety"] if self.variety in ("Other", "I Sort") else [],
        }


@dataclass
class Screened:
    quotes: list[Quote]
    quarantine: list[dict]
    quality: dict
    review: dict
    crop_reports: set[MarketCrop]


def _price(value) -> int | Decimal:
    if isinstance(value, str) and value.strip():
        # Retain the raw string in the archive. Only accept plain decimal syntax.
        if fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", value):
            value = Decimal(value)
    if type(value) is int or isinstance(value, Decimal) and value.is_finite():
        if -BROWSER_OVERFLOW < value < BROWSER_OVERFLOW:
            return value
    raise ValueError("Invalid price")


def _candidates(scopes: dict[tuple, set[str]]) -> list[list[str]]:
    result = []
    for scope, labels in sorted(scopes.items()):
        labels = {label: "".join(c for c in label.casefold() if c.isalnum()) for label in sorted(labels)}
        for left, right in combinations(labels, 2):
            a, b = labels[left], labels[right]
            if a == b or SequenceMatcher(None, a, b).ratio() >= 0.85:
                result.append([*scope, left, right])
    return result


PRICE_ERRORS = {"invalid_price", "negative_price", "impossible_range", "modal_below_100"}


@dataclass
class _Row:
    index: int
    fields: tuple
    arrival: date | None
    prices: Prices | None
    reasons: list[str]
    copies: int = 0

    @property
    def has_key(self):
        return all(isinstance(value, str) and value.strip() for value in self.fields)


def _classify(rows, target, adapt):
    """Classify distinct original records before any projection or source priority."""
    distinct: dict[bytes, _Row] = {}
    prices_by_key = defaultdict(set)
    price_counts = Counter()
    for index, original in enumerate(rows):
        identity = encode(original)
        previous = distinct.get(identity)
        if previous is not None:
            previous.copies += 1
            continue
        row = original if adapt is None else adapt(original)
        fields = tuple(row.get(field) for field in KEY_FIELDS)
        reasons = []
        if not all(isinstance(value, str) and value.strip() for value in fields):
            reasons.append("missing_identity")
        try:
            arrival = parse_arrival(fields[-1])
            if arrival != target:
                reasons.append("wrong_arrival_date")
        except ValueError:
            arrival = None
            reasons.append("invalid_arrival_date")
        try:
            prices = tuple(_price(row.get(field)) for field in PRICE_FIELDS)
            low, modal, high = prices
            if low < 0 or modal < 0 or high < 0:
                reasons.append("negative_price")
            if not low <= modal <= high:
                reasons.append("impossible_range")
            if modal < 100:
                reasons.append("modal_below_100")
            if modal == 0:
                price_counts["zeroModal"] += 1
            elif 0 < modal <= 10:
                price_counts["positiveModalAtMost10"] += 1
            elif 10 < modal < 100:
                price_counts["positiveModalAbove10Below100"] += 1
            if low == modal == high:
                price_counts["flatRanges"] += 1
        except (ArithmeticError, ValueError):
            prices = None
            reasons.append("invalid_price")
        record = _Row(index, fields, arrival, prices, reasons)
        if record.has_key:
            triple = prices if prices is not None else encode([row.get(field) for field in PRICE_FIELDS])
            prices_by_key[fields].add(triple)
        distinct[identity] = record

    conflicts = {key for key, triples in prices_by_key.items() if len(triples) > 1}
    accepted = set()
    for record in distinct.values():
        if record.has_key and record.fields in conflicts:
            record.reasons.insert(0, "conflicting_business_key")
        elif not record.reasons:
            if record.fields in accepted:
                record.reasons.append("equivalent_quote")
            accepted.add(record.fields)
    return distinct.values(), conflicts, price_counts


@dataclass
class Disposition:
    """One source key in one receipt. rows and invalid_prices include exact copies."""
    prices: Prices | None = None
    reasons: set[str] = field(default_factory=set)
    rows: int = 0
    copies: int = 0
    equivalents: int = 0
    invalid_prices: int = 0
    commodity_codes: set[str] = field(default_factory=set)


@dataclass
class ReceiptScreen:
    lots: dict[SourceLot, Disposition]
    incomplete: dict[tuple, Disposition]
    reports: set[MarketCrop]
    counts: dict[str, int]


def screen_receipt(rows: list[dict], target: date, *, adapt=None) -> ReceiptScreen:
    """National shadow screen. Incomplete identities retain their available fields only."""
    records, conflicts, _ = _classify(rows, target, adapt)
    lots, incomplete = {}, {}
    reports = set()
    copies = equivalents = quarantined = invalid = 0
    for record in records:
        fields = record.fields
        if record.arrival == target and all(isinstance(v, str) and v.strip() for v in fields[:4]):
            reports.add((fields[:3], fields[3]))
        if record.has_key and record.arrival == target:
            group = lots.setdefault(fields[:6], Disposition())
        else:
            partial = tuple(v if isinstance(v, str) else None for v in fields)
            group = incomplete.setdefault(partial, Disposition())
        n = 1 + record.copies
        group.rows += n
        group.copies += record.copies
        copies += record.copies
        if PRICE_ERRORS.intersection(record.reasons):
            group.invalid_prices += n
            invalid += n
        code = rows[record.index].get("Commodity_Code")
        if code is not None:
            group.commodity_codes.add(str(code))
        if not record.reasons:
            group.prices = record.prices
        elif record.reasons == ["equivalent_quote"]:
            equivalents += 1
            group.equivalents += 1
        else:
            group.reasons.update(record.reasons)
            quarantined += 1
    return ReceiptScreen(lots, incomplete, reports, {
        "rawRows": len(rows), "acceptedRows": len(rows) - copies - equivalents - quarantined,
        "exactCopies": copies, "equivalentRows": equivalents, "quarantinedRows": quarantined,
        "invalidPriceRows": invalid, "receiptConflictKeys": len(conflicts),
        "incompleteRows": sum(d.rows for d in incomplete.values()),
    })


def screen(rows: list[dict], target: date, coverage: Coverage, *,
           adapt: Callable[[dict], dict] | None = None) -> Screened:
    """Pilot projection. Exact copies are determined on the original rows before adaptation."""
    records, conflicts, price_counts = _classify(rows, target, adapt)
    quotes, quarantine = [], []
    reason_counts = Counter()
    market_labels = defaultdict(set)
    crop_labels = set()
    crop_reports = set()
    unknown_states, unknown_crops, unknown_markets = set(), set(), set()
    conflict_rows = 0
    for record in records:
        fields = record.fields
        state, district, market, crop = fields[:4]
        source = (state, district, market)
        if record.has_key:
            market_labels[state, district].add(market)
            crop_labels.add(crop)
            if state not in coverage.states_by_label:
                unknown_states.add(state)
            if crop not in coverage.crops_by_label:
                unknown_crops.add(crop)
            elif coverage.pair(state, crop) and source not in coverage.markets:
                unknown_markets.add(source)
        if (record.arrival == target and all(isinstance(v, str) and v.strip() for v in fields[:4])
                and coverage.pair(state, crop) is not None):
            crop_reports.add((source, crop))
        reason_counts["exact_duplicate"] += record.copies
        reason_counts.update(record.reasons)
        if "conflicting_business_key" in record.reasons:
            conflict_rows += 1 + record.copies
        if not record.reasons:
            quotes.append(Quote(source, crop, fields[4], fields[5], record.arrival, record.prices))
        elif record.reasons != ["equivalent_quote"]:
            quarantine.append({"rowIndex": record.index, "reasons": record.reasons})
    quality = {
        "raw": len(rows), "screened": len(quotes), "excluded": len(rows) - len(quotes),
        "exactDuplicates": reason_counts["exact_duplicate"],
        "equivalentQuotes": reason_counts["equivalent_quote"],
        "quarantined": len(quarantine), "conflictingKeys": len(conflicts),
        "rowsOnConflictingKeys": conflict_rows,
        "reasons": {reason: count for reason, count in reason_counts.items() if count},
        **{name: price_counts[name] for name in (
            "zeroModal", "positiveModalAtMost10", "positiveModalAbove10Below100", "flatRanges"
        )},
    }
    review = {
        "unknownStateLabels": sorted(unknown_states),
        "unknownCropLabels": sorted(unknown_crops),
        "unknownMarketTuples": sorted(unknown_markets),
        "marketSpellingCandidates": _candidates(market_labels),
        "cropSpellingCandidates": _candidates({(): crop_labels}),
    }
    return Screened(quotes, quarantine, quality, review, crop_reports)
