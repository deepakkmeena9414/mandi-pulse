"""Keep dated evidence of which exact market identities report pilot crops."""

from collections import defaultdict
from collections.abc import Iterable
from datetime import date

from .codec import parse_iso_date
from .coverage import Coverage
from .screen import MarketCrop

CROP_REPORT_WINDOW_DAYS = 30


class MarketCropReports:
    def __init__(self, through: date, previous: Iterable[dict] = ()):
        self.through = through
        self.spans: dict[MarketCrop, tuple[date, date]] = {}
        for row in previous:
            first = parse_iso_date(row["firstSeen"])
            last = parse_iso_date(row["lastSeen"])
            if not first <= last <= through:
                raise ValueError("Invalid market crop report dates")
            self.spans[tuple(row["sourceTuple"]), row["sourceCrop"]] = (first, last)

    def add(self, day: date, crops: Iterable[MarketCrop]) -> None:
        for key in crops:
            first, last = self.spans.get(key, (day, day))
            self.spans[key] = (min(first, day), max(last, day))

    def active(self, config: Coverage) -> dict[tuple[str, str, str], set[str]]:
        crops = defaultdict(set)
        for (source, crop), (_, last) in self.spans.items():
            pair = config.pair(source[0], crop)
            if pair is not None and (self.through - last).days < CROP_REPORT_WINDOW_DAYS:
                crops[source].add(pair[1])
        return crops

    def shard(self, config: Coverage) -> dict:
        return {
            "throughDate": self.through.isoformat(),
            "windowDays": CROP_REPORT_WINDOW_DAYS,
            "reports": [
                {"sourceTuple": source, "sourceCrop": crop,
                 "firstSeen": first.isoformat(), "lastSeen": last.isoformat()}
                for (source, crop), (first, last) in sorted(self.spans.items())
                if config.pair(source[0], crop) is not None
            ],
        }
