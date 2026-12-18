"""Move archived captures and Pages bundles between ephemeral Actions runners."""

import argparse
import fcntl
import os
import re
import shutil
import subprocess
import stat
import sys
from collections import defaultdict
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from hashlib import sha256
from io import BytesIO, SEEK_CUR, SEEK_END, SEEK_SET
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile, ZipInfo
from zlib import error as ZlibError

from pipeline.archive import Archive, Receipt, read_raw, write_json
from pipeline.codec import IST, ROOT, decode, digest, encode, parse_iso_date, parse_timestamp, read_json, timestamp, utc_now
from pipeline.collect import CaptureError
from pipeline.coverage import Coverage
from pipeline.publish import publish, record_failure
from pipeline.v2 import validation as v2
from pipeline.v2.comparison import DRAFT_ID
from pipeline.v2.history import ByteTotals
from scripts.regions.withdrawals import WITHDRAWAL_LIST, photo_hashes, read_withdrawals

VERSION = Path("data/v1")
HASH = r"[0-9a-f]{64}"
ARCHIVE_ASSET = re.compile(rf"(\d{{4}}-\d{{2}}-\d{{2}})-(?:({HASH})\.json\.gz|capture-({HASH})\.json)")
BUNDLE_ASSET = re.compile(r"bundle-(\d{4}-\d{2})-\d+-\d+\.zip")
ARCHIVE_TAG = re.compile(r"data-archive-\d{4}-\d{2}")
V2 = Path("data/v2")
ID = r"[a-z0-9][a-z0-9_-]*"
PILOT_ID = r"[\w-]+"
V1_SHARD = (
    r"(?:manifest|catalogue|rules|health|market-crop-reports|quote-observations"
    rf"|(?:markets|routes)/{PILOT_ID}|quotes/{PILOT_ID}/{PILOT_ID}"
    rf"|history/{PILOT_ID}/{PILOT_ID}/{PILOT_ID}|comparison/{PILOT_ID}/(?:markets|quotes/{PILOT_ID}))"
    r"\.json|boundaries\.(?:geo)?json"
)
V2_SHARD = (
    r"(?:manifest|catalogue|health|geography/anchors"
    rf"|(?:states|districts|health)/{ID}|quotes/{ID}/{ID}"
    rf"|gross/{ID}/index|(?:history|gross)/{ID}/{ID}/{ID})\.json"
)
DATA_FILES = {
    version: re.compile(rf"data/{version}/(?:latest\.json|health\.json|r/({HASH})/(?:{shard}))")
    for version, shard in (("v1", V1_SHARD), ("v2", V2_SHARD))
}
SHELL_FILE = re.compile(r"(?:index\.html|sw\.js|manifest\.webmanifest|favicon\.svg|apple-touch-icon\.png|icon-(?:192|512|maskable-512)\.png|"
                       r"font-licenses/(?:anek|noto-sans)-devanagari\.txt|assets/[a-zA-Z0-9_-]+\.(?:js|css|woff2|svg|png))")
OPTIONAL_INVENTORY = "optional-assets.json"
OPTIONAL_MARKER = re.compile(rb"^// Optional assets SHA-256: ([0-9a-f]{64})$", re.M)
WORKER_VERSION = re.compile(rb'^const version = "[0-9a-f]{16}"$', re.M)
REGIONAL_MANIFEST = "regions/manifest.json"
REGIONAL_FILE = re.compile(rf"regions/(?:art/{ID}-[0-9a-f]{{10}}\.svg|photo/{ID}-[0-9a-f]{{10}}\.jpg)")
OPTIONAL_CHUNK = re.compile(
    r"assets/(?:(?:road-to-mandi|grain-in-hands|mandi-yard|crop-growing)-[a-zA-Z0-9_-]+\.svg"
    r"|(?:RegionArt|ImageCredits|region-manifest|Scene)-[a-zA-Z0-9_-]+\.js"
    r"|RegionArt-[a-zA-Z0-9_-]+\.css)"
)
PAIR_ASSET = re.compile(rf"pages-(\d{{4}}-\d{{2}})-({HASH})\.zip")
# Read the earlier attempt-suffixed names as decisions of the original run.
PROMOTION_EVENT = re.compile(r"promotion-(\d+)(?:-\d+)?\.json")
INVENTORY = "bundle-inventory.json"
DEPLOYMENT_FILES = VERSION / "deployment-files.json"
RETENTION = VERSION / "retention.json"
SITE_LIMIT = 600 * 1024 * 1024
# Build and deployment jobs are each bounded at 15 minutes. The final preflight rejects
# a delayed environment approval that would put the rollout outside this interval.
ROLLOUT_WINDOW = timedelta(minutes=30)
SHELL_RETENTION = timedelta(hours=48)


def gh(*args: str) -> bytes:
    return subprocess.check_output(["gh", *args])


def pages(endpoint: str) -> list[dict]:
    return [item for page in decode(gh("api", "--paginate", "--slurp", f"{endpoint}?per_page=100"))
            for item in page]


def verify_archive_day(directory: Path, paths: list[Path], receipts: list[Receipt]) -> None:
    by_raw: dict[str, list[Receipt]] = {}
    for receipt in receipts:
        by_raw.setdefault(receipt.raw_path.name, []).append(receipt)
    if by_raw.keys() - {path.name for path in paths}:
        raise ValueError(f"Missing raw asset for archive day {directory.name}")
    for path in paths:
        records = read_raw(path)
        for receipt in by_raw.get(path.name, []):
            receipt.validate_records(records)


class ReleaseDirectoryReader:
    """Seekable view used only for the ZIP central directory of a pre-inventory public asset."""

    def __init__(self, url: str, size: int):
        self.url = url
        self.size = size
        self.position = 0

    def tell(self):
        return self.position

    def seek(self, offset, whence=SEEK_SET):
        self.position = {SEEK_SET: 0, SEEK_CUR: self.position, SEEK_END: self.size}[whence] + offset
        if self.position < 0:
            raise OSError("Invalid ZIP directory offset")
        return self.position

    def read(self, size=-1):
        start = self.position
        end = self.size if size < 0 else min(start + size, self.size)
        if end <= start:
            return b""
        request = Request(self.url, headers={"Range": f"bytes={start}-{end - 1}", "Accept-Encoding": "identity"})
        with urlopen(request, timeout=20) as response:
            if response.status != 206 or response.headers.get("Content-Range") != f"bytes {start}-{end - 1}/{self.size}":
                raise ValueError("Legacy Release ZIP directory range unavailable")
            data = response.read(end - start + 1)
        if len(data) != end - start:
            raise ValueError("Incomplete legacy Release ZIP directory")
        self.position = end
        return data


