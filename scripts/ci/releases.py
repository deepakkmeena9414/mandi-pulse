"""Move archived captures and Pages bundles between ephemeral Actions runners."""

import argparse
import fcntl
import os
import re
import shutil
import subprocess
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

from pipeline.archive import Archive, Receipt, read_raw, write_json
from pipeline.codec import IST, ROOT, decode, digest, parse_iso_date, read_json, utc_now
from pipeline.collect import CaptureError
from pipeline.coverage import Coverage
from pipeline.publish import publish, record_failure

VERSION = Path("data/v1")
HASH = r"[0-9a-f]{64}"
ARCHIVE_ASSET = re.compile(rf"(\d{{4}}-\d{{2}}-\d{{2}})-(?:({HASH})\.json\.gz|capture-({HASH})\.json)")
BUNDLE_ASSET = re.compile(r"bundle-(\d{4}-\d{2})-\d+-\d+\.zip")
ARCHIVE_TAG = re.compile(r"data-archive-\d{4}-\d{2}")
PUBLIC_FILE = re.compile(rf"data/v1/(?:latest\.json|health\.json|r/{HASH}/(?:[\w-]+/)*[\w-]+\.(?:json|geojson))")
DEPLOYMENT_FILES = VERSION / "deployment-files.json"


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
            gh("release", "create", tag, "--repo", self.repo, "--target", "main", "--latest=false",
               "--title", f"Mandi Pulse data {tag[-7:]}", "--notes",
               "Dated capture records, receipts and public Pages bundles for Mandi Pulse.")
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
            if asset.get("digest"):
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

    def restore_bundle(self, site: Path, asset: dict) -> None:
        site.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=site.parent) as directory:
            archive = Path(directory) / "bundle.zip"
            self.download(asset, archive)
            unpack(archive, site)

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
        archive.mkdir(parents=True, exist_ok=True)
        try:
            last = parse_iso_date(read_json(site / VERSION / "latest.json")["arrivalDate"])
        except FileNotFoundError:
            last = target
        latest = max(last, target)
        days = {latest - timedelta(days=offset) for offset in range(30)} | {target}
        with TemporaryDirectory(dir=archive.parent) as temporary, ThreadPoolExecutor(max_workers=6) as pool:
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

    def prepare_deployment(self, site: Path, pages_url: str) -> None:
        active = validate(site)
        releases = site / VERSION / "r"
        cache_key = uuid4().hex

        def served_file(path: Path | str) -> bytes:
            request = Request(f"{pages_url.rstrip('/')}/{path}?deployment={cache_key}",
                              headers={"Cache-Control": "no-cache"})
            with urlopen(request, timeout=20) as response:
                return response.read()

        def served_json(path: Path) -> dict | None:
            try:
                return decode(served_file(path))
            except HTTPError as error:
                error.close()
                if error.code != 404:
                    raise
                return None

        deployed = served_json(DEPLOYMENT_FILES)
        if deployed is not None:
            live = deployed["releaseId"]
            indexed = deployed["releases"]
            if live not in indexed or len(indexed) > 2:
                raise ValueError("Invalid Pages deployment file index")
            keep = {active, live} if active != live else set(indexed)
            for release in keep - {active}:
                paths = indexed[release]
                base = f"{VERSION}/r/{release}/"
                if (not re.fullmatch(HASH, release) or f"{base}manifest.json" not in paths
                        or any(not path.startswith(base) or not PUBLIC_FILE.fullmatch(path) for path in paths)):
                    raise ValueError("Invalid immutable shard path in Pages deployment file index")

                missing = [path for path in paths if not (site / path).is_file()]
                if missing:
                    def restore(path: str) -> None:
                        data = served_file(path)
                        if decode(data)["releaseId"] != release:
                            raise ValueError("Retained shard has the wrong release ID")
                        destination = site / path
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        destination.write_bytes(data)

                    with ThreadPoolExecutor(max_workers=6) as pool:
                        list(pool.map(restore, missing))
        else:
            # Deployments built before the index can still be recovered from stored bundles.
            manifest = served_json(VERSION / "latest.json")
            keep = {path.name for path in releases.iterdir()}
            if manifest is not None and manifest["releaseId"] != active:
                live = manifest["releaseId"]
                if not re.fullmatch(HASH, live):
                    raise ValueError("Invalid served release ID")
                keep = {active, live}
                if not (releases / live).is_dir():
                    with TemporaryDirectory(dir=site.parent) as directory:
                        for asset in self.bundles():
                            previous = Path(directory) / "previous"
                            self.restore_bundle(previous, asset)
                            retained = previous / VERSION / "r" / live
                            if retained.is_dir():
                                shutil.move(retained, releases / live)
                                break
                            shutil.rmtree(previous)
                    if not (releases / live).is_dir():
                        raise ValueError("Served release unavailable in stored bundles")

        for directory in releases.iterdir():
            if directory.name not in keep:
                shutil.rmtree(directory)
        files = {release: sorted(path.relative_to(site).as_posix()
                                 for path in (releases / release).rglob("*") if path.is_file())
                 for release in keep}
        write_json(site / DEPLOYMENT_FILES, {"releaseId": active, "releases": files})

    def save(self, archive: Path, site: Path, previous: Path, bundle_name: str) -> None:
        match = BUNDLE_ASSET.fullmatch(bundle_name)
        if not match:
            raise ValueError("Invalid bundle asset name")
        with TemporaryDirectory(dir=site.parent) as directory:
            staging = Path(directory)
            bundle = staging / bundle_name
            pack(site, previous, bundle)
            by_month: dict[str, tuple[list[Path], list[Path]]] = {}
            for day in sorted(archive.iterdir()):
                if not day.is_dir():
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


