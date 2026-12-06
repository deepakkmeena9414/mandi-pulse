"""Run a dated live collection or replay a fixture."""

import argparse
import fcntl
import os
import sys
from contextlib import ExitStack
from dataclasses import replace
from datetime import date
from pathlib import Path

from .archive import Archive
from .codec import IST, ROOT, parse_iso_date, parse_timestamp, utc_now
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


def _slot_command(args) -> int:
    from .slot import STORE_ERRORS, Schedule, finish_slot, prepare_slot, recover_slot, route

    def output(**fields: str) -> None:
        if path := os.environ.get("GITHUB_OUTPUT"):
            with Path(path).open("a") as stream:
                for key, value in fields.items():
                    stream.write(f"{key}={value}\n")

    def bundle_saved() -> None:
        output(bundle_saved="true")

    def job_id() -> str:
        return f"{int(os.environ['GITHUB_RUN_ID'])}-{int(os.environ['GITHUB_RUN_ATTEMPT'])}"

    try:
        if args.command == "slot-prepare":
            if os.environ["GITHUB_REF"] != "refs/heads/main":
                raise ValueError("Capture dispatch requires main")
            schedule = Schedule()
            event = os.environ["GITHUB_EVENT_NAME"]
            marker = os.environ.get("SCHEDULED_SLOT_IST", "")
            mode = route(os.environ.get("REQUESTED_MODE", ""), os.environ.get("DEFAULT_CAPTURE_MODE", ""),
                         event, os.environ.get("CAPTURE_CRON", ""), marker, os.environ.get("REQUESTED_DATE", ""),
                         os.environ.get("RECOVER") == "true", schedule)
            role = False
            scope = ""
            if mode == "slot":
                started = parse_timestamp(os.environ["CAPTURE_STARTED_AT"])
                fallback = event == "schedule"
                slot_key = schedule.slot(started, marker, fallback=fallback).isoformat(timespec="seconds")
                scope = f"slot {slot_key}"
                output(scope=scope)
                mode, role = prepare_slot(args.ticket, started=started, marker=marker, fallback=fallback,
                                          job=job_id(), schedule=schedule)
            output(mode=mode, role=str(role).lower())
            return 0
        if args.command == "slot-recover":
            if not recover_slot(args.date, args.archive_dir, args.output_dir, args.prior_dir,
                                job=job_id(), bundle_saved=bundle_saved, now=utc_now()):
                output(archive_only="true")
            return 0
        return finish_slot(args.ticket, args.archive_dir, args.output_dir, args.prior_dir,
                           transport_failure=args.transport_failure,
                           fallback_enabled=args.fallback_enabled, bundle_saved=bundle_saved)
    except (CaptureError, *STORE_ERRORS):
        # Storage or validation errors may contain unsanitized repository responses or local paths.
        print("Slot capture stopped: invalid dispatch, unreadable allowance or unavailable capture storage.",
              file=sys.stderr)
        return 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)
    command = subcommands.add_parser("run", help="Collect, screen and publish a complete dated capture")
    command.add_argument("--date", type=_date_argument, help="IST arrival date, defaults to today in IST")
    command.add_argument("--offline", type=Path, metavar="FIXTURE")
    command.add_argument("--seed", action="store_true", help="Label the offline capture as seed data")
    command.add_argument("--archive-dir", type=Path, default=ROOT / "data/archive")
    command.add_argument("--output-dir", type=Path, default=ROOT / "pipeline/dist")
    prepare = subcommands.add_parser("slot-prepare", help="Validate the trigger and reserve slot allowance")
    prepare.add_argument("--ticket", type=Path, required=True)
    slot = subcommands.add_parser("slot-run", help="Run and commit a reserved two-feed slot")
    slot.add_argument("--ticket", type=Path, required=True)
    slot.add_argument("--transport-failure", choices=("aws_role_assumption_failed", "proxy_allowance_exhausted"))
    slot.add_argument("--fallback-enabled", action="store_true")
    recovery = subcommands.add_parser("slot-recover", help="Rebuild a slot bundle from verified archive receipts")
    recovery.add_argument("--date", type=_date_argument, required=True)
    for slot_command in (slot, recovery):
        slot_command.add_argument("--archive-dir", type=Path, required=True)
        slot_command.add_argument("--output-dir", type=Path, required=True)
        slot_command.add_argument("--prior-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.command != "run":
        return _slot_command(args)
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
