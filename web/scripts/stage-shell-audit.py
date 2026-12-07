"""Stage the same offline rolling v2 inputs used by the publisher's Hindi gate."""

import argparse
from datetime import date, datetime, timedelta
import gzip
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

# Allow invocation from web/ as well as from the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pipeline.archive import Archive
from pipeline.codec import ROOT, decode
from pipeline.coverage import Registry
from pipeline.observations import replay_window
from pipeline.publish import publish_v2
from pipeline.tests.test_v2_comparison import THROUGH, ZONE, source_receipt
from pipeline.v2.comparison import AttemptHealth

DAYS = (
    (date(2026, 11, 29), "historical", "hist-2026-11-29.json",
     "755521bb2c90c772b486ab501e3a1eb8a7f84ce5ade23fd8bbe801cb533fca3d"),
    (date(2026, 12, 4), "historical", "hist-2026-12-04.json",
     "f0d6d06badbe8deba86a580ebc6d48003148e1ccaeb8fbbe9612f33eeb2f202b"),
    (THROUGH, "daily", "daily-2026-12-06-1515ist.json.gz",
     "5506611c18ebaa6f88b40614f3a1d858c0623117bd5d24a333d6a53ffe8794cd"),
)


def stage(site: Path, audit: Path) -> None:
    for _, _, name, _ in DAYS:
        if not (audit / name).is_file():
            print(f"SKIP: Optional full-volume input {name} is absent")
            return

    registry = Registry(ROOT / "config/registry")
    with TemporaryDirectory() as tmp:
        archive = Archive(Path(tmp))
        inventory = {THROUGH - timedelta(days=age): [] for age in range(30)}
        for arrival, feed, name, pin in DAYS:
            raw = (audit / name).read_bytes()
            if sha256(raw).hexdigest() != pin:
                raise ValueError(f"Audit checksum mismatch: {name}")
            data = decode(gzip.decompress(raw) if name.endswith(".gz") else raw)
            rows = data["records"] if isinstance(data, dict) else data
            inventory[arrival].append(source_receipt(archive, arrival, feed, rows))
        window = replay_window(archive, THROUGH, registry, execution_day=THROUGH, inventory=inventory)
        health = AttemptHealth(datetime.combine(THROUGH, datetime.min.time(), ZONE), "pending")
        publish_v2(window, site, registry, health=health)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    parser.add_argument("--audit-dir", type=Path, default=ROOT / "pipeline/.tmp/audit")
    args = parser.parse_args()
    stage(args.site, args.audit_dir)
