"""Store immutable raw content, capture receipts and reproducible screened revisions."""

import gzip
import os
import re
import tempfile
import zlib
from collections import Counter
from collections.abc import Collection, Iterator
from copy import deepcopy
from dataclasses import dataclass
from datetime import date, datetime
from hashlib import sha256
from pathlib import Path

from .codec import decode, digest, encode, parse_arrival, parse_iso_date, parse_timestamp, read_json, timestamp
from .collect import LIMIT, SOURCES, Capture, Probe, SourceId
from .coverage import Coverage
from .screen import Quote, Screened, screen

SCREEN_VERSION = 4
SOURCE_SCREEN_VERSION = 5
ADAPTER_VERSION = 1
HASH = re.compile(r"[0-9a-f]{64}")
LEGACY_FIELDS = {"arrivalDate", "fetchedAt", "sourceUpdatedAt", "total", "requestCount", "recordsSha256"}
SOURCE_FIELDS = {"schemaVersion", "adapterVersion", "sourceId", "resourceId", "arrivalDate", "updated_date",
                 "sourceToken", "expectedTotal", "receivedTotal", "fetchedAt", "requestCount", "pageSize",
                 "captureKind", "recordsSha256"}


def _resource_id(source: SourceId) -> str:
    return SOURCES[source].path.rsplit("/", 1)[1]


def _is_integer(value, minimum: int = 0) -> bool:
    return type(value) is int and value >= minimum


def _valid_token(token) -> bool:
    if not isinstance(token, dict) or set(token) != {"updated", "version"}:
        return False
    updated, version = token["updated"], token["version"]
    return (
        (updated is None or _is_integer(updated)
         or isinstance(updated, str) and re.fullmatch(r"[0-9]{1,12}", updated) is not None)
        and (version is None or type(version) is int
             or isinstance(version, str) and re.fullmatch(r"[A-Za-z0-9._+-]{1,128}", version) is not None)
    )


def read_raw(path: Path) -> list[dict]:
    """Verify the canonical row list against its content-addressed filename."""
    checksum = path.name.removesuffix(".json.gz")
    if not path.name.endswith(".json.gz") or not HASH.fullmatch(checksum):
        raise ValueError("Invalid archive raw filename")
    try:
        content = gzip.decompress(path.read_bytes())
    except (EOFError, zlib.error) as error:
        raise ValueError("Invalid archive gzip data") from error
    if sha256(content).hexdigest() != checksum:
        raise ValueError("Archive content checksum mismatch")
    records = decode(content)
    if not isinstance(records, list) or not records or not all(isinstance(row, dict) for row in records):
        raise ValueError("Invalid archive row list")
    if encode(records) != content:
        raise ValueError("Noncanonical archive rows")
    return records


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

    def __post_init__(self) -> None:
        metadata = self.metadata
        if not isinstance(metadata, dict):
            raise ValueError("Unknown archive receipt format")
        fields = set(metadata)
        if fields == LEGACY_FIELDS or fields == LEGACY_FIELDS | {"captureKind"} and self.is_seed:
            if not _is_integer(metadata["total"], 1):
                raise ValueError("Invalid legacy receipt total")
            if metadata["sourceUpdatedAt"] is not None:
                parse_timestamp(metadata["sourceUpdatedAt"])
        elif fields == SOURCE_FIELDS and type(metadata["schemaVersion"]) is int and self.schema_version == 2:
            source = self.source
            if (not isinstance(source, str) or source not in SOURCES
                    or metadata["resourceId"] != _resource_id(source)
                    or type(metadata["adapterVersion"]) is not int or metadata["adapterVersion"] != ADAPTER_VERSION
                    or metadata["captureKind"] not in ("live", "seed")
                    or not _is_integer(metadata["expectedTotal"], 1)
                    or not _is_integer(metadata["receivedTotal"], 1)
                    or metadata["expectedTotal"] != metadata["receivedTotal"]
                    or not _is_integer(metadata["requestCount"], 1)
                    or not _is_integer(metadata["pageSize"], 1)
                    or metadata["requestCount"] * metadata["pageSize"] < self.total
                    or not _valid_token(metadata["sourceToken"])
                    or not isinstance(metadata["fetchedAt"], str)
                    or not metadata["fetchedAt"].endswith("Z")):
                raise ValueError("Invalid source-aware receipt")
            parse_timestamp(metadata["updated_date"])
        else:
            raise ValueError("Unknown archive receipt format")
        if (self.day.isoformat() != self.directory.name or not _is_integer(metadata["requestCount"])
                or not isinstance(metadata["recordsSha256"], str)
                or not HASH.fullmatch(metadata["recordsSha256"])):
            raise ValueError("Invalid archive receipt metadata")
        parse_timestamp(metadata["fetchedAt"])

    @classmethod
    def read(cls, directory: Path, path: Path) -> "Receipt":
        content = path.read_bytes()
        receipt = cls(directory, decode(content))
        if content != encode(receipt.metadata) or path.name != f"{receipt.receipt_sha256}.json":
            raise ValueError("Archive receipt checksum mismatch")
        return receipt

    @property
    def schema_version(self) -> int:
        return self.metadata.get("schemaVersion", 1)

    @property
    def source(self) -> SourceId:
        return self.metadata.get("sourceId", "daily")

    @property
    def is_seed(self) -> bool:
        return self.metadata.get("captureKind") == "seed"

    @property
    def total(self) -> int:
        return self.metadata["total" if self.schema_version == 1 else "receivedTotal"]

    @property
    def receipt_sha256(self) -> str:
        return digest(self.metadata)

    @property
    def raw_path(self) -> Path:
        return self.directory / f"{self.metadata['recordsSha256']}.json.gz"

    @property
    def version_order(self) -> tuple[datetime, datetime, str]:
        updated = self.metadata.get("updated_date", self.metadata.get("sourceUpdatedAt"))
        fetched = self.fetched_at
        return parse_timestamp(updated) if updated is not None else fetched, fetched, self.receipt_sha256

    @property
    def day(self) -> date:
        return parse_iso_date(self.metadata["arrivalDate"])

    @property
    def fetched_at(self) -> datetime:
        return parse_timestamp(self.metadata["fetchedAt"])

    def validate_records(self, records: list[dict]) -> None:
        if len(records) != self.total:
            raise ValueError("Archive receipt row count mismatch")
        if self.schema_version == 2:
            date_field = dict(SOURCES[self.source].fields)["arrival_date"]
            day = self.day
            if any(parse_arrival(row.get(date_field)) != day for row in records):
                raise ValueError("Archive row arrival date mismatch")

    def read_records(self) -> list[dict]:
        records = read_raw(self.raw_path)
        self.validate_records(records)
        return records

    def screened(self, coverage: Coverage) -> Screened:
        records = self.read_records()
        version = SOURCE_SCREEN_VERSION if self.schema_version == 2 else SCREEN_VERSION
        path = self.directory / f"screened-v{version}" / coverage.revision / f"{self.receipt_sha256}.json"
        if not path.exists():
            if self.schema_version == 2:
                result = screen(records, self.day, coverage, adapt=SOURCES[self.source].adapt)
            else:
                result = screen(records, self.day, coverage)
            write_json(path, {
                "quotes": [[q.market, q.commodity, q.variety, q.grade, q.prices] for q in result.quotes],
                "quarantine": result.quarantine, "quality": result.quality, "review": result.review,
                "cropReports": sorted(result.crop_reports),
            })
            return result
        value = read_json(path)
        return Screened(
            [Quote(tuple(source), crop, variety, grade, self.day, tuple(prices))
             for source, crop, variety, grade, prices in value["quotes"]],
            value["quarantine"], value["quality"], value["review"],
            {(tuple(source), crop) for source, crop in value["cropReports"]},
        )