class Releases:
    def __init__(self):
        self.repo = os.environ["GITHUB_REPOSITORY"]
        self.endpoint = f"repos/{self.repo}/releases"
        self.releases = {row["tag_name"]: row["id"] for row in pages(self.endpoint)
                         if not row["draft"] and ARCHIVE_TAG.fullmatch(row["tag_name"])}
        self.asset_lists: dict[str, dict[str, dict]] = {}

    def assets(self, tag: str) -> dict[str, dict]:
        if tag not in self.asset_lists:
            self.asset_lists[tag] = ({asset["name"]: asset for asset in
                                      pages(f"{self.endpoint}/{self.releases[tag]}/assets")}
                                     if tag in self.releases else {})
        return self.asset_lists[tag]

    def upload(self, tag: str, files: list[Path]) -> None:
        if tag not in self.releases:
            try:
                gh("release", "create", tag, "--repo", self.repo, "--target", "main", "--latest=false",
                   "--title", f"Mandi Pulse data {tag[-7:]}", "--notes",
                   "Dated capture records, receipts and public Pages bundles for Mandi Pulse.")
            except subprocess.CalledProcessError:
                # Capture and Pages have separate queues. The other writer may have opened the month.
                current = decode(gh("api", f"{self.endpoint}/tags/{tag}"))
                if current.get("draft") or current.get("tag_name") != tag:
                    raise
                self.releases[tag] = current["id"]
                self.asset_lists.pop(tag, None)
            else:
                self.releases[tag] = decode(gh("api", f"{self.endpoint}/tags/{tag}"))["id"]
                self.asset_lists[tag] = {}
        existing = self.assets(tag)
        missing = []
        for path in files:
            asset = existing.get(path.name)
            if asset and asset["state"] == "uploaded":
                if asset.get("digest") != "sha256:" + sha256(path.read_bytes()).hexdigest():
                    self.verify_existing(asset, path)
                continue
            if asset:
                gh("api", "--method", "DELETE", f"{self.endpoint}/assets/{asset['id']}")
            missing.append(str(path))
        if missing:
            gh("release", "upload", tag, "--repo", self.repo, *missing)
            self.asset_lists.pop(tag, None)

    def verify_existing(self, asset: dict, path: Path) -> None:
        match = ARCHIVE_ASSET.fullmatch(path.name)
        if not match:
            with TemporaryDirectory(dir=path.parent) as directory:
                stored = Path(directory) / path.name
                self.download(asset, stored)
                if PAIR_ASSET.fullmatch(path.name):
                    # The content address identifies the inventory across ZIP encoder versions.
                    unpack(stored, Path(directory) / "verified", pair=path.name)
                elif stored.read_bytes() != path.read_bytes():
                    raise ValueError(f"Existing release asset differs: {path.name}")
            return
        with TemporaryDirectory(dir=path.parent) as directory:
            existing = Path(directory) / (f"{match[2]}.json.gz" if match[2] else path.name)
            self.download(asset, existing)
            if match[2]:
                # A runner can recompress the same canonical rows into different gzip bytes.
                read_raw(existing)
            elif existing.read_bytes() != path.read_bytes():
                raise ValueError(f"Existing release asset differs: {path.name}")

    def download(self, asset: dict, destination: Path) -> None:
        content = gh("api", f"{self.endpoint}/assets/{asset['id']}", "-H", "Accept: application/octet-stream")
        if (len(content) != asset["size"] or
                asset.get("digest") not in (None, "sha256:" + sha256(content).hexdigest())):
            raise ValueError(f"Release asset failed verification: {asset['name']}")
        if asset.get("digest") is None and BUNDLE_ASSET.fullmatch(asset["name"]):
            # A pre-carry capture has neither a content-addressed ZIP name nor the
            # receipts needed to verify its historical revision ID from public files.
            with ZipFile(BytesIO(content)) as archive:
                names = archive.NameToInfo
                if any(name.removesuffix("manifest.json") + "quote-observations.json" not in names
                       for name in names if name.startswith("data/v1/r/") and name.endswith("/manifest.json")):
                    raise ValueError("Missing Release checksum for pre-carry pilot archive")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)

    def bundles(self, name: str = "") -> Iterator[dict]:
        match = BUNDLE_ASSET.fullmatch(name)
        if name and not match:
            raise ValueError("Expected a bundle asset name from GitHub Releases")
        tags = [f"data-archive-{match[1]}"] if match else sorted(self.releases, reverse=True)
        for tag in tags:
            bundles = [asset for filename, asset in self.assets(tag).items()
                       if asset["state"] == "uploaded" and BUNDLE_ASSET.fullmatch(filename)
                       and (not name or filename == name)]
            yield from sorted(bundles, key=lambda asset: (asset["created_at"], asset["id"]), reverse=True)

    def lists_pilot(self, asset: dict, release: str) -> bool:
        month = BUNDLE_ASSET.fullmatch(asset["name"])[1]
        url = f"https://github.com/{self.repo}/releases/download/data-archive-{month}/{asset['name']}"
        with ZipFile(ReleaseDirectoryReader(url, asset["size"])) as directory:
            return f"data/v1/r/{release}/manifest.json" in directory.NameToInfo

    def restore_bundle(self, site: Path, asset: dict) -> None:
        site.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=site.parent) as directory:
            archive = Path(directory) / "bundle.zip"
            self.download(asset, archive)
            unpack(archive, site)

    def promotion_pin(self, requested="", clear=False):
        """Serialized workflow commands append durable operator decisions before building."""
        if requested and (clear or not PAIR_ASSET.fullmatch(requested)):
            raise ValueError("Choose one known-good Pages pair or clear the rollback pin")
        events = [(int(match[1]), asset["id"], asset) for tag in self.releases
                  for name, asset in self.assets(tag).items()
                  if (match := PROMOTION_EVENT.fullmatch(name)) and asset["state"] == "uploaded"]
        latest = max(events, key=lambda event: event[:2], default=None)
        if requested or clear:
            run = os.environ["GITHUB_RUN_ID"]
            if not run.isdigit():
                raise ValueError("Invalid deployment run identifier")
            if latest is None or int(run) > latest[0]:
                if requested:
                    tag = f"data-archive-{PAIR_ASSET.fullmatch(requested)[1]}"
                    if self.assets(tag).get(requested, {}).get("state") != "uploaded":
                        raise ValueError("Requested Pages pair is unavailable")
                month = utc_now().astimezone(IST).strftime("%Y-%m")
                with TemporaryDirectory() as directory:
                    event = Path(directory) / f"promotion-{run}.json"
                    write_json(event, {"pin": requested})
                    self.upload(f"data-archive-{month}", [event])
                return requested
        if latest is None:
            return ""
        with TemporaryDirectory() as directory:
            event = Path(directory) / "promotion.json"
            self.download(latest[2], event)
            pin = read_json(event)["pin"]
            if pin != "" and not PAIR_ASSET.fullmatch(pin):
                raise ValueError("Invalid persisted promotion decision")
            return pin

    def get_bundle(self, site: Path, name: str) -> None:
        selected = next(self.bundles(name), None)
        if selected:
            self.restore_bundle(site, selected)
            if name:
                health_path = site / VERSION / "health.json"
                write_json(health_path, {**read_json(health_path), "deploymentNote": "operator_rollback"})
            print(f"Restored {selected['name']}")
            return
        if name:
            raise ValueError("Requested bundle is unavailable")

    def restore_archive(self, archive: Path, site: Path, target: date) -> None:
        last = parse_iso_date(read_json(site / VERSION / "latest.json")["arrivalDate"])
        archive.mkdir(parents=True, exist_ok=True)
        latest = max(last, target)
        days = {latest - timedelta(days=offset) for offset in range(30)} | {target}
        with (TemporaryDirectory(prefix=".restore-", dir=archive) as temporary,
              ThreadPoolExecutor(max_workers=6) as pool):
            staging = Path(temporary)
            raw_transfers, receipt_transfers = [], []
            for tag in sorted({f"data-archive-{day:%Y-%m}" for day in days}):
                for name, asset in self.assets(tag).items():
                    match = ARCHIVE_ASSET.fullmatch(name)
                    if not match or asset["state"] != "uploaded" or parse_iso_date(match[1]) not in days:
                        continue
                    day, raw_hash, receipt_hash = match.groups()
                    if tag != f"data-archive-{day[:7]}":
                        raise ValueError(f"Archive asset in wrong arrival month: {name}")
                    relative = (Path(day) / f"{raw_hash}.json.gz" if raw_hash else
                                Path(day) / "captures" / f"{receipt_hash}.json")
                    if not (archive / relative).exists():
                        transfers = raw_transfers if raw_hash else receipt_transfers
                        transfers.append((asset, staging / relative))
            list(pool.map(lambda transfer: self.download(*transfer), receipt_transfers))
            receipts_by_day = {
                day: [Receipt.read(archive / str(day), path)
                      for root in (archive, staging) for path in (root / str(day) / "captures").glob("*.json")]
                for day in sorted(days)
            }
            list(pool.map(lambda transfer: self.download(*transfer), raw_transfers))
            for day, receipts in receipts_by_day.items():
                raw_paths = [path for root in (archive, staging) for path in (root / str(day)).glob("*.json.gz")]
                verify_archive_day(archive / str(day), raw_paths, receipts)
            # Materialize only verified files, keeping receipt paths invisible until their rows exist.
            for _, path in raw_transfers + receipt_transfers:
                destination = archive / path.relative_to(staging)
                destination.parent.mkdir(parents=True, exist_ok=True)
                path.replace(destination)

    def prepare_deployment(self, site: Path, pages_url: str, **options) -> bool:
        def served(path: Path):
            request = Request(f"{pages_url.rstrip('/')}/{path}?deployment={uuid4().hex}",
                              headers={"Cache-Control": "no-cache"})
            try:
                with urlopen(request, timeout=20) as response:
                    raw = response.read()
                    return decode(raw) if path.parts[0] == "data" else raw
            except HTTPError as error:
                error.close()
                if error.code != 404:
                    raise
                return None

        return assemble(self, site, served, **options)

    def save(self, archive: Path, site: Path, previous: Path, bundle_name: str, *, v2_stage: Path | None = None) -> None:
        match = BUNDLE_ASSET.fullmatch(bundle_name)
        if not match:
            raise ValueError("Invalid bundle asset name")
        with TemporaryDirectory(dir=site.parent) as directory:
            staging = Path(directory)
            bundle = staging / bundle_name
            pack(site, previous, bundle, v2_stage=v2_stage)
            by_month: dict[str, tuple[list[Path], list[Path]]] = {}
            for day in sorted(archive.iterdir()):
                if day.name.startswith(".restore-") or not day.is_dir():
                    continue
                tag = f"data-archive-{parse_iso_date(day.name):%Y-%m}"
                raw, receipts = by_month.setdefault(tag, ([], []))
                raw_paths = sorted(day.glob("*.json.gz"))
                receipt_paths = sorted((day / "captures").glob("*.json"))
                verify_archive_day(day, raw_paths, [Receipt.read(day, path) for path in receipt_paths])
                for paths, prefix, files in ((raw_paths, day.name, raw),
                                             (receipt_paths, f"{day.name}-capture", receipts)):
                    for path in paths:
                        destination = staging / f"{prefix}-{path.name}"
                        shutil.copyfile(path, destination)
                        files.append(destination)
            # Commit the raw assets before their receipts so readers can resolve every receipt.
            for batch in (0, 1):
                for tag, batches in by_month.items():
                    files = batches[batch]
                    if files:
                        self.upload(tag, files)
            self.upload(f"data-archive-{match[1]}", [bundle])
            print(f"Stored {bundle_name}")
            health = read_json(site / VERSION / "health.json")
            print(f"Attempt {health['targetDate']}: {health['status']}; next slot {health['nextAttemptAt']}")


