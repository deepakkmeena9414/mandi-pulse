"""Publish explicitly approved regional photos and regenerate their credits."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from urllib.parse import quote

from scripts.regions.fetch_commons import (
    FILE_PAGE, PHOTO_LIMIT, PHOTO_WIDTH, PUBLIC, ROOT, SITE_LIMIT, accepted_licence,
    atomic_write, canonical_json, image_size, state_ids, subjects, write_json,
)

REVIEW = Path(__file__).with_name("commons-review.json")
CREDITS = ROOT / "docs/regional-imagery.md"
CREDITS_HEADER = """# Regional imagery

The illustrations are original Mandi Pulse drawings made for the v10 palette.
The Commons photographs retain their listed licence. Mandi Pulse resized each
photograph to 1,280 px wide, recompressed it as JPEG and removed embedded
metadata.

The manifest uses paths relative to the app base. Every entry has an `art` path.
Entries with photography also supply `photo`, `width` and `height` in pixels,
`title`, `credit`, `licence` (an object with `name` and `url`) and `source` (the
Commons file page). If `attribution` is present, display it alongside the
author credit. Show visible title, author, licence and a link to the source
with the desktop photo, and identify the resize and recompression. Keep the
manifest and illustrations optional and off the first-comparison request path
and service-worker install list. Fetch only the selected region’s illustration
or desktop welcome photo as needed. Use art for a missing or failed photo.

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
featured. To choose a specific Commons file, repeat the collection command
with `--file 'File:Exact Commons filename.jpg'`. To skip a candidate during
search, repeat it with `--exclude 'File:Exact Commons filename.jpg'`.
Collection stops on the first unsuccessful HTTP status or network error.
Use an explicit `--state` for each remaining region when resuming.

Publish only after visual and metadata review. Repeat `--state` for multiple
approved files. The publisher checks the staged SHA-256 and updates the
manifest, inventory and credits.

```sh
python3 -m scripts.regions.publish_review --review-dir "$review_dir" --state mp
python3 -m unittest scripts.regions.test_regions
```

## Remove a photograph

Identify the registry ID from the Commons source URL, save the rights holder’s
request privately and run the removal command. It drops the public JPEG and
credit entry and keeps the local illustration. Validate and redeploy the updated
site. If an earlier Pages artifact or browser cache still serves the JPEG,
coordinate removal or invalidation there too.

```sh
python3 -m scripts.regions.publish_review --remove mp
python3 -m unittest scripts.regions.test_regions
```

## Image inventory

`SVG` shows source bytes and gzip level 6 bytes. Photo sizes are bytes on disk.

| State or UT | Original illustration | SVG bytes / gzip | Commons photograph | Licence | Author / requested attribution | JPEG bytes |
| --- | --- | ---: | --- | --- | --- | ---: |
"""


def table_text(value: str) -> str:
    return value.replace("|", "&#124;").replace("[", "&#91;").replace("]", "&#93;")


def asset_metadata(candidate: dict, data: bytes, state: str) -> dict:
    entry = dict(candidate["entry"])
    if candidate["sha256"] != hashlib.sha256(data).hexdigest() or candidate["bytes"] != len(data):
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
    attribution = candidate["metadata"]["Attribution"]
    if attribution and attribution != entry["credit"]:
        entry["attribution"] = attribution
    return entry


def inventory(manifest: dict, review: dict) -> str:
    names = {
        state["id"]: state["names"]["en"]
        for state in json.loads((ROOT / "config/registry/states.json").read_text())
    }
    scenes = subjects()
    output = [CREDITS_HEADER]
    for state, entry in manifest.items():
        svg = (PUBLIC / "art" / f"{state}.svg").read_bytes()
        art_size = f"{len(svg):,} / {len(gzip.compress(svg, compresslevel=6, mtime=0)):,}"
        parts = [names[state], scenes[state][0], art_size]
        if "photo" in entry:
            title = table_text(entry["title"])
            author = table_text(entry["credit"])
            if "attribution" in entry:
                author += f" / {table_text(entry['attribution'])}"
            parts.extend([
                f"[{title}](<{entry['source']}>)",
                f"[{entry['licence']['name']}]({entry['licence']['url']})",
                author, f"{review[state]['candidate']['bytes']:,}",
            ])
        else:
            parts.extend(["Art only", "", "", ""])
        output.append("| " + " | ".join(parts) + " |\n")
    return "".join(output)


def publish(review_dir: Path | None, approvals: list[str], removals: list[str]) -> None:
    approved = json.loads(REVIEW.read_text()) if REVIEW.exists() else {}
    staged = json.loads((review_dir / "review.json").read_text()) if review_dir else {}
    replacements = {}
    for state in approvals:
        record = staged[state]
        if "candidate" not in record or "stopped" in record:
            raise ValueError(f"{state}: no completed candidate to approve")
        replacements[state] = (review_dir / f"{state}.jpg").read_bytes()
        approved[state] = record
    for state in removals:
        approved.pop(state, None)

    manifest = {}
    photo_dir = PUBLIC / "photo"
    for state in sorted(state_ids()):
        if not (PUBLIC / "art" / f"{state}.svg").is_file():
            raise ValueError(f"{state}: missing illustration")
        entry = {"art": f"regions/art/{state}.svg"}
        if state in approved:
            photo = replacements[state] if state in replacements else (photo_dir / f"{state}.jpg").read_bytes()
            entry.update(asset_metadata(approved[state]["candidate"], photo, state))
        manifest[state] = entry

    total_bytes = (
        len(canonical_json(manifest).encode("utf-8"))
        + sum(path.stat().st_size for path in (PUBLIC / "art").glob("*.svg"))
        + sum(record["candidate"]["bytes"] for record in approved.values())
    )
    if total_bytes > SITE_LIMIT:
        raise ValueError("Regional assets exceed their aggregate byte limit")
    credits = inventory(manifest, approved)
    photo_dir.mkdir(exist_ok=True)
    for state, data in replacements.items():
        atomic_write(photo_dir / f"{state}.jpg", data)
    write_json(PUBLIC / "manifest.json", manifest)
    for state in removals:
        (photo_dir / f"{state}.jpg").unlink(missing_ok=True)
    write_json(REVIEW, approved)
    atomic_write(CREDITS, credits.encode("utf-8"))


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