def validate(site: Path) -> str:
    manifest = read_json(site / VERSION / "latest.json")
    health = read_json(site / VERSION / "health.json")
    release_id = manifest["releaseId"]
    base = f"{VERSION}/r/{release_id}/"
    if (manifest["schemaVersion"] != 1 or health["schemaVersion"] != 1
            or not re.fullmatch(HASH, release_id) or manifest["basePath"] != base
            or manifest["cataloguePath"] != base + "catalogue.json"
            or health["lastComplete"]["releaseId"] != release_id
            or read_json(site / base / "manifest.json") != manifest
            or read_json(site / base / "health.json")["releaseId"] != release_id
            or read_json(site / manifest["cataloguePath"])["releaseId"] != release_id):
        raise ValueError("Public manifest and release disagree")
    return release_id


def pack(site: Path, previous: Path, bundle: Path) -> None:
    active = validate(site)
    prior = read_json(previous / VERSION / "latest.json")["releaseId"]
    releases = site / VERSION / "r"
    # When only health changes, keep the preceding release already in the bundle.
    keep = {active, prior} if active != prior else {path.name for path in (previous / VERSION / "r").iterdir()}
    if len(keep) > 2 or any(not re.fullmatch(HASH, release) for release in keep):
        raise ValueError("Expected the active and at most one preceding release")
    files = [site / VERSION / filename for filename in ("latest.json", "health.json")]
    for release in sorted(keep):
        directory = releases / release
        if not (directory / "manifest.json").is_file():
            raise ValueError("Missing retained release")
        files.extend(path for path in sorted(directory.rglob("*")) if path.is_file())
    with ZipFile(bundle, "w", compression=ZIP_DEFLATED) as output:
        for path in files:
            name = path.relative_to(site).as_posix()
            if not PUBLIC_FILE.fullmatch(name) or path.is_symlink():
                raise ValueError("Unexpected file in public bundle")
            output.write(path, name)


def unpack(bundle: Path, site: Path) -> None:
    with ZipFile(bundle) as source:
        names = source.namelist()
        if len(set(names)) != len(names) or any(not PUBLIC_FILE.fullmatch(name) for name in names):
            raise ValueError("Unexpected file in public bundle")
        for name in names:
            path = site / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with source.open(name) as stream, path.open("wb") as output:
                shutil.copyfileobj(stream, output)
    validate(site)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    get = commands.add_parser("get-bundle")
    get.add_argument("site", type=Path)
    get.add_argument("--name", default="")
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
    save = commands.add_parser("save")
    save.add_argument("archive", type=Path)
    save.add_argument("site", type=Path)
    save.add_argument("previous", type=Path)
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
        if args.command == "get-bundle":
            releases.get_bundle(args.site, args.name)
        elif args.command == "restore-archive":
            releases.restore_archive(args.archive, args.site, args.date)
        elif args.command == "prepare-deployment":
            releases.prepare_deployment(args.site, args.pages_url)
        else:
            month = utc_now().astimezone(IST).strftime("%Y-%m")
            name = f"bundle-{month}-{os.environ['GITHUB_RUN_ID']}-{os.environ['GITHUB_RUN_ATTEMPT']}.zip"
            releases.save(args.archive, args.site, args.previous, name)
    except (OSError, ValueError, KeyError, TypeError, BadZipFile, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Release storage failed: {error}\n")


if __name__ == "__main__":
    main()