def recover(archive: Path, site: Path, target: date) -> None:
    if not archive.is_dir():
        raise ValueError(f"No archived live capture receipt for {target}")
    with (archive / ".run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        stored = Archive(archive)
        receipt = max((item for item in stored.complete_receipts(target)
                       if item.schema_version == 1 and not item.is_seed),
                      key=lambda item: (item.fetched_at, item.receipt_sha256), default=None)
        if receipt is None:
            raise ValueError(f"No archived live capture receipt for {target}")
        coverage = Coverage(ROOT)
        receipt.screened(coverage)
        publish(stored, site, coverage, receipt.fetched_at, receipt)


def inventory(root: Path, paths) -> dict[str, str]:
    return {path.relative_to(root).as_posix(): sha256(path.read_bytes()).hexdigest() for path in paths}


def regular_files(root: Path) -> Iterator[Path]:
    if root.is_symlink():
        raise ValueError("Unexpected symlink in public bundle")
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise ValueError("Unexpected non-regular public object")
        if path.is_file():
            yield path


def release_ids(site: Path) -> dict[str, str]:
    data = site / "data"
    if data.is_symlink() or any(path.name not in DATA_FILES for path in data.iterdir()):
        raise ValueError("Unexpected data namespace")
    result = {}
    for schema in DATA_FILES:
        base = data / schema
        if not base.exists():
            continue
        entries = {"latest.json", "health.json", "r"}
        if schema == "v1":
            entries.update((DEPLOYMENT_FILES.name, RETENTION.name))
        if base.is_symlink() or any(p.name not in entries or p.is_symlink() for p in base.iterdir()):
            raise ValueError("Unexpected file in public bundle")
        if schema == "v2" and not (base / "latest.json").exists() and (site / RETENTION).is_file():
            record = read_json(site / RETENTION)
            withdrawn = {ref["id"] for ref in record.get("withdrawnV2", [])}
            if (withdrawn and schema not in record["chains"] and not (base / "health.json").exists()
                    and {p.name for p in (base / "r").iterdir()} == withdrawn):
                continue
        result[schema] = read_json(base / "latest.json")["releaseId"]
    return result


def revision_root(site: Path, schema: str, release: str) -> Path:
    if schema not in DATA_FILES or not re.fullmatch(HASH, release):
        raise ValueError("Invalid schema or release ID")
    return site / "data" / schema / "r" / release


def check_pilot(site: Path, root: Path, release: str) -> None:
    pointer = read_json(root / "manifest.json")
    catalogue = read_json(root / "catalogue.json")
    health = read_json(root / "health.json")
    base = root.relative_to(site).as_posix() + "/"
    if (pointer["basePath"] != base or pointer["cataloguePath"] != base + "catalogue.json"
            or health["lastComplete"]["releaseId"] != release):
        raise ValueError("Public manifest and release disagree")
    boundary = catalogue.get("boundaryPath", "boundaries.geojson")
    if boundary not in ("boundaries.json", "boundaries.geojson") or catalogue.get("rulesPath", "rules.json") != "rules.json":
        raise ValueError("Invalid pilot catalogue reference")
    required = {"rules.json", boundary, "catalogue.json", "health.json", "manifest.json"}
    for state in catalogue["states"]:
        required.add(f"markets/{state['id']}.json")
    for row in health["coverage"]:
        required.add(f"quotes/{row['stateId']}/{row['cropId']}.json")
    for district in catalogue["districts"]:
        key = district["id"]
        required.add(f"routes/{key}.json")
        if catalogue.get("districtComparisons"):
            required.add(f"comparison/{key}/markets.json")
            required.update(f"comparison/{key}/quotes/{row['cropId']}.json" for row in health["coverage"]
                            if row["stateId"] == district["stateId"])
    shards = {}
    for path in regular_files(root):
        relative = path.relative_to(root).as_posix()
        if not DATA_FILES["v1"].fullmatch(base + relative):
            raise ValueError("Unexpected file in public bundle")
        body = read_json(path)
        if type(body["schemaVersion"]) is not int or body["schemaVersion"] != 1 or body["releaseId"] != release:
            raise ValueError(f"Wrong release ID or schema in {relative}")
        parts = relative.removesuffix(".json").split("/")
        fields = {"history": ("stateId", "cropId", "marketId"), "quotes": ("stateId", "cropId"),
                  "routes": ("districtId",), "comparison": ("districtId",)}.get(parts[0], ())
        if any(body[field] != value for field, value in zip(fields, parts[1:])) or (
                parts[0] == "comparison" and len(parts) == 4 and body["cropId"] != parts[3]):
            raise ValueError(f"Wrong pilot shard scope in {relative}")
        if relative not in ("health.json", "manifest.json"):
            shards[relative] = {k: v for k, v in body.items() if k not in ("releaseId", "schemaVersion")}
        required.discard(relative)
    if required:
        raise ValueError(f"Missing pilot object {min(required)}")
    # Pre-carry IDs also hashed receipt metadata stored outside the public ZIP.
    # That format relies on archive integrity, shard scopes and immutable provenance
    # links. A carry-forward health or shard field requires the modern content hash.
    if ("quote-observations.json" not in shards and "carriedForwardQuotes" not in health
            and "rankableMandis" not in catalogue.get("defaults", {})
            and not any("availableCropIds" in body or "carriedQuotes" in body for body in shards.values())
            and health.get("qualityReleaseId") == health.get("coverageReleaseId") == release
            and re.fullmatch(HASH, pointer.get("captureSha256", ""))
            and catalogue.get("configRevision") == pointer["configRevision"]
            and all(health["lastComplete"].get(k) == pointer.get(k)
                    for k in ("arrivalDate", "fetchedAt", "captureKind"))):
        return
    # Rebuild the pilot writer's content identity. This also detects omitted sparse histories
    # and recovery objects before a new inventory could bless a partial tree.
    provenance = {k: v for k, v in pointer.items() if k not in ("schemaVersion", "releaseId", "basePath", "cataloguePath")}
    complete = {k: v for k, v in health.items() if k not in (
        "releaseId", "lastComplete", "qualityReleaseId", "coverageReleaseId", "carriedForwardQuotes")}
    if digest([1, provenance, complete, shards]) != release:
        raise ValueError("Pilot immutable content differs from release ID")


def check_revision(site: Path, schema: str, release: str, active: bool) -> None:
    root = revision_root(site, schema, release)
    if not (root / "manifest.json").is_file():
        raise ValueError(f"Missing retained release {release}")
    if schema == "v1":
        check_pilot(site, root, release)
    else:
        files = {}
        for path in regular_files(root):
            key = path.relative_to(site).as_posix()
            if not DATA_FILES[schema].fullmatch(key):
                raise ValueError("Unexpected file in public bundle")
            files[key] = path.read_bytes()
        files[v2.LATEST] = (site / v2.LATEST if active else root / "manifest.json").read_bytes()
        if active:
            files[v2.HEALTH] = (site / v2.HEALTH).read_bytes()
        else:
            # Immutable coverage can exceed the stable-health cap. Reconstruct the small fallback.
            snapshot = read_json(root / "health.json")
            files[v2.HEALTH] = encode({k: snapshot[k] for k in (
                "schemaVersion", "lastComplete", "dueSlot", "feeds", "incidents")})
        v2.validate_bundle(files)
        # Invert MP-42's final stamping step. A stable-health update may never rewrite
        # an immutable object under an already advertised release ID.
        base = root.relative_to(site).as_posix() + "/"
        draft = {}
        stamp = f'"releaseId":"{release}"'.encode()
        draft_stamp = f'"releaseId":"{DRAFT_ID}"'.encode()
        for name, raw in files.items():
            if name.startswith(base):
                body = raw.replace(stamp, draft_stamp)
                if name == base + "manifest.json":
                    body = body.replace(base.encode(), f"data/v2/r/{DRAFT_ID}/".encode())
                draft[name[len(base):]] = sha256(body).hexdigest()
        if digest(draft) != release:
            raise ValueError("V2 immutable content differs from release ID")


def validate(site: Path) -> str:
    releases = release_ids(site)
    for schema, release in releases.items():
        root = revision_root(site, schema, release)
        base = site / "data" / schema
        pointer = read_json(base / "latest.json")
        health = read_json(base / "health.json")
        complete = health["lastComplete"]
        if ((root / "manifest.json").read_bytes() != (base / "latest.json").read_bytes()
                or type(health["schemaVersion"]) is not int or health["schemaVersion"] != int(schema[1])
                or any(complete.get(key) != pointer.get(key)
                       for key in ("releaseId", "arrivalDate", "fetchedAt", "captureKind"))):
            raise ValueError("Public manifest and release disagree")
        check_revision(site, schema, release, True)
    return releases["v1"]


def allowed(name: str, shell: bool = False) -> bool:
    return any(pattern.fullmatch(name) for pattern in DATA_FILES.values()) or (shell and SHELL_FILE.fullmatch(name))


def optional_asset(name: str) -> bool:
    return name in ("favicon.svg", REGIONAL_MANIFEST) or bool(REGIONAL_FILE.fullmatch(name) or OPTIONAL_CHUNK.fullmatch(name))


def write_bundle(root: Path, bundle: Path, hashes: dict[str, str]) -> None:
    with ZipFile(bundle, "w") as output:
        for name, checksum in sorted(hashes.items()):
            raw = (root / name).read_bytes()
            if sha256(raw).hexdigest() != checksum:
                raise ValueError(f"Bundle changed during assembly: {name}")
            output.writestr(ZipInfo(name), raw, compress_type=ZIP_DEFLATED)
        output.writestr(ZipInfo(INVENTORY), encode({"version": 1, "files": hashes}), compress_type=ZIP_DEFLATED)


def pack(site: Path, previous: Path, bundle: Path, *, v2_stage: Path | None = None) -> None:
    list(regular_files(site / "data"))
    if v2_stage is not None:
        # MP-42 returns a separate site-shaped stage. Combine only its v2 tree with the pilot.
        with TemporaryDirectory(dir=bundle.parent) as directory:
            combined = Path(directory)
            for source, prefix in ((site, VERSION), (v2_stage, V2)):
                list(regular_files(source / prefix))
                shutil.copytree(source / prefix, combined / prefix)
            pack(combined, previous, bundle)
        return
    validate(site)
    selected = []
    for schema, active in release_ids(site).items():
        base = site / "data" / schema
        selected.extend([base / "latest.json", base / "health.json"])
        keep = {active}
        if schema == "v1":
            prior_root = previous / VERSION
            prior = read_json(prior_root / "latest.json")["releaseId"]
            keep = ({active, prior} if active != prior else {path.name for path in (prior_root / "r").iterdir()})
            if len(keep) > 2:
                raise ValueError("Expected at most two stored pilot releases")
        for release in sorted(keep):
            if release != active:
                check_revision(site, schema, release, False)
            selected.extend(regular_files(revision_root(site, schema, release)))
    write_bundle(site, bundle, inventory(site, selected))


def unpack(bundle: Path, site: Path, *, pair: str | None = None, require_shell: bool = False) -> dict[str, str]:
    if pair is not None and not PAIR_ASSET.fullmatch(pair):
        raise ValueError("Invalid Pages pair name")
    site.parent.mkdir(parents=True, exist_ok=True)
    with (TemporaryDirectory(dir=site.parent) as directory, ZipFile(bundle) as source,
          report_failed_assembly(Path(directory), site)):
        staged = Path(directory)
        names = source.namelist()
        if len(set(names)) != len(names) or any(
            name != INVENTORY and not allowed(name, pair is not None)
            and not (pair and (name == OPTIONAL_INVENTORY or optional_asset(name))) for name in names
        ) or any(stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG) for info in source.infolist()):
            raise ValueError("Unexpected file in public bundle")
        if sum(item.file_size for item in source.infolist() if item.filename != INVENTORY) > 600 * v2.MIB:
            raise ValueError("Bulk archive payload exceeds 600 MiB")
        hashes = None
        if INVENTORY in names:
            metadata = decode(source.read(INVENTORY))
            hashes = metadata["files"]
            if (metadata["version"] != 1 or set(hashes) != set(names) - {INVENTORY}
                    or (pair and digest(hashes) != PAIR_ASSET.fullmatch(pair)[2])):
                raise ValueError("Bundle inventory mismatch or missing object")
        elif pair or any(name.startswith("data/v2/") for name in names):
            raise ValueError("Missing bundle inventory")
        # Pre-bridge v1 assets rely on the monthly asset checksum and pilot validation.
        verified = {}
        for name in names:
            if name == INVENTORY:
                continue
            raw = source.read(name)
            verified[name] = sha256(raw).hexdigest()
            if hashes is not None and verified[name] != hashes[name]:
                raise ValueError(f"Bundle digest mismatch: {name}")
            destination = staged / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(raw)
        validate(staged)
        if pair:
            shell_inventory(staged, require_shell)
        for schema, active in release_ids(staged).items():
            roots = list((staged / "data" / schema / "r").iterdir())
            if (pair and len(roots) != 1) or (schema == "v1" and len(roots) > 2):
                raise ValueError("Unexpected release count in stored bundle inventory")
            for root in roots:
                if root.name != active:
                    check_revision(staged, schema, root.name, False)
        if site.exists() and not pair:
            # Preserve shell files when refreshing an existing data workspace.
            for path in regular_files(site):
                relative = path.relative_to(site)
                if relative.parts[:2] not in (VERSION.parts, V2.parts):
                    copy_object(path, staged / relative)
        install_site(staged, site)
        return verified


