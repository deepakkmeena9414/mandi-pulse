"""Store immutable raw content, capture receipts and reproducible screened revisions."""

import gzip
import os
import tempfile
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from .codec import decode, digest, encode, parse_iso_date, parse_timestamp, read_json
from .collect import Capture
from .coverage import Coverage
from .screen import Quote, Screened, screen

SCREEN_VERSION = 1


def atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            os.chmod(temporary, 0o644)
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def write_json(path: Path, value) -> None:
    atomic_write(path, encode(value))


@dataclass(frozen=True)
class Receipt:
    directory: Path
    metadata: dict

    @property
    def day(self) -> date:
        return parse_iso_date(self.metadata["arrivalDate"])

    @property
    def fetched_at(self) -> datetime:
        return parse_timestamp(self.metadata["fetchedAt"])

    def screened(self, coverage: Coverage) -> Screened:
        checksum = self.metadata["recordsSha256"]
        path = self.directory / f"screened-v{SCREEN_VERSION}" / coverage.revision / f"{checksum}.json"
        if not path.exists():
            records = decode(gzip.decompress((self.directory / f"{checksum}.json.gz").read_bytes()))
            if digest(records) != checksum or len(records) != self.metadata["total"]:
                raise ValueError("Archive content checksum mismatch")
            result = screen(records, self.day, coverage)
            write_json(path, {
                "quotes": [[q.market, q.commodity, q.variety, q.grade, q.prices] for q in result.quotes],
                "quarantine": result.quarantine, "quality": result.quality, "review": result.review,
            })
            return result
        value = read_json(path)
        return Screened(
            [Quote(tuple(source), crop, variety, grade, self.day, tuple(prices))
             for source, crop, variety, grade, prices in value["quotes"]],
            value["quarantine"], value["quality"], value["review"],
        )


class Archive:
    def __init__(self, path: Path):
        self.path = path

    def store(self, capture: Capture, coverage: Coverage) -> Receipt:
        directory = self.path / capture.arrival_date.isoformat()
        checksum = digest(capture.records)
        raw = directory / f"{checksum}.json.gz"
        if not raw.exists():
            atomic_write(raw, gzip.compress(encode(capture.records), mtime=0))
        metadata = {**capture.metadata(), "recordsSha256": checksum}
        receipt = Receipt(directory, metadata)
        receipt.screened(coverage)
        receipt_path = directory / "captures" / f"{digest(metadata)}.json"
        if not receipt_path.exists():
            write_json(receipt_path, metadata)
        return receipt

    def window(self) -> dict[date, Receipt]:
        days = {}
        for directory in self.path.iterdir():
            if directory.is_dir():
                try:
                    day = parse_iso_date(directory.name)
                except ValueError:
                    continue
                receipts = sorted((directory / "captures").glob("*.json"))
                if receipts:
                    days[day] = receipts
        latest = max(days)
        start = latest - timedelta(days=29)
        active = {}
        for day, paths in sorted(days.items()):
            if day >= start:
                receipts = (Receipt(path.parent.parent, read_json(path)) for path in paths)
                active[day] = max(receipts, key=lambda r: (r.fetched_at, digest(r.metadata)))
        return active