@dataclass(frozen=True)
class UnchangedCheck:
    receipt: Receipt
    attempted_at: datetime


class Archive:
    def __init__(self, path: Path):
        self.path = path

    def store(self, capture: Capture, coverage: Coverage) -> Receipt:
        """Write the existing pilot receipt format."""
        receipt, content = self._prepare(capture.records, capture.metadata())
        self._store_raw(receipt, content)
        return self._commit(receipt, coverage)

    def store_source(self, capture: Capture, *, page_size: int = LIMIT) -> Receipt:
        """Commit with the completed capture's own probe."""
        probe = capture.probe
        if (probe is None or probe.source not in SOURCES or probe.target != capture.arrival_date
                or probe.echoed_date != probe.target
                or parse_timestamp(probe.updated_date) != capture.source_updated_at):
            raise ValueError("Capture and source probe disagree")
        metadata = {
            "schemaVersion": 2, "adapterVersion": ADAPTER_VERSION,
            "sourceId": probe.source, "resourceId": _resource_id(probe.source),
            "arrivalDate": probe.target.isoformat(), "updated_date": probe.updated_date,
            "sourceToken": {"updated": probe.updated, "version": probe.version},
            "expectedTotal": probe.total, "receivedTotal": len(capture.records),
            "fetchedAt": timestamp(capture.fetched_at), "requestCount": capture.request_count,
            "pageSize": page_size, "captureKind": "seed" if capture.seed else "live",
        }
        candidate, content = self._prepare(capture.records, metadata)
        candidate.validate_records(capture.records)
        # A forced re-fetch can discover changed rows even with identical upstream metadata.
        version_fields = ("resourceId", "adapterVersion", "updated_date", "sourceToken",
                          "expectedTotal", "captureKind")
        existing = self._latest_source_receipt(probe.target, probe.source, seed=capture.seed)
        if existing and all(existing.metadata.get(field) == metadata[field] for field in version_fields):
            existing.read_records()
            if existing.raw_path == candidate.raw_path:
                return existing
        self._store_raw(candidate, content)
        return self._commit(candidate)

    def _prepare(self, records: list[dict], metadata: dict) -> tuple[Receipt, bytes]:
        content = encode(records)
        receipt = Receipt(self.path / metadata["arrivalDate"],
                          {**metadata, "recordsSha256": sha256(content).hexdigest()})
        return receipt, content

    def _store_raw(self, receipt: Receipt, content: bytes) -> None:
        if receipt.raw_path.exists():
            receipt.read_records()
        else:
            atomic_write(receipt.raw_path, gzip.compress(content, mtime=0))

    def _commit(self, receipt: Receipt, coverage: Coverage | None = None) -> Receipt:
        if coverage is not None:
            receipt.screened(coverage)
        path = receipt.directory / "captures" / f"{receipt.receipt_sha256}.json"
        if path.exists():
            return Receipt.read(receipt.directory, path)
        write_json(path, receipt.metadata)
        return receipt

    def _read_day(self, day: date, *, receipt_ids: Collection[str] | None = None) -> list[Receipt]:
        directory = self.path / day.isoformat()
        paths = sorted((directory / "captures").glob("*.json"))
        if receipt_ids is not None:
            requested = set(receipt_ids)
            paths = [path for path in paths if path.stem in requested]
            if len(paths) != len(requested):
                raise ValueError(f"Incomplete receipt restore for {day}")
        return [Receipt.read(directory, path) for path in paths]

    def _latest_source_receipt(self, day: date, source: SourceId, *, seed: bool = False) -> Receipt | None:
        receipts = (receipt for receipt in self._read_day(day) if receipt.source == source and receipt.is_seed == seed)
        return max(receipts, key=lambda receipt: receipt.version_order, default=None)

    def complete_receipts(self, day: date) -> list[Receipt]:
        """Return verified receipts ordered by source, then version (newest first)."""
        return [receipt for receipt, _ in self.iter_complete_receipts(day)]

    def iter_complete_receipts(
        self, day: date, *, receipt_ids: Collection[str] | None = None,
    ) -> Iterator[tuple[Receipt, list[dict]]]:
        """Yield verified receipts with their rows, requiring every selected hash if supplied."""
        receipts = sorted(self._read_day(day, receipt_ids=receipt_ids),
                          key=lambda receipt: receipt.version_order, reverse=True)
        receipts.sort(key=lambda receipt: receipt.source)
        remaining = Counter(receipt.raw_path for receipt in receipts)
        shared_rows: dict[Path, list[dict]] = {}
        for receipt in receipts:
            path = receipt.raw_path
            records = shared_rows.get(path)
            if records is None:
                records = read_raw(path)
            receipt.validate_records(records)
            remaining[path] -= 1
            if remaining[path]:
                # Keep shared rows private until the last receipt referencing this blob.
                shared_rows[path] = records
                yield receipt, deepcopy(records)
            else:
                shared_rows.pop(path, None)
                yield receipt, records

    def check_unchanged(self, probe: Probe, attempted_at: datetime) -> UnchangedCheck | None:
        """Journal an unchanged check for a verified version without creating a receipt."""
        if not probe.updated_date or not _is_integer(probe.total, 1) or probe.echoed_date != probe.target:
            return None
        parse_timestamp(probe.updated_date)
        resource = _resource_id(probe.source)
        receipt = self._latest_source_receipt(probe.target, probe.source)
        if receipt is None:
            return None
        metadata = receipt.metadata
        if (metadata.get("resourceId") != resource
                or metadata.get("updated_date") != probe.updated_date or receipt.total != probe.total
                or metadata["sourceToken"] != {"updated": probe.updated, "version": probe.version}):
            return None
        receipt.read_records()
        check = {
            "sourceId": probe.source, "targetDate": probe.target.isoformat(),
            "attemptedAt": timestamp(attempted_at), "status": "unchanged",
            "receiptSha256": receipt.receipt_sha256,
        }
        path = self.path / probe.target.isoformat() / "checks" / f"{digest(check)}.json"
        if not path.exists():
            write_json(path, check)
        return UnchangedCheck(receipt, parse_timestamp(check["attemptedAt"]))

    def receipts(self, window_days: int) -> dict[date, list[Receipt]]:
        """Read v1 pilot receipts in the window ending on the newest pilot day."""
        directories = {}
        for directory in self.path.iterdir():
            if directory.is_dir():
                try:
                    day = parse_iso_date(directory.name)
                except ValueError:
                    continue
                directories[day] = directory

        days = {}
        latest = None
        for day in sorted(directories, reverse=True):
            if latest is not None and (latest - day).days >= window_days:
                break
            receipts = [receipt for receipt in self._read_day(day) if receipt.schema_version == 1]
            if receipts:
                if latest is None:
                    latest = day
                days[day] = receipts
        return dict(sorted(days.items()))