def install_site(staged: Path, site: Path) -> None:
    if not site.exists():
        staged.rename(site)
        return
    with TemporaryDirectory(dir=site.parent) as directory:
        previous = Path(directory) / "previous"
        site.rename(previous)
        try:
            staged.rename(site)
        except OSError:
            previous.rename(site)
            raise


class BundleCache:
    """Resolve each monthly bulk asset once, including when several pins share it."""

    def __init__(self, storage, temporary, *, require_shell=False):
        self.require_shell = require_shell
        self.storage = storage
        self.root = temporary
        self.roots = {}
        self.inventories = {}

    def restore(self, name):
        if name not in self.roots:
            pair = PAIR_ASSET.fullmatch(name)
            match = pair or BUNDLE_ASSET.fullmatch(name)
            if not match:
                raise ValueError("Invalid retained bundle name")
            asset = self.storage.assets(f"data-archive-{match[1]}").get(name)
            if not asset or asset["state"] != "uploaded":
                raise ValueError(f"Missing retained bundle {name}")
            path = self.root / name
            destination = self.root / name[:-4]
            self.storage.download(asset, path)
            self.inventories[name] = unpack(path, destination, pair=name if pair else None, require_shell=self.require_shell)
            path.unlink()
            self.roots[name] = destination
        return self.roots[name]

    def legacy_ref(self, release, expected):
        # Only unindexed pre-bridge v1 Releases need discovery. All new records name the asset.
        for asset in self.storage.bundles():
            name = asset["name"]
            if name not in self.roots and not self.storage.lists_pilot(asset, release):
                continue
            site = self.restore(name)
            root = revision_root(site, "v1", release)
            if root.exists():
                paths = {p.relative_to(site).as_posix() for p in regular_files(root)}
                if expected and paths != set(expected):
                    raise ValueError("Legacy release and deployment file index disagree")
                return {"id": release, "asset": name}
        raise ValueError(f"Missing retained release {release}")


def deployment_base(served):
    for path in (RETENTION, DEPLOYMENT_FILES, VERSION / "latest.json"):
        record = served(path)
        if record is not None:
            return path, record
    return RETENTION, None


def check_served_pointers(served, origin):
    path, record = origin
    heads = {}
    if record is not None and path == RETENTION:
        chains = record["chains"]
        if ("v1" not in chains or chains.keys() - DATA_FILES.keys() or
                any(not 1 <= len(chain) <= 2 or len({ref["id"] for ref in chain}) != len(chain)
                    for chain in chains.values())):
            raise ValueError("Invalid per-schema deployment inventory")
        heads = {schema: chain[0]["id"] for schema, chain in chains.items()}
    elif record is not None:
        heads = {"v1": record["releaseId"]}
    for schema in DATA_FILES:
        pointer = served(Path("data") / schema / "latest.json")
        if schema not in heads:
            if pointer is not None:
                raise ValueError("Unexpected served pointer outside deployment inventory")
            continue
        head = heads[schema]
        if (not pointer or pointer["releaseId"] != head or pointer["schemaVersion"] != int(schema[1])
                or pointer["basePath"] != f"data/{schema}/r/{head}/"):
            raise ValueError("Served pointer and deployment inventory disagree")


def initial_chains(cache, site, origin, active):
    path, record = origin
    index = record if path == DEPLOYMENT_FILES else None
    if index is not None:
        files = index["releases"]
        live = index["releaseId"]
        if live not in files or len(files) > 2:
            raise ValueError("Invalid pilot deployment index")
        ids = [live, *(key for key in files if key != live)]
    else:
        pointer = record if path == VERSION / "latest.json" else None
        stored_previous = [p.name for p in (site / VERSION / "r").iterdir() if p.name != active]
        if len(stored_previous) > 1:
            raise ValueError("Invalid stored pilot predecessor inventory")
        ids = [pointer["releaseId"]] if pointer else []
        if not pointer or pointer["releaseId"] == active:
            ids.extend(stored_previous)
        files = {}
    refs = []
    for release in ids:
        root = revision_root(site, "v1", release)
        if release == active and root.exists():
            if files and set(files[release]) != {p.relative_to(site).as_posix() for p in regular_files(root)}:
                raise ValueError("Pilot release and deployment file index disagree")
            refs.append({"id": release, "asset": None})
        else:
            refs.append(cache.legacy_ref(release, files.get(release)))
    return {"v1": refs}


def next_chain(live, current):
    if not live:
        return [current]
    predecessor = live[1:2] if current["id"] == live[0]["id"] else live[:1]
    return [current, *predecessor]


def retention_plan(old, chains, pair, ids, pilot_key, now, pin, retire, freeze):
    active = {"asset": pair, "id": ids["v1"]}
    old_pilot = old.get("pilot", active)
    rollout_by = now + ROLLOUT_WINDOW
    pilot_changed = old.get("pilotKey") != pilot_key
    pilot = active if pilot_changed else old_pilot
    recent = [entry for entry in old.get("recent", []) if parse_timestamp(entry["until"]) >= now - timedelta(hours=48)]
    if pilot != old_pilot:
        history = [old_pilot, *old.get("chains", {}).get("v1", [])[1:]]
        recent.extend({**ref, "until": timestamp(rollout_by)} for ref in history)
    previous = {"v2": old.get("withdrawnV2", []), **chains}
    chains = {schema: next_chain(previous.get(schema, []), {"id": rid, "asset": pair})
              for schema, rid in ids.items()}
    bridge = old.get("bridge")
    if bridge or "v2" in ids:
        restart = pilot_changed or (pin and pin != old.get("pin")) or freeze != old.get("frozen", False)
        first = bridge is None or (bridge["retired"] and restart)
        if first or restart:
            # Use the next IST midnight as the start of fourteen complete calendar days.
            sunset = rollout_by.astimezone(IST).date() + timedelta(days=15)
            bridge = {"sunset": str(sunset), "pins": dict((bridge or {}).get("pins", {})), "retired": False}
        else:
            bridge = {**bridge, "pins": dict(bridge["pins"])}
        if not bridge["retired"]:
            pins = bridge["pins"]
            if first:
                for ref in [*recent, *old.get("chains", {}).get("v1", [])]:
                    pins[ref["asset"]] = ref["id"]
            for ref in [pilot, *chains["v1"]]:
                # A v2-only revision need not add another copy of the same pilot and shell.
                if ref["id"] not in pins.values() or ref == pilot:
                    pins[ref["asset"]] = ref["id"]
            if retire and freeze and now.astimezone(IST).date() >= parse_iso_date(bridge["sunset"]):
                bridge.update(retired=True, pins={})
    return {"format": 1, "pair": pair, "pin": pin, "chains": chains, "pilot": pilot,
            **({"withdrawnV2": previous["v2"]} if previous["v2"] and "v2" not in ids else {}),
            "pilotKey": pilot_key, "recent": recent, "bridge": bridge, "frozen": freeze,
            "trackedSince": old.get("trackedSince", timestamp(now))}


