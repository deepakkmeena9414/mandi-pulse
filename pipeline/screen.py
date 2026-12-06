"""Screen exact source identities and nominal rupees per quintal."""

from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass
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


@dataclass(frozen=True)
class Quote:
    market: tuple[str, str, str]
    commodity: str
    variety: str
    grade: str
    arrival_date: date
    prices: tuple[int | Decimal, int | Decimal, int | Decimal]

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


def screen(rows: list[dict], target: date, coverage: Coverage, *,
           adapt: Callable[[dict], dict] | None = None) -> Screened:
    seen = set()
    rows_by_key = Counter()
    prices_by_key = defaultdict(set)
    records = []
    reason_counts = Counter()
    price_counts = Counter()
    market_labels = defaultdict(set)
    crop_labels = set()
    crop_reports: set[MarketCrop] = set()
    unknown_states, unknown_crops, unknown_markets = set(), set(), set()
    for index, original in enumerate(rows):
        identity = encode(original)
        row = original if adapt is None else adapt(original)
        fields = tuple(row.get(field) for field in KEY_FIELDS)
        market_crop = fields[:4]
        has_market_crop = all(isinstance(value, str) and value.strip() for value in market_crop)
        key = fields if has_market_crop and all(
            isinstance(value, str) and value.strip() for value in fields[4:]
        ) else None
        if key is not None:
            rows_by_key[key] += 1
        if identity in seen:
            reason_counts["exact_duplicate"] += 1
            continue
        seen.add(identity)
        reasons = []
        if key is None:
            reasons.append("missing_identity")
        else:
            state, district, market, crop = fields[:4]
            source = (state, district, market)
            market_labels[state, district].add(market)
            crop_labels.add(crop)
            if state not in coverage.states_by_label:
                unknown_states.add(state)
            if crop not in coverage.crops_by_label:
                unknown_crops.add(crop)
            elif coverage.pair(state, crop) and source not in coverage.markets:
                unknown_markets.add(source)
        try:
            arrival = parse_arrival(fields[-1])
            if arrival != target:
                reasons.append("wrong_arrival_date")
            elif has_market_crop:
                state, district, market, crop = market_crop
                if coverage.pair(state, crop) is not None:
                    # Crop presence requires an exact market and crop, independent of lot and price screening.
                    crop_reports.add(((state, district, market), crop))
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
        if key is not None:
            triple = prices if prices is not None else encode([row.get(field) for field in PRICE_FIELDS])
            prices_by_key[key].add(triple)
        records.append((index, key, arrival, prices, reasons))

    conflicts = {key for key, triples in prices_by_key.items() if len(triples) > 1}
    quotes, quarantine = [], []
    published_keys = set()
    for index, key, arrival, prices, reasons in records:
        if key in conflicts:
            reasons.insert(0, "conflicting_business_key")
        if reasons:
            quarantine.append({"rowIndex": index, "reasons": reasons})
            reason_counts.update(reasons)
        elif key in published_keys:
            # Same numerical triple, different raw representation or extra source fields.
            reason_counts["equivalent_quote"] += 1
        else:
            published_keys.add(key)
            quotes.append(Quote(key[:3], key[3], key[4], key[5], arrival, prices))
    quality = {
        "raw": len(rows), "screened": len(quotes), "excluded": len(rows) - len(quotes),
        "exactDuplicates": reason_counts["exact_duplicate"],
        "equivalentQuotes": reason_counts["equivalent_quote"],
        "quarantined": len(quarantine), "conflictingKeys": len(conflicts),
        "rowsOnConflictingKeys": sum(rows_by_key[key] for key in conflicts),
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
