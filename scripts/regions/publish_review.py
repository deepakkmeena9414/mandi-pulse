"""Publish explicitly approved regional photos and regenerate their credits."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote

from scripts.regions.fetch_commons import (
    FILE_PAGE, PHOTO_LIMIT, PHOTO_WIDTH, PUBLIC, ROOT, SITE_LIMIT, accepted_licence,
    atomic_write, canonical_json, encode_jpeg, image_size, state_ids, subjects, write_json,
)

from scripts.regions.withdrawals import WITHDRAWAL_LIST, photo_hashes, read_withdrawals

REVIEW = Path(__file__).with_name("commons-review.json")
CREDITS = ROOT / "docs/regional-imagery.md"
SMALL_WIDTH = 640
SMALL_LIMIT = 36_000
CREDITS_HEADER = """# Regional imagery

The illustrations are original Mandi Pulse drawings made for the v10 palette.
The Commons photographs retain their listed licence. Mandi Pulse resized them
to 1,280 px wide, recompressed them as JPEG and removed embedded metadata. The
640 px variants are derived locally from those reviewed JPEGs with macOS
`sips`. The publisher strips metadata and caps each variant at 36,000 bytes.

The manifest uses paths relative to the app base. Each published illustration
and photo filename includes the first 10 hexadecimal digits of its SHA-256,
so a change to the bytes gives the asset a new URL. Every entry has an `art` path
and a `place` object with reviewed `en` and `hi` names.
Entries with photography also supply `photo`, `width` and `height` in pixels,
`photoSmall` (with its own `path`, `width` and `height`), `title`, `credit`,
`licence` (with `name` and `url`) and `source` (the Commons file page). An
optional `attribution` field records creator-specified credit.

Today uses the selected district’s state on every screen width and loads the
artwork after the comparison has painted. Welcome uses the saved state or
Madhya Pradesh. It shows the place name with the in-shell furrows and uses
regional artwork from the active shell cache after its sample has painted.
Screens below
768 CSS px and touch-first devices use the small variant at every pixel density.
Wider screens with a fine pointer choose a variant using the rendered width
and pixel density. Save-Data,
slow-2g and 2g use line art alone, as do missing or failed photos. The
manifest, drawings and both photo sizes are optional and stay outside the
service worker’s installation cache.

The band gives the localized place name, photographer, creator-specified
credit when present, source, licence and resize note. About lists the Commons
file title and credits both variants.

## Replace a photograph

From the repo root on macOS, stage candidates for a single region (replace
`mp` with the registry ID). The collector requires `sips` and writes candidates
and metadata to the directory you give it.

```sh
review_dir=$(mktemp -d)
python3 scripts/regions/fetch_commons.py --output "$review_dir" --state mp
```

Inspect the JPEG at full size and inspect its `review.json` entry. Verify the
location, author, licence, creator-specified attribution and any restrictions.
Choose a photo whose main subject is the place, with no identifiable people
featured. Add a short display name for the location to the staged candidate's
`place` field, for example `{"en":"Vedh Shala, Ujjain","hi":"वेधशाला, उज्जैन"}`.
To choose a specific Commons file, repeat the collection command with
`--file 'File:Exact Commons filename.jpg'`. To skip a candidate during
search, repeat it with `--exclude 'File:Exact Commons filename.jpg'`.
Collection stops on the first unsuccessful HTTP status or network error.
Use an explicit `--state` for each remaining region when resuming.

Publish only after visual and metadata review. Repeat `--state` for multiple
approved files. The publisher checks the staged SHA-256, writes the versioned
assets, updates the manifest, inventory and credits, and removes superseded
files from the public tree.

```sh
python3 -m scripts.regions.publish_review --review-dir "$review_dir" --state mp
python3 -m unittest scripts.regions.test_regions
```

To replace a drawing, put the reviewed SVG at `web/public/regions/art/mp.svg`
and run `python3 -m scripts.regions.publish_review` without photo approvals.
The publisher turns the draft into the versioned public file.

## Remove a photograph

Identify the registry ID from the Commons source URL, save the rights holder’s
request privately and run the removal command. It records both JPEGs’ full
SHA-256 hashes in `scripts/regions/withdrawn.json`, removes the photos and their credit,
and keeps the local illustration. Commit the updated withdrawal list with the
manifest and reviewed credits. Validate and redeploy the updated site. Pages
records each region’s verified full and compact hashes together at publication.
A withdrawal of either hash excludes both sizes from current and retained
files, including on rollback. For older records, Pages checks matching photos
in pairs already required for deployment.
Ordinary photo replacements leave this list unchanged.