def precache_inventory(worker: bytes) -> dict[str, str]:
    lists = re.findall(rb"^const (?:shell|digests) = (\[.*\])$", worker, re.M)
    if len(lists) != 2:
        raise ValueError("Missing shell inventory in service worker")
    shell, digests = map(decode, lists)
    if (len(shell) != len(digests) or "index.html" not in shell or "sw.js" in shell
            or any(not isinstance(name, str) or not SHELL_FILE.fullmatch(name) for name in shell)
            or len(set(shell)) != len(shell)
            or any(not isinstance(checksum, str) or not re.fullmatch(HASH, checksum) for checksum in digests)):
        raise ValueError("Invalid service worker shell inventory")
    return dict(zip(shell, digests))


def optional_inventory(worker: bytes, raw: bytes | None) -> dict[str, str]:
    markers = OPTIONAL_MARKER.findall(worker)
    if not markers and raw is None:
        return {}  # Pairs created before optional shell assets were published separately.
    if len(markers) != 1 or raw is None or sha256(raw).hexdigest() != markers[0].decode():
        raise ValueError("Missing or incorrect optional asset inventory")
    value = decode(raw)
    if not isinstance(value, dict) or value.get("version") != 1 or not isinstance(value.get("files"), dict):
        raise ValueError("Invalid optional asset inventory")
    files = value["files"]
    if any(not optional_asset(name) or not valid_asset_digest(name, checksum) for name, checksum in files.items()):
        raise ValueError("Invalid optional asset path or filename hash")
    return files


def valid_asset_digest(name: str, checksum: str) -> bool:
    return (isinstance(checksum, str) and bool(re.fullmatch(HASH, checksum))
            and (not REGIONAL_FILE.fullmatch(name) or Path(name).stem.endswith("-" + checksum[:10])))


def regional_paths(raw: bytes) -> set[str]:
    manifest = decode(raw)
    if not isinstance(manifest, dict):
        raise ValueError("Invalid regional manifest")
    paths = {REGIONAL_MANIFEST}
    for state, entry in manifest.items():
        if not re.fullmatch(ID, state) or not isinstance(entry, dict) or "art" not in entry:
            raise ValueError("Invalid regional manifest entry")
        objects = [("art", "svg", entry["art"])]
        if "photo" in entry:
            objects.append(("photo", "jpg", entry["photo"]))
        if "photoSmall" in entry:
            small = entry["photoSmall"]
            if (not isinstance(small, dict) or "photo" not in entry or small.get("path") == entry["photo"]
                    or entry.get("width") != 1280 or small.get("width") != 640
                    or type(small.get("height")) is not int or type(entry.get("height")) is not int
                    or not 0 < small["height"] <= 640 or abs(small["height"] * 2 - entry["height"]) > 1):
                raise ValueError("Invalid regional photo variant")
            objects.append(("photo", "jpg", small.get("path")))
        for kind, extension, name in objects:
            if not isinstance(name, str) or not re.fullmatch(rf"regions/{kind}/{state}-[a-f0-9]{{10}}\.{extension}", name):
                raise ValueError("Invalid regional manifest path")
            paths.add(name)
    return paths


def is_withdrawn_photo(name: str, checksum: str, withdrawn: set[str]) -> bool:
    return name.startswith("regions/photo/") and checksum in withdrawn


def regional_photos(entry: dict) -> set[str]:
    paths = {entry["photo"]} if "photo" in entry else set()
    if "photoSmall" in entry:
        paths.add(entry["photoSmall"]["path"])
    return paths


def recorded_photo_groups(record: dict, withdrawn: set[str]) -> list[set[str]]:
    if "withdrawnPhotoGroups" not in record:
        return []  # Older records carry the flat blocklist only.
    groups = record["withdrawnPhotoGroups"]
    if not isinstance(groups, list):
        raise ValueError("Invalid withdrawn photo groups")
    groups = [photo_hashes(group) for group in groups]
    if (any(not group for group in groups) or set().union(*groups) != withdrawn
            or sum(map(len, groups)) != len(withdrawn)):
        raise ValueError("Invalid withdrawn photo groups")
    return groups


def recorded_photo_variants(record: dict) -> dict[str, list[list[str]]]:
    """Keep distinct [full, compact] pairs, including superseded encodings for a region."""
    variants = record.get("photoVariants", {})
    if not isinstance(variants, dict):
        raise ValueError("Invalid regional photo variants")
    result = {}
    for state, pairs in variants.items():
        if (not re.fullmatch(ID, state) or not isinstance(pairs, list) or not pairs
                or any(len(photo_hashes(pair)) != 2 for pair in pairs)):
            raise ValueError("Invalid regional photo variants")
        result[state] = list(pairs)
    return result


def remember_photo_variants(variants: dict, site: Path, verified: dict[str, str]) -> None:
    if REGIONAL_MANIFEST not in verified:
        return
    for state, entry in read_json(site / REGIONAL_MANIFEST).items():
        if "photoSmall" in entry:
            pair = [verified[entry["photo"]], verified[entry["photoSmall"]["path"]]]
            pairs = variants.setdefault(state, [])
            if pair not in pairs:
                pairs.append(pair)
                pairs.sort()


def resolve_photo_withdrawals(variants: dict, withdrawn: set[str], recorded: list[set[str]]) -> list[list[str]]:
    companions = defaultdict(set)
    for group in recorded:
        for checksum in group:
            companions[checksum].update(group - {checksum})
    for pairs in variants.values():
        for full, compact in pairs:
            companions[full].add(compact)
            companions[compact].add(full)

    groups = []
    remaining = set(withdrawn)
    while remaining:
        pending = [remaining.pop()]
        group = set(pending)
        while pending:
            linked = companions[pending.pop()] - group
            group.update(linked)
            pending.extend(linked)
        remaining.difference_update(group)
        groups.append(sorted(group))
    return sorted(groups)


def shell_inventory(site: Path, required: bool) -> dict[str, str]:
    paths = [path for path in regular_files(site) if path.relative_to(site).parts[0] != "data"]
    hashes = inventory(site, paths)
    if not hashes and not required:
        return hashes
    if any(not (SHELL_FILE.fullmatch(key) or key == OPTIONAL_INVENTORY or optional_asset(key)) for key in hashes):
        raise ValueError("Unexpected shell object")
    worker = (site / "sw.js").read_bytes()
    advertised = precache_inventory(worker)
    optional = optional_inventory(worker, (site / OPTIONAL_INVENTORY).read_bytes() if OPTIONAL_INVENTORY in hashes else None)
    if advertised.keys() & optional.keys():
        raise ValueError("Optional assets must stay outside the service worker precache")
    if any(hashes.get(name) != checksum for name, checksum in (advertised | optional).items()):
        raise ValueError("Missing or incorrect shell object")
    regional = {name for name in optional if name.startswith("regions/")}
    if regional and (REGIONAL_MANIFEST not in regional or
                     regional != regional_paths((site / REGIONAL_MANIFEST).read_bytes())):
        raise ValueError("Regional manifest differs from optional asset inventory")
    current = advertised | optional | {"sw.js": hashes["sw.js"]}
    if OPTIONAL_INVENTORY in hashes:
        current[OPTIONAL_INVENTORY] = hashes[OPTIONAL_INVENTORY]
    extra = hashes.keys() - current.keys()
    retention = site / RETENTION
    record = read_json(retention) if retention.is_file() else {}
    retained = record.get("retainedRegionAssets", {})
    withdrawn = photo_hashes(record.get("withdrawnPhotoHashes", []))
    if any(is_withdrawn_photo(name, checksum, withdrawn) for name, checksum in hashes.items()):
        raise ValueError("Withdrawn photo in assembled site")
    if not isinstance(retained, dict) or any(
        name not in extra or not REGIONAL_FILE.fullmatch(name)
        or not valid_asset_digest(name, checksum) or hashes.get(name) != checksum
        for name, checksum in retained.items()
    ):
        raise ValueError("Invalid retained regional asset inventory")
    if extra and (not retention.is_file() or any(not name.startswith("assets/") for name in extra - retained.keys())):
        raise ValueError("Unexpected object outside shell inventory")
    return current


