"""Move archived captures and Pages bundles between ephemeral Actions runners."""

import argparse
import os
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

from pipeline.archive import write_json
from pipeline.codec import IST, decode, parse_iso_date, read_json, utc_now

VERSION = Path("data/v1")
HASH = r"[0-9a-f]{64}"
ARCHIVE_ASSET = re.compile(rf"(\d{{4}}-\d{{2}}-\d{{2}})-(?:({HASH})\.json\.gz|capture-({HASH})\.json)")
BUNDLE_ASSET = re.compile(r"bundle-(\d{4}-\d{2})-\d+-\d+\.zip")
ARCHIVE_TAG = re.compile(r"data-archive-\d{4}-\d{2}")
PUBLIC_FILE = re.compile(rf"data/v1/(?:latest\.json|health\.json|r/{HASH}/(?:[\w-]+/)*[\w-]+\.(?:json|geojson))")


def gh(*args: str) -> bytes:
    return subprocess.check_output(["gh", *args])


def pages(endpoint: str) -> list[dict]:
    return [item for page in decode(gh("api", "--paginate", "--slurp", f"{endpoint}?per_page=100"))
            for item in page]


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
                if asset.get("digest") and asset["digest"] != "sha256:" + sha256(path.read_bytes()).hexdigest():
                    raise ValueError(f"Existing release asset differs: {path.name}")
                continue
            if asset:
                gh("api", "--method", "DELETE", f"{self.endpoint}/assets/{asset['id']}")
            missing.append(str(path))
        if missing:
            gh("release", "upload", tag, "--repo", self.repo, *missing)
            self.asset_lists.pop(tag, None)

    def download(self, asset: dict, destination: Path) -> None:
        content = gh("api", f"{self.endpoint}/assets/{asset['id']}", "-H", "Accept: application/octet-stream")
        if (len(content) != asset["size"] or
                asset.get("digest") not in (None, "sha256:" + sha256(content).hexdigest())):
            raise ValueError(f"Release asset failed verification: {asset['name']}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)

    def get_bundle(self, site: Path, name: str) -> None:
        match = BUNDLE_ASSET.fullmatch(name)
        if name and not match:
            raise ValueError("Expected a bundle asset name from GitHub Releases")
        tags = [f"data-archive-{match[1]}"] if match else sorted(self.releases, reverse=True)
        for tag in tags:
            bundles = [asset for filename, asset in self.assets(tag).items()
                       if asset["state"] == "uploaded" and BUNDLE_ASSET.fullmatch(filename)
                       and (not name or filename == name)]
            if not bundles:
                continue
            selected = max(bundles, key=lambda asset: (asset["created_at"], asset["id"]))
            with TemporaryDirectory() as directory:
                archive = Path(directory) / "bundle.zip"
                self.download(selected, archive)
                unpack(archive, site)
            if name:
                health_path = site / VERSION / "health.json"
                write_json(health_path, {**read_json(health_path), "deploymentNote": "operator_rollback"})
            print(f"Restored {selected['name']}")
            return
        if name:
            raise ValueError("Requested bundle is unavailable")

    def restore_archive(self, archive: Path, site: Path, target: date) -> None:
        last = parse_iso_date(read_json(site / VERSION / "latest.json")["arrivalDate"])
        latest = max(last, target)
        days = {latest - timedelta(days=offset) for offset in range(30)} | {target}
        transfers = []
        for tag in sorted({f"data-archive-{day:%Y-%m}" for day in days}):
            for name, asset in self.assets(tag).items():
                match = ARCHIVE_ASSET.fullmatch(name)
                if not match or asset["state"] != "uploaded" or parse_iso_date(match[1]) not in days:
                    continue
                day, raw_hash, receipt_hash = match.groups()
                path = (archive / day / f"{raw_hash}.json.gz" if raw_hash else
                        archive / day / "captures" / f"{receipt_hash}.json")
                if not path.exists():
                    transfers.append((asset, path))
        with ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(lambda transfer: self.download(*transfer), transfers))

    def save(self, archive: Path, site: Path, previous: Path, bundle_name: str) -> None:
        match = BUNDLE_ASSET.fullmatch(bundle_name)
        if not match:
            raise ValueError("Invalid bundle asset name")
        with TemporaryDirectory() as directory:
            staging = Path(directory)
            bundle = staging / bundle_name
            pack(site, previous, bundle)
            by_month: dict[str, tuple[list[Path], list[Path]]] = {}
            for day in sorted(archive.iterdir()):
                if not day.is_dir():
                    continue
                tag = f"data-archive-{parse_iso_date(day.name):%Y-%m}"
                raw, receipts = by_month.setdefault(tag, ([], []))
                for paths, prefix, files in ((day.glob("*.json.gz"), day.name, raw),
                                             ((day / "captures").glob("*.json"), f"{day.name}-capture", receipts)):
                    for path in sorted(paths):
                        destination = staging / f"{prefix}-{path.name}"
                        shutil.copyfile(path, destination)
                        files.append(destination)
            # Commit the raw assets before their receipts so readers can resolve every receipt.
            for tag, batches in by_month.items():
                for files in batches:
                    if files:
                        self.upload(tag, files)
            self.upload(f"data-archive-{match[1]}", [bundle])
            print(f"Stored {bundle_name}")
            health = read_json(site / VERSION / "health.json")
            print(f"Attempt {health['targetDate']}: {health['status']}; next slot {health['nextAttemptAt']}")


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
    save = commands.add_parser("save")
    save.add_argument("archive", type=Path)
    save.add_argument("site", type=Path)
    save.add_argument("previous", type=Path)
    args = parser.parse_args()
    try:
        releases = Releases()
        if args.command == "get-bundle":
            releases.get_bundle(args.site, args.name)
        elif args.command == "restore-archive":
            releases.restore_archive(args.archive, args.site, args.date)
        else:
            month = utc_now().astimezone(IST).strftime("%Y-%m")
            name = f"bundle-{month}-{os.environ['GITHUB_RUN_ID']}-{os.environ['GITHUB_RUN_ATTEMPT']}.zip"
            releases.save(args.archive, args.site, args.previous, name)
    except (OSError, ValueError, KeyError, TypeError, BadZipFile, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Release storage failed: {error}\n")


if __name__ == "__main__":
    main()
