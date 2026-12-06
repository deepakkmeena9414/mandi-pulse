"""Freeze the exact place tuples from the four nationwide audit inputs."""

import argparse
import gzip
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

from pipeline.archive import write_json
from pipeline.codec import ROOT, decode, parse_arrival

AUDIT_INPUTS = (
    ("daily", "data/snapshots/2026-11-29.json"),
    ("daily", "pipeline/.tmp/audit/daily-2026-12-06-1515ist.json.gz"),
    ("historical", "pipeline/.tmp/audit/hist-2026-11-29.json"),
    ("historical", "pipeline/.tmp/audit/hist-2026-12-04.json"),
)
INVENTORY = ROOT / "data/geo/inventory-2026-12-06.json"


def build(root: Path = ROOT) -> dict:
    districts = defaultdict(Counter)
    markets = defaultdict(Counter)
    inputs = []
    for feed, relative in AUDIT_INPUTS:
        data = (root / relative).read_bytes()
        document = decode(gzip.decompress(data) if relative.endswith(".gz") else data)
        rows = document["records"] if isinstance(document, dict) else document
        inputs.append({"feed": feed, "file": relative, "rows": len(rows), "sha256": sha256(data).hexdigest()})
        fields = ("state", "district", "market", "arrival_date")
        if feed == "historical":
            fields = ("State", "District", "Market", "Arrival_Date")
        for row in rows:
            state, district, market, arrival = (row[field] for field in fields)
            if any(not isinstance(label, str) or not label.strip() for label in (state, district, market)):
                raise ValueError(f"Invalid place label in {relative}")
            observation = feed, parse_arrival(arrival).isoformat()
            districts[state, district][observation] += 1
            markets[state, district, market][observation] += 1

    def freeze(entries):
        return [{"sourceTuple": source, "observations": [
            {"feed": feed, "arrivalDate": day, "rows": count}
            for (feed, day), count in sorted(counts.items())
        ]} for source, counts in sorted(entries.items())]

    return {"schema": 1, "inputs": inputs, "districts": freeze(districts), "markets": freeze(markets)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=INVENTORY)
    write_json(parser.parse_args().output, build())