def copy_shell(candidate: Path, output: Path, shell: dict[str, str], withdrawn: set[str]) -> dict[str, str]:
    blocked = {name for name, checksum in shell.items() if is_withdrawn_photo(name, checksum, withdrawn)}
    manifest = None
    if blocked:
        manifest = read_json(candidate / REGIONAL_MANIFEST)
        for state, entry in manifest.items():
            variants = regional_photos(entry)
            if blocked & variants:
                blocked.update(variants)
                manifest[state] = {key: entry[key] for key in ("art", "place") if key in entry}
    for name in shell:
        if name not in blocked:
            copy_object(candidate / name, output / name)
    if manifest is None:
        return shell

    # Archived pairs are immutable. Rebind the filtered manifest and worker in the new pair.
    manifest_path = output / REGIONAL_MANIFEST
    write_json(manifest_path, manifest)
    inventory_path = output / OPTIONAL_INVENTORY
    metadata = read_json(inventory_path)
    for name in blocked:
        del metadata["files"][name]
    metadata["files"][REGIONAL_MANIFEST] = sha256(manifest_path.read_bytes()).hexdigest()
    write_json(inventory_path, metadata)
    inventory_digest = sha256(inventory_path.read_bytes()).hexdigest().encode()
    worker_path = output / "sw.js"
    worker = worker_path.read_bytes()
    version = sha256(worker + inventory_digest).hexdigest()[:16].encode()
    worker = OPTIONAL_MARKER.sub(b"// Optional assets SHA-256: " + inventory_digest, worker)
    worker, replacements = WORKER_VERSION.subn(b'const version = "' + version + b'"', worker)
    if replacements != 1:
        raise ValueError("Missing worker version for photo withdrawal")
    worker_path.write_bytes(worker)
    return shell_inventory(output, True)


def recover_legacy_pair(cache, served, data_source, head, now):
    """Pair the worker's verified shell with the pilot revision restored in bulk."""
    site = cache.root / "legacy-site"
    site.mkdir()
    worker = served(Path("sw.js"))
    if worker is None:
        raise ValueError("Missing legacy shell service worker")
    files = precache_inventory(worker)
    if OPTIONAL_MARKER.search(worker):
        raw = served(Path(OPTIONAL_INVENTORY))
        files.update(optional_inventory(worker, raw))
        (site / OPTIONAL_INVENTORY).write_bytes(raw)
    for name, checksum in files.items():
        raw = served(Path(name))
        if raw is None or sha256(raw).hexdigest() != checksum:
            raise ValueError(f"Missing or incorrect legacy shell object: {name}")
        path = site / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    (site / "sw.js").write_bytes(worker)
    shell_inventory(site, True)
    source = cache.restore(head["asset"]) if head["asset"] else data_source
    rid = head["id"]
    shutil.copytree(revision_root(source, "v1", rid), revision_root(site, "v1", rid))
    for name in ("latest.json", "health.json"):
        path = VERSION / name
        value = served(path)
        if value is None:
            raise ValueError(f"Missing served pilot {name}")
        write_json(site / path, value)
    if validate(site) != rid:
        raise ValueError("Legacy pilot changed during shell recovery")
    hashes = inventory(site, regular_files(site))
    pair = f"pages-{now.astimezone(IST):%Y-%m}-{digest(hashes)}.zip"
    cache.roots[pair] = site
    cache.inventories[pair] = hashes
    return pair


def archived_legacy_shell(cache: BundleCache, old: dict) -> str:
    """Identify the first bridge record and verify the legacy pair it displaced."""
    # Release asset creation times have second precision.
    start = parse_timestamp(old["trackedSince"]).replace(microsecond=0)
    end = parse_timestamp(old["legacyAt"])
    assets = cache.storage.assets(f"data-archive-{start.astimezone(IST):%Y-%m}")
    # ZIPs can be reused from a failed attempt. Only the successful attempt's
    # record is bounded below by trackedSince. IDs break same-second ties.
    pairs = {}
    records = []
    for name, asset in assets.items():
        is_pair = PAIR_ASSET.fullmatch(name)
        if not (is_pair or re.fullmatch(rf"deployment-{HASH}\.json", name)):
            continue
        created = parse_timestamp(asset["created_at"])
        if asset["state"] != "uploaded" or created > end:
            continue
        order = (created, asset["id"])
        if is_pair:
            pairs[name] = order
        elif created >= start:
            records.append((order, name))

    # The first displaced pilot stays at the front of recent throughout the
    # legacy window. Until that first displacement, pilot is the initial pair.
    initial_pilot = old["recent"][0] if old["recent"] else old["pilot"]
    for record_order, record_name in sorted(records):
        path = cache.root / record_name
        cache.storage.download(assets[record_name], path)
        first = read_json(path)
        if record_name != f"deployment-{digest(first)}.json":
            raise ValueError("Invalid deployment record digest")
        if (first["trackedSince"] == old["trackedSince"] and first.get("legacyAt") == old["legacyAt"]
                and first["pair"] == initial_pilot["asset"] and first["recent"] == []
                and "recentShells" not in first):
            break
    else:
        raise ValueError("Missing first bridge record")

    pair = first["pair"]
    head, *predecessors = first["chains"]["v1"]
    if first["format"] != 1 or pair not in pairs or head["asset"] != pair:
        raise ValueError("First bridge record disagrees with upload")
    # A pilot change can link the legacy ZIP through the v1 predecessor even
    # when the old writer omitted previousShell.
    links = {ref["asset"] for ref in predecessors if PAIR_ASSET.fullmatch(ref["asset"])}
    if first.get("previousShell"):
        links.add(first["previousShell"])
    candidates = links
    if not candidates:
        preceding = {name: order for name, order in pairs.items() if name != pair and order < record_order}
        candidates = {name for name, (created, _) in preceding.items() if created >= start}
        if len(candidates) != 1:
            candidates = set(preceding)
    if len(candidates) != 1 or pair in candidates:
        raise ValueError("Missing or ambiguous legacy upload")
    legacy, = candidates
    if not PAIR_ASSET.fullmatch(legacy):
        raise ValueError("Invalid linked legacy pair")

    # Both content addresses commit to the full object inventories. Restore also
    # checks the worker's advertised hashes and the immutable pilot data.
    first_site = cache.restore(pair)
    if (release_ids(first_site)["v1"] != head["id"]
            or digest(shell_inventory(first_site, True)) != first["shellDigest"]):
        raise ValueError("First bridge pair disagrees with record")
    legacy_site = cache.restore(legacy)
    # If the pilot changed with the shell, the first chain also binds its
    # predecessor's revision to a particular archive.
    pilot_id = next((ref["id"] for ref in predecessors if ref["asset"] == legacy), head["id"])
    ids = release_ids(legacy_site)
    if ids != {"v1": pilot_id} or "sw.js" not in cache.inventories[legacy]:
        raise ValueError("Legacy pair disagrees with first bridge pilot")
    return legacy


def retained_shells(cache: BundleCache, old: dict, shell_digest: str, legacy_pair: str | None,
                    pair: str, now: datetime) -> tuple[list[dict[str, str]], str | None, str | None]:
    deadlines: dict[str, datetime] = {}
    previous = old.get("previousShell")
    deadline = now + ROLLOUT_WINDOW + SHELL_RETENTION

    def retain(asset: str, until: datetime) -> None:
        if not PAIR_ASSET.fullmatch(asset):
            raise ValueError("Invalid retained shell pair")
        deadlines[asset] = max(deadlines.get(asset, until), until)

    for row in old.get("recentShells", []):
        retain(row["asset"], parse_timestamp(row["until"]))
    if previous and "recentShells" not in old:
        # Old records didn't date the displacement. Start a conservative window
        # once, even if this deployment immediately displaces another shell.
        retain(previous, deadline)
    pending_until = None
    if old.get("legacyAt") and ("recentShells" not in old or old.get("legacyRecoveryUntil")):
        legacy_until = parse_timestamp(old["legacyAt"]) + SHELL_RETENTION
        if now < legacy_until:
            try:
                recovered = archived_legacy_shell(cache, old)
            except (ValueError, LookupError, TypeError, AttributeError, OSError, BadZipFile,
                    ZlibError, RuntimeError, EOFError, subprocess.CalledProcessError) as error:
                pending_until = timestamp(legacy_until)
                print(f"Skipping legacy shell recovery for {old['legacyAt']} ({type(error).__name__})")
            else:
                retain(recovered, legacy_until)
    if old and old.get("shellDigest") != shell_digest:
        previous = old["pair"]
        retain(previous, deadline)
    elif legacy_pair and legacy_pair != pair:
        retain(legacy_pair, deadline)
        if digest(shell_inventory(cache.roots[legacy_pair], True)) != shell_digest:
            previous = legacy_pair
    recent = [{"asset": asset, "until": timestamp(until)} for asset, until in sorted(deadlines.items())
              if asset == previous or now < until]
    return recent, previous, pending_until


