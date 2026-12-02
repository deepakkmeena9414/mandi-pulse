#!/usr/bin/env python3
"""Build Hindi display names from saved, accepted OSM matches and reviewed spellings."""

import csv
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from pipeline.codec import digest, parse_arrival

DISTRICT_SUFFIX = re.compile(r"\s+(?:ज़िला|ज़िला|जिला)$")
DEVANAGARI_NAME = re.compile(r"[\u0900-\u097f\u200c\u200d\s(),.&\-0-9]+")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def accepted_hindi(row, kind, cache):
    accepted = (row.get("confidence") == "osm_district" if kind == "districts"
                else row.get("method") in {"osm_market", "osm_town"})
    if not accepted:
        return None

    entry = cache[row["query"]]
    if entry["status"] != 200 or len(entry["response"]) != 1:
        raise ValueError(f"Missing accepted cached response for {row['id']}")
    result, = entry["response"]
    expected_source = f"https://www.openstreetmap.org/{result.get('osm_type')}/{result.get('osm_id')}"
    if (row["source"] != expected_source or row["matchedName"] != result["display_name"]
            or row["fetchedOn"] != entry["fetchedOn"]):
        raise ValueError(f"Cached response differs from the accepted match for {row['id']}")
    return (result.get("namedetails") or {}).get("name:hi")


def snapshot_markets(root, coverage, states, registered):
    """Find exact, publishable market identities outside the geocoded registry."""
    enabled = {state["id"] for state in coverage["states"] if state.get("enabled", True)}
    crops = {crop["sourceLabel"]: set(crop.get("stateIds", enabled)) & enabled
             for crop in coverage["crops"] if crop.get("enabled", True)}
    seen = {tuple(row["sourceTuple"]) for row in registered.values()}
    for path in sorted((root / "data/snapshots").glob("????-??-??.json")):
        for row in read(path)["records"]:
            source = tuple(row.get(field) for field in ("state", "district", "market"))
            if not all(isinstance(label, str) and label.strip() for label in source) or source in seen:
                continue
            state = states.get(source[0])
            commodity = row.get("commodity")
            if not isinstance(commodity, str) or not commodity.strip() or state not in crops.get(commodity, ()):
                continue
            try:
                day = parse_arrival(row.get("arrival_date"))
            except ValueError:
                continue
            if day.isoformat() == path.stem:
                seen.add(source)
                key = f"{state}-source-{digest(source)[:24]}"
                yield key, {"sourceTuple": source, "names": {"en": source[2]}}


def build(root=ROOT):
    geo = root / "config/geo"
    coverage = read(root / "config/coverage.json")
    states = {row["sourceLabel"]: row["id"] for row in coverage["states"]}
    cache = {entry["query"]: entry for path in sorted((root / "data/geo/cache").glob("*.json"))
             if (entry := read(path))}
    overrides = read(geo / "name-overrides.json")
    aliases = read(geo / "name-aliases.json")
    with (geo / "name-transliterations.tsv").open(encoding="utf-8", newline="") as file:
        spellings = {(row["stateId"], row["english"]): row["hindi"]
                     for row in csv.DictReader(file, delimiter="\t")}

    names = {}
    for kind in ("districts", "markets"):
        entries = {row["id"]: row for row in coverage[kind]}
        entries.update((row["id"], row) for row in read(root / coverage["geographyRegistry"][kind])[kind])
        if kind == "markets":
            entries.update(dict(snapshot_markets(root, coverage, states, entries)))
        for key, row in entries.items():
            hindi = accepted_hindi(row, kind, cache)
            override = overrides.pop(key, None)
            if override:
                if hindi != override["osm"]:
                    raise ValueError(f"Review the spelling override for {key}: OSM name changed")
                hindi = override["hi"]
            if hindi and kind == "districts":
                hindi = DISTRICT_SUFFIX.sub("", hindi.strip())
            if hindi and not DEVANAGARI_NAME.fullmatch(hindi):
                hindi = None
            needs_review = hindi is None
            if needs_review:
                state = row["stateId"] if kind == "districts" else states[row["sourceTuple"][0]]
                english = re.sub(r"\s*\bAPMC\b", "", row["names"]["en"], flags=re.IGNORECASE).strip()
                hindi = spellings.get((state, english))
            if not hindi or not DEVANAGARI_NAME.fullmatch(hindi) or key in names:
                raise ValueError(f"Missing, invalid or duplicate Hindi name for {key}: {hindi!r}")
            names[key] = {"hi": unicodedata.normalize("NFC", hindi), "source": (
                "transliterated" if needs_review else "osm_name_hi"), "needsReview": needs_review}
    if overrides:
        raise ValueError(f"Unknown name overrides: {', '.join(overrides)}")
    for key, entries in aliases.items():
        if key not in names or not isinstance(entries, list) or not all(
            isinstance(entry, str) and entry.strip() and DEVANAGARI_NAME.fullmatch(entry)
            for entry in entries
        ):
            raise ValueError(f"Invalid Hindi search aliases for {key}")
        names[key]["searchAliases"] = list(dict.fromkeys(unicodedata.normalize("NFC", entry) for entry in entries))
    return names


if __name__ == "__main__":
    names = build()
    lines = [f"  {json.dumps(key)}: {json.dumps(value, ensure_ascii=False)}" for key, value in sorted(names.items())]
    (ROOT / "config/geo/names.json").write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")
