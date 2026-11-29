"""Run a dated live collection or replay a fixture."""

import argparse
import fcntl
import sys
from contextlib import ExitStack
from dataclasses import replace
from datetime import date
from pathlib import Path

from .archive import Archive
from .codec import IST, ROOT, parse_iso_date, utc_now
from .collect import CaptureError, LivePages, collect_pages, load_key, read_capture
from .coverage import Coverage
from .publish import publish, record_failure


def _date_argument(value: str) -> date:
    try:
        return parse_iso_date(value)
    except ValueError:
        raise argparse.ArgumentTypeError("Use YYYY-MM-DD") from None


def run(target: date, offline: Path | None, archive_path: Path, site: Path, *, seed: bool = False) -> dict:
    if seed and offline is None:
        raise ValueError("Seed data requires an offline fixture")
    if archive_path.resolve().is_relative_to(site.resolve()):
        raise ValueError("Archive directory must be outside the public output directory")
    config = Coverage(ROOT)
    attempted_at = utc_now()
    capture = None
    with ExitStack() as stack:
        try:
            archive_path.mkdir(parents=True, exist_ok=True)
            archive = Archive(archive_path)
            # Hold the lock through failure reporting when it can be acquired.
            lock = stack.enter_context((archive_path / ".run.lock").open("a"))
            fcntl.flock(lock, fcntl.LOCK_EX)
            attempted_at = utc_now()
            if offline is not None:
                capture = read_capture(offline, target)
                if seed:
                    capture = replace(capture, seed=True)
                attempted_at = capture.fetched_at
            else:
                capture = collect_pages(target, LivePages(load_key(ROOT), target))
            receipt = archive.store(capture, config)
            return publish(archive, site, config, attempted_at, receipt)
        except CaptureError as error:
            failure = error
            attempted_at = error.attempted_at or attempted_at
        except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
            failure = CaptureError("archive_or_publish_failed", expected=len(capture.records) if capture else None,
                                   received=len(capture.records) if capture else 0,
                                   updated=capture.source_updated_at if capture else None)
        record_failure(site, config, attempted_at, target, failure)
        raise failure from None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)
    command = subcommands.add_parser("run", help="Collect, screen and publish a complete dated capture")
    command.add_argument("--date", type=_date_argument, help="IST arrival date, defaults to today in IST")
    command.add_argument("--offline", type=Path, metavar="FIXTURE")
    command.add_argument("--seed", action="store_true", help="Label the offline capture as seed data")
    command.add_argument("--archive-dir", type=Path, default=ROOT / "data/archive")
    command.add_argument("--output-dir", type=Path, default=ROOT / "pipeline/dist")
    args = parser.parse_args()
    if args.seed and args.offline is None:
        command.error("--seed requires --offline")
    target = args.date or utc_now().astimezone(IST).date()
    try:
        manifest = run(target, args.offline, args.archive_dir, args.output_dir, seed=args.seed)
    except CaptureError as error:
        print(f"{target}: {error.status} ({error})", file=sys.stderr)
        return 1
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        print(f"{target}: pipeline configuration or storage unavailable", file=sys.stderr)
        return 1
    print(f"{manifest['arrivalDate']}: {manifest['releaseId']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