def copy_object(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        if dest.read_bytes() != src.read_bytes():
            raise ValueError(f"Immutable object collision: {src.name}")
    else:
        shutil.copyfile(src, dest)


def site_budget(site: Path, *, enforce: bool = True, expected: dict[str, str] | None = None) -> ByteTotals:
    totals = defaultdict(ByteTotals)
    revisions = defaultdict(ByteTotals)
    errors = []
    missing = set(expected or {})
    for path in regular_files(site):
        parts = path.relative_to(site).parts
        raw = path.read_bytes()
        size = ByteTotals(1, len(raw), v2.gzip_bytes(raw))
        name = "/".join(parts)
        if expected is not None:
            missing.discard(name)
            if expected.get(name) != sha256(raw).hexdigest():
                errors.append(f"Unexpected object or digest mismatch: {name}")
        if parts[:2] == V2.parts:
            raw_limit, gzip_limit = v2.FILE_LIMITS.get(v2._family(name), (None, None))
            if (raw_limit is not None and size.raw_bytes > raw_limit
                    or gzip_limit is not None and size.gzip_bytes > gzip_limit):
                errors.append(f"{name} exceeds {raw_limit} raw / {gzip_limit} gzip byte limits")
        family = "shell"
        if parts[0] == "data":
            if len(parts) >= 5 and parts[2] == "r":
                revisions[parts[1], parts[3]] += size
                family = parts[1] + "/" + (v2._family("/".join(parts)) if parts[1] == "v2" else parts[4])
            else:
                family = "/".join(parts)
        totals[family] += size
    total = sum(totals.values(), ByteTotals())
    revision_rows = [(f"{schema} revision {release}", size) for (schema, release), size in sorted(revisions.items())]
    for family, size in [*sorted(totals.items()), *revision_rows, ("retained site", total)]:
        print(f"{family}: {size.files} files / {size.raw_bytes} raw / {size.gzip_bytes} gzip bytes")
    limit = v2.REVISION_LIMIT
    over = any(size.files > limit.files or size.raw_bytes > limit.raw_bytes or size.gzip_bytes > limit.gzip_bytes
               for size in revisions.values())
    if missing:
        errors.append(f"Missing assembled object: {min(missing)}")
    if total.raw_bytes > SITE_LIMIT or over:
        errors.append("Assembled bytes or file count exceed limit")
    if enforce and errors:
        raise ValueError("Release budget incident: " + "\n".join(errors))
    return total


def check_waterfalls(site, journeys):
    """Price the browser's complete foreground request lists using the bytes about to ship."""
    pointer = read_json(site / v2.LATEST)
    base = pointer["basePath"]
    expected = set(product(("en", "hi"), (320, 430), ("typical", "largest"), ("new", "saved")))
    errors = []
    for row in journeys:
        scenario = (row["language"], row["width"], row["selection"], row["user"])
        if scenario not in expected:
            raise ValueError("Unexpected or duplicate cold comparison scenario")
        expected.remove(scenario)
        paths = row["requests"]
        required = [v2.LATEST, v2.HEALTH, base + "catalogue.json", base + f"states/{row['state']}.json",
                    base + f"districts/{row['district']}.json", base + f"quotes/{row['state']}/{row['crop']}.json"]
        data = [name for name in paths if name.startswith("data/")]
        if (sorted(data) != sorted(required) or "index.html" not in paths
                or not any(name.endswith(".js") for name in paths)
                or not all(allowed(name, shell=True) or optional_asset(name) for name in paths)):
            raise ValueError(f"Incomplete or unexpected cold request waterfall for {scenario}")
        sizes = []
        for name in paths:
            raw = (site / name).read_bytes()
            size = len(raw) if name.endswith((".woff2", ".png", ".jpg")) else v2.gzip_bytes(raw)
            sizes.append(size)
            print(f"cold {scenario} {name} {size} bytes")
        if len(paths) > 20 or sum(sizes) > 150_000:
            errors.append(f"{scenario}: {len(paths)} requests, {sum(sizes)} bytes")
        data_bytes = sum(size for name, size in zip(paths, sizes) if name in data)
        if data_bytes > v2.MAX_FIRST_COMPARISON:
            errors.append(f"{scenario}: {data_bytes} gzip data bytes exceed {v2.MAX_FIRST_COMPARISON}")
    if expected or errors:
        raise ValueError(f"Cold comparison gate failed: {errors}, {len(expected)} missing scenarios")


def cold_gate(site: Path) -> None:
    gate = ROOT / "scripts/ci/nationwide-budget/check_deployment.py"
    if not gate.is_file():
        raise ValueError("Release budget incident: missing MP-49 cold first-comparison gate")
    with TemporaryDirectory() as directory:
        report = Path(directory) / "waterfalls.json"
        subprocess.run([sys.executable, str(gate), "--site", str(site), "--report", str(report)], check=True)
        check_waterfalls(site, read_json(report))


@contextmanager
def report_failed_assembly(staged, candidate):
    try:
        yield
    except (OSError, ValueError, KeyError, TypeError, BadZipFile, subprocess.CalledProcessError):
        print("Release budget incident. Available objects at failure:")
        site_budget(staged if staged.is_dir() else candidate, enforce=False)
        raise


def assemble(storage: Releases, site: Path, served, *, promote: bool = False, pin: str = "", freeze: bool = False,
             retire: bool = False, require_shell: bool = False, restore_capture: bool = False,
             now: datetime | None = None) -> bool:
    now = now or utc_now()
    origin = deployment_base(served)
    old = origin[1] if origin[0] == RETENTION else None
    if old is not None and old["format"] != 1:
        raise ValueError("Unsupported deployment record")
    check_served_pointers(served, origin)
    old = old or {}
    known_withdrawals = photo_hashes(old.get("withdrawnPhotoHashes", []))
    known_photo_groups = recorded_photo_groups(old, known_withdrawals)
    withdrawn = read_withdrawals(WITHDRAWAL_LIST) | known_withdrawals
    with (TemporaryDirectory(dir=site.parent) as temporary,
          report_failed_assembly(Path(temporary) / "assembled", site)):
        work = Path(temporary)
        cache = BundleCache(storage, work, require_shell=require_shell)
        if pin and not PAIR_ASSET.fullmatch(pin):
            raise ValueError("Rollback requires a shell and data pair")
        candidate = cache.restore(pin) if pin else site
        shell = shell_inventory(candidate, require_shell)
        data_source = candidate
        if restore_capture and not pin:
            capture = next(storage.bundles(), None)
            if capture:
                data_source = cache.restore(capture["name"])
            else:
                pilot = served(VERSION / "latest.json") if origin[1] is not None else None
                if origin[1] is not None and (not pilot or pilot.get("captureKind") != "seed"):
                    raise ValueError("Missing capture bundle for the served pilot. Seed bootstrap blocked.")
                from pipeline.__main__ import run
                data_source = work / "seed"
                run(date(2026, 11, 29), ROOT / "data/snapshots/2026-11-29.json", work / "archive",
                    data_source, seed=True)
                if pilot and pilot != read_json(data_source / VERSION / "latest.json"):
                    raise ValueError("Seed bootstrap disagrees with the served pilot")
        # Work beside the build. A rejected restore or gate never replaces it.
        output = work / "assembled"
        output.mkdir()
        ids = release_ids(data_source)
        chains = old.get("chains")
        legacy_pair = None
        if chains is None:
            chains = initial_chains(cache, data_source, origin, ids["v1"])
            if origin[1] is not None:
                head = chains["v1"][0]
                legacy_pair = recover_legacy_pair(cache, served, data_source, head, now)
                head["asset"] = legacy_pair
        variants = recorded_photo_variants(old)
        remember_photo_variants(variants, candidate, shell)
        if legacy_pair:
            remember_photo_variants(variants, cache.roots[legacy_pair], cache.inventories[legacy_pair])
        sources = {"v1": data_source}
        frozen_pair = None
        if freeze:
            frozen_pair = old.get("frozenPilotPair") or old.get("pin") or old.get("pair") or pin
            if not frozen_pair:
                raise ValueError("Cannot freeze an unrecorded pilot")
            if not pin:
                sources["v1"] = cache.restore(frozen_pair)
        if (promote or pin) and "v2" in ids:
            sources["v2"] = data_source
        elif promote and not pin:
            raise ValueError("Missing staged v2 release")
        elif not pin and chains.get("v2"):
            sources["v2"] = cache.restore(chains["v2"][0]["asset"])
        for schema, source in sources.items():
            prefix = Path("data") / schema
            for name in ("latest.json", "health.json"):
                copy_object(source / prefix / name, output / prefix / name)
            rid = read_json(output / prefix / "latest.json")["releaseId"]
            root = revision_root(source, schema, rid)
            if not root.is_dir():
                raise ValueError(f"Missing retained release {rid}")
            shutil.copytree(root, revision_root(output, schema, rid))
        health_path = output / VERSION / "health.json"
        health = read_json(health_path)
        if pin:
            write_json(health_path, {**health, "deploymentNote": "operator_rollback"})
        elif health.get("deploymentNote") == "operator_rollback":
            del health["deploymentNote"]
            write_json(health_path, health)
        ids = release_ids(output)
        validate(output)
        data_hashes = inventory(output, regular_files(output))
        while True:
            photo_groups = resolve_photo_withdrawals(variants, withdrawn, known_photo_groups)
            blocked = {checksum for group in photo_groups for checksum in group}
            staged_shell = work / "shell"
            staged_shell.mkdir()
            filtered = copy_shell(candidate, staged_shell, shell, blocked)
            hashes = data_hashes | filtered
            key = digest(hashes)
            pair = f"pages-{now.astimezone(IST):%Y-%m}-{key}.zip"
            if old and PAIR_ASSET.fullmatch(old["pair"])[2] == key:
                pair = old["pair"]
            pilot_key = digest({k: v for k, v in hashes.items()
                                if k in filtered or k in ("data/v1/latest.json", "data/v1/health.json")})
            bridge = old.get("bridge")
            expiry_due = (bridge and freeze and retire and not bridge["retired"]
                          and now.astimezone(IST).date() >= parse_iso_date(bridge["sunset"]))
            changed = (old.get("pair") != pair or pin != old.get("pin") or bool(expiry_due)
                       or freeze != old.get("frozen", False) or frozen_pair != old.get("frozenPilotPair")
                       or photo_groups != old.get("withdrawnPhotoGroups", []))
            record = retention_plan(old, chains, pair, ids, pilot_key, now, pin, retire, freeze) if changed else dict(old)
            if freeze:
                record["frozenPilotPair"] = frozen_pair
            record["shellDigest"] = digest(filtered)
            recent_shells, previous, pending_until = retained_shells(
                cache, old, record["shellDigest"], legacy_pair, pair, now)
            if previous:
                record["previousShell"] = previous
            record["recentShells"] = recent_shells
            if pending_until:
                record["legacyRecoveryUntil"] = pending_until
            else:
                record.pop("legacyRecoveryUntil", None)
            changed = (changed or recent_shells != old.get("recentShells")
                       or pending_until != old.get("legacyRecoveryUntil"))
            if record["bridge"] and not old.get("bridge") and old.get("legacyAt"):
                if now < parse_timestamp(old["legacyAt"]) + timedelta(hours=48):
                    raise ValueError("First dual release needs 48 hours of pilot deployment inventories")
            if old.get("legacyAt"):
                record["legacyAt"] = old["legacyAt"]
            elif not old and origin[1] is not None:
                if "v2" in ids:
                    raise ValueError("Record the served pilot before starting the 48-hour bridge inventory")
                record["legacyAt"] = timestamp(now + ROLLOUT_WINDOW)
            if record["bridge"] and any(not PAIR_ASSET.fullmatch(name) for name in record["bridge"]["pins"]):
                raise ValueError("A required legacy pilot has no inventoried shell pair. Keep the pilot served until "
                                 "all preceding 48-hour advertisements and the served predecessor have shell inventories.")
            refs = [(schema, ref) for schema, chain in record["chains"].items() for ref in chain]
            refs.extend(("v2", ref) for ref in record.get("withdrawnV2", []))
            refs.extend(("v1", {"asset": name, "id": rid})
                        for name, rid in (record.get("bridge") or {}).get("pins", {}).items())
            prefixes = defaultdict(set)
            for schema, ref in refs:
                prefix = revision_root(output, schema, ref["id"]).relative_to(output).as_posix() + "/"
                prefixes[ref["asset"]].add(prefix)
            for entry in recent_shells:
                prefixes.setdefault(entry["asset"], set())

            # Older deployment records may lack an association. Only consult inventories
            # we must restore for this deployment, and only open matching manifests.
            new_hashes = blocked - set().union(*known_photo_groups)
            if not new_hashes:
                break
            indexed = {checksum for pairs in variants.values() for sizes in pairs for checksum in sizes}
            for asset in sorted(prefixes.keys() - {pair}):
                source = cache.restore(asset)
                photos = {checksum for name, checksum in cache.inventories[asset].items()
                          if name.startswith("regions/photo/")}
                if photos & new_hashes and photos - indexed:
                    remember_photo_variants(variants, source, cache.inventories[asset])
            if resolve_photo_withdrawals(variants, withdrawn, known_photo_groups) == photo_groups:
                break
            # A legacy companion can disqualify the candidate's single-size original.
            # Recompute the filtered shell and its content address before publishing.
            shutil.rmtree(staged_shell)

        for child in staged_shell.iterdir():
            child.rename(output / child.name)
        cache.roots[pair] = output
        cache.inventories[pair] = hashes
        if variants:
            record["photoVariants"] = variants
        changed = changed or variants != old.get("photoVariants", {})
        withdrawn = blocked
        if withdrawn:
            record["withdrawnPhotoHashes"] = sorted(withdrawn)
            record["withdrawnPhotoGroups"] = photo_groups
        expected = hashes.copy()
        for asset, roots in prefixes.items():
            source = cache.restore(asset)
            objects = cache.inventories[asset]
            for prefix in roots:
                if prefix + "manifest.json" not in objects:
                    raise ValueError(f"Missing retained release {prefix}")
            families = ("assets/", *roots)
            for name, checksum in objects.items():
                if (not (name.startswith(families) or REGIONAL_FILE.fullmatch(name))
                        or is_withdrawn_photo(name, checksum, withdrawn)):
                    continue
                if name in expected:
                    if expected[name] != checksum:
                        raise ValueError(f"Immutable object collision: {name}")
                else:
                    copy_object(source / name, output / name)
                    expected[name] = checksum
        retained_regions = {name: expected[name] for name in sorted(expected.keys() - hashes.keys())
                            if REGIONAL_FILE.fullmatch(name)}
        if retained_regions:
            record["retainedRegionAssets"] = retained_regions
        else:
            record.pop("retainedRegionAssets", None)
        changed = changed or retained_regions != old.get("retainedRegionAssets", {})
        files = {ref["id"]: sorted(path.relative_to(output).as_posix() for path in regular_files(
            revision_root(output, "v1", ref["id"]))) for ref in record["chains"]["v1"]}
        write_json(output / DEPLOYMENT_FILES, {"releaseId": ids["v1"], "releases": files})
        write_json(output / RETENTION, record)
        expected.update(inventory(output, (output / DEPLOYMENT_FILES, output / RETENTION)))
        site_budget(output, expected=expected)
        if changed and "v2" in sources and not pin:
            cold_gate(output)
        if deployment_base(served) != origin:
            raise ValueError("Deployment race: served inventory changed during assembly")
        check_served_pointers(served, origin)
        if legacy_pair and served(Path("sw.js")) != (cache.roots[legacy_pair] / "sw.js").read_bytes():
            raise ValueError("Deployment race: served legacy shell changed during assembly")
        if changed:
            archive = work / pair
            write_bundle(output, archive, hashes)
            deployment = work / f"deployment-{digest(record)}.json"
            write_json(deployment, record)
            if legacy_pair and legacy_pair != pair:
                legacy_zip = work / legacy_pair
                write_bundle(cache.roots[legacy_pair], legacy_zip, cache.inventories[legacy_pair])
                storage.upload(f"data-archive-{PAIR_ASSET.fullmatch(legacy_pair)[1]}", [legacy_zip])
            storage.upload(f"data-archive-{PAIR_ASSET.fullmatch(pair)[1]}", [archive, deployment])
        print(f"Deployment inventory deployment-{digest(record)}.json")
        print(f"Pages pair {pair}. Bridge sunset {(record['bridge'] or {}).get('sunset', 'pending')}")
        install_site(output, site)
        if os.environ.get("GITHUB_OUTPUT"):
            action_output("rollout_by", str(int((now + ROLLOUT_WINDOW).timestamp())))
            action_output("base_path", str(origin[0]))
            action_output("base_digest", digest(origin[1]) if origin[1] is not None else "missing")
        return changed


def action_output(name, value):
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            print(f"{name}={value}", file=output)
    else:
        print(f"{name}={value}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    get = commands.add_parser("get-bundle")
    get.add_argument("site", type=Path)
    get.add_argument("--name", default="")
    control = commands.add_parser("promotion-pin")
    control.add_argument("--pair", default="")
    control.add_argument("--clear", action="store_true")
    restore = commands.add_parser("restore-archive")
    restore.add_argument("archive", type=Path)
    restore.add_argument("site", type=Path)
    restore.add_argument("date", type=parse_iso_date)
    recovery = commands.add_parser("recover")
    recovery.add_argument("archive", type=Path)
    recovery.add_argument("site", type=Path)
    recovery.add_argument("date", type=parse_iso_date)
    aws_failure = commands.add_parser("record-aws-failure")
    aws_failure.add_argument("site", type=Path)
    aws_failure.add_argument("date", type=parse_iso_date)
    deployment = commands.add_parser("prepare-deployment")
    deployment.add_argument("site", type=Path)
    deployment.add_argument("pages_url")
    deployment.add_argument("--pin", default="")
    deployment.add_argument("--promote-v2", action="store_true")
    deployment.add_argument("--restore-capture", action="store_true")
    deployment.add_argument("--freeze-v1", action="store_true")
    deployment.add_argument("--retire-bridge", action="store_true")
    save = commands.add_parser("save")
    save.add_argument("archive", type=Path)
    save.add_argument("site", type=Path)
    save.add_argument("previous", type=Path)
    save.add_argument("--v2-stage", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "recover":
            recover(args.archive, args.site, args.date)
            return
        if args.command == "record-aws-failure":
            record_failure(args.site, Coverage(ROOT), utc_now(), args.date,
                           CaptureError("aws_role_assumption_failed"), record_historical_attempt=True)
            return
        releases = Releases()
        if args.command == "promotion-pin":
            pin = releases.promotion_pin(args.pair, args.clear)
            action_output("pin", pin)
        elif args.command == "get-bundle":
            releases.get_bundle(args.site, args.name)
        elif args.command == "restore-archive":
            releases.restore_archive(args.archive, args.site, args.date)
        elif args.command == "prepare-deployment":
            changed = releases.prepare_deployment(
                args.site, args.pages_url, require_shell=True, pin=args.pin, promote=args.promote_v2,
                freeze=args.freeze_v1, retire=args.retire_bridge, restore_capture=args.restore_capture)
            action_output("changed", str(changed).lower())
        else:
            month = utc_now().astimezone(IST).strftime("%Y-%m")
            name = f"bundle-{month}-{os.environ['GITHUB_RUN_ID']}-{os.environ['GITHUB_RUN_ATTEMPT']}.zip"
            releases.save(args.archive, args.site, args.previous, name, v2_stage=args.v2_stage)
    except (OSError, ValueError, KeyError, TypeError, BadZipFile, subprocess.CalledProcessError) as error:
        if args.command in ("prepare-deployment", "get-bundle"):
            print("::error title=Release budget incident::Bundle restore or deployment validation failed")
            if args.command == "get-bundle" and args.site.is_dir():
                site_budget(args.site, enforce=False)
        parser.exit(1, f"Release storage failed: {error}\n")


if __name__ == "__main__":
    main()