If the affected photo was already replaced, add the full SHA-256 of each
published variant from the archived pairs’ verified inventories. Keep prior entries.
For copies in historical Release ZIPs, CDN caches or offline browser storage,
coordinate removal or invalidation separately.

```sh
python3 -m scripts.regions.publish_review --remove mp
python3 -m unittest scripts.regions.test_regions
```

## Image inventory

`SVG` shows source bytes and gzip level 6 bytes. Photo sizes are bytes on disk.

| State or UT | Original illustration | SVG bytes / gzip | Commons photograph | Licence | Author / requested attribution | JPEG bytes (1,280 / 640 px) |
| --- | --- | ---: | --- | --- | --- | ---: |
"""


def table_text(value: str) -> str:
    return value.replace("|", "&#124;").replace("[", "&#91;").replace("]", "&#93;")


def asset_path(kind: str, state: str, sha256: str) -> str:
    extension = "svg" if kind == "art" else "jpg"
    return f"regions/{kind}/{state}-{sha256[:10]}.{extension}"


def state_names() -> dict:
    return {state["id"]: state["names"] for state in json.loads((ROOT / "config/registry/states.json").read_text())}


def asset_metadata(candidate: dict, data: bytes, state: str) -> dict:
    entry = dict(candidate["entry"])
    sha256 = hashlib.sha256(data).hexdigest()
    if candidate["sha256"] != sha256 or candidate["bytes"] != len(data):
        raise ValueError(f"{state}: staged JPEG differs from its review record")
    format_name, width, height = image_size(data)
    if (
        format_name != "jpeg" or width != PHOTO_WIDTH or not 0 < height <= width
        or len(data) > PHOTO_LIMIT or (entry["width"], entry["height"]) != (width, height)
        or entry["photo"] != f"regions/photo/{state}.jpg"
    ):
        raise ValueError(f"{state}: unsupported staged JPEG")
    expected_source = FILE_PAGE + quote(f"File:{entry['title']}".replace(" ", "_"), safe=":()")
    if entry["source"] != expected_source or not entry["credit"].strip():
        raise ValueError(f"{state}: incomplete author or source")
    if not accepted_licence(entry["licence"]["name"], entry["licence"]["url"]):
        raise ValueError(f"{state}: licence outside the accepted set")
    place = candidate.get("place")
    if (not isinstance(place, dict) or place.keys() != {"en", "hi"}
            or any(not isinstance(label, str) or not label.strip() or label != label.strip()
                   or len(label) > 120 or len(label.splitlines()) != 1 for label in place.values())):
        raise ValueError(f"{state}: missing or invalid reviewed place names")
    entry["place"] = place
    attribution = candidate["metadata"]["Attribution"]
    if attribution and attribution != entry["credit"]:
        entry["attribution"] = attribution
    entry["photo"] = asset_path("photo", state, sha256)
    return entry


def small_photo(photo: bytes, state: str, height: int, prior: dict) -> tuple[dict, bytes]:
    if prior:
        data = (PUBLIC / "photo" / Path(prior["path"]).name).read_bytes()
    else:
        with TemporaryDirectory() as directory:
            source = Path(directory) / "reviewed.jpg"
            source.write_bytes(photo)
            data, _, _ = encode_jpeg(source, source.with_name("small.jpg"), SMALL_WIDTH, SMALL_LIMIT)
    fmt, width, small_height = image_size(data)
    if fmt != "jpeg" or width != SMALL_WIDTH or abs(small_height * 2 - height) > 1 or len(data) > SMALL_LIMIT:
        raise ValueError(f"{state}: invalid compact JPEG")
    sha256 = hashlib.sha256(data).hexdigest()
    entry = {"path": asset_path("photo", state, sha256), "width": width, "height": small_height}
    if prior and prior != entry:
        raise ValueError(f"{state}: compact JPEG differs from its manifest")
    return entry, data


def inventory(manifest: dict, review: dict) -> str:
    names = state_names()
    scenes = subjects()
    output = [CREDITS_HEADER]
    for state, entry in manifest.items():
        svg = (PUBLIC / "art" / Path(entry["art"]).name).read_bytes()
        art_size = f"{len(svg):,} / {len(gzip.compress(svg, compresslevel=6, mtime=0)):,}"
        parts = [names[state]["en"], scenes[state][0], art_size]
        if "photo" in entry:
            title = table_text(entry["title"])
            author = table_text(entry["credit"])
            if "attribution" in entry:
                author += f" / {table_text(entry['attribution'])}"
            small_bytes = (PUBLIC.parent / entry["photoSmall"]["path"]).stat().st_size
            parts.extend([
                f"[{title}](<{entry['source']}>)",
                f"[{entry['licence']['name']}]({entry['licence']['url']})",
                author, f"{review[state]['candidate']['bytes']:,} / {small_bytes:,}",
            ])
        else:
            parts.extend(["Art only", "", "", ""])
        output.append("| " + " | ".join(parts) + " |\n")
    return "".join(output)


def publish(review_dir: Path | None, approvals: list[str], removals: list[str]) -> None:
    approved = json.loads(REVIEW.read_text()) if REVIEW.exists() else {}
    withdrawal_path = REVIEW.with_name(WITHDRAWAL_LIST.name)
    withdrawn = read_withdrawals(withdrawal_path)
    staged = json.loads((review_dir / "review.json").read_text()) if review_dir else {}
    replacements = {}
    for state in approvals:
        record = staged[state]
        if "candidate" not in record or "stopped" in record:
            raise ValueError(f"{state}: no completed candidate to approve")
        replacements[state] = (review_dir / f"{state}.jpg").read_bytes()
        approved[state] = record
    manifest_path = PUBLIC / "manifest.json"
    previous = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    for state in removals:
        previous_review = approved.pop(state, None)
        if previous_review:
            withdrawn.add(previous_review["candidate"]["sha256"])
            small = previous.get(state, {}).get("photoSmall")
            if small:
                data = (PUBLIC / "photo" / Path(small["path"]).name).read_bytes()
                checksum = hashlib.sha256(data).hexdigest()
                if small["path"] != asset_path("photo", state, checksum):
                    raise ValueError(f"{state}: compact JPEG differs from its manifest")
                withdrawn.add(checksum)
    withdrawal_record = sorted(withdrawn)
    photo_hashes(withdrawal_record)

    assets: dict[Path, bytes] = {}
    superseded: set[Path] = set()
    manifest = {}
    art_dir = PUBLIC / "art"
    photo_dir = PUBLIC / "photo"
    names = state_names()
    for state in sorted(names):
        prior = previous.get(state, {})
        draft = art_dir / f"{state}.svg"
        previous_art = art_dir / Path(prior.get("art", draft.name)).name
        previous_photo = photo_dir / Path(prior.get("photo", f"{state}.jpg")).name
        superseded.update((draft, previous_art, previous_photo))
        previous_small = prior.get("photoSmall", {})
        if previous_small:
            superseded.add(photo_dir / Path(previous_small["path"]).name)
        svg = (draft if draft.is_file() else previous_art).read_bytes()
        art = asset_path("art", state, hashlib.sha256(svg).hexdigest())
        assets[art_dir / Path(art).name] = svg
        entry = {"art": art, "place": names[state]}
        if state in approved:
            photo = replacements[state] if state in replacements else previous_photo.read_bytes()
            candidate = approved[state]["candidate"]
            entry.update(asset_metadata(candidate, photo, state))
            if candidate["sha256"] in withdrawn:
                raise ValueError(f"{state}: cannot publish withdrawn photo bytes")
            assets[photo_dir / Path(entry["photo"]).name] = photo
            small, data = small_photo(photo, state, entry["height"],
                                      previous_small if entry["photo"] == prior.get("photo") else {})
            if hashlib.sha256(data).hexdigest() in withdrawn:
                raise ValueError(f"{state}: cannot publish withdrawn photo bytes")
            entry["photoSmall"] = small
            assets[photo_dir / Path(small["path"]).name] = data
        manifest[state] = entry

    total_bytes = len(canonical_json(manifest).encode("utf-8")) + sum(map(len, assets.values()))
    if total_bytes > SITE_LIMIT:
        raise ValueError("Regional assets exceed their aggregate byte limit")

    pending = {}
    for path, data in assets.items():
        if not path.exists():
            pending[path] = data
        elif path.read_bytes() != data:
            raise ValueError(f"{path.name}: versioned filename already has different bytes")
    photo_dir.mkdir(exist_ok=True)
    for path, data in pending.items():
        atomic_write(path, data)
    credits = inventory(manifest, approved)
    write_json(withdrawal_path, withdrawal_record)
    write_json(manifest_path, manifest)
    write_json(REVIEW, approved)
    atomic_write(CREDITS, credits.encode("utf-8"))
    for path in superseded - assets.keys():
        path.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review-dir", type=Path)
    parser.add_argument("--state", action="append", choices=sorted(state_ids()), default=[])
    parser.add_argument("--remove", action="append", choices=sorted(state_ids()), default=[])
    args = parser.parse_args()
    if bool(args.state) != bool(args.review_dir) or set(args.state) & set(args.remove):
        parser.error("Pass --review-dir with --state and use distinct IDs for --remove")
    try:
        publish(args.review_dir, args.state, args.remove)
    except (KeyError, ValueError, OSError) as error:
        parser.exit(1, f"Cannot publish: {error}\n")


if __name__ == "__main__":
    main()
