"""Retain screened, dated observations when a runner restores only a bundle."""

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from .archive import Receipt
from .codec import digest, parse_iso_date, parse_timestamp, read_json
from .coverage import Coverage
from .screen import MarketCrop, Quote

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
