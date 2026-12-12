"""Reconcile capture and public freshness incidents using the GitHub REST API."""

import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from http.client import HTTPException
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import urlencode, urljoin
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile

from pipeline.archive import Receipt
from pipeline.codec import IST, ROOT, decode, digest, parse_iso_date, parse_timestamp, read_json, utc_now
from pipeline.collect import SOURCES, SourceId
from pipeline.coverage import Registry
from pipeline.reporting import CROP_REPORT_WINDOW_DAYS
from pipeline.screen import screen_receipt
from pipeline.slot import SNAPSHOT, ControlReleases, Journal, Schedule
from scripts.ci.releases import BUNDLE_ASSET, INVENTORY, PAIR_ASSET, RETENTION, Releases

LATEST_URL = "https://deepakkmeena9414.github.io/mandi-pulse/data/v1/latest.json"
PAGES = LATEST_URL.removesuffix("data/v1/latest.json")
CAPTURE_RUNS = "/actions/workflows/capture.yml/runs"
FAILED = {"failure", "timed_out", "startup_failure"}
LIVE_STEP = "Collect, screen, archive and publish"
SLOT_LIVE_STEP = "Run and commit the reserved two-feed slot"
SAVED_BUNDLE = "Confirm capture bundle saved"
ARCHIVE_STEP = "Rebuild the public bundle from the archived receipt"
SLOT_ARCHIVE_STEP = "Rebuild the slot bundle from verified archive receipts"
DISPATCH_INPUT_STEPS = {"Validate the trigger and reserve slot allowance",
                        "Restore raw history and resolve the target date"}
READ_ERRORS = (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError)
GOOD_CHECKS = {"ok", "unchanged"}
DAY = timedelta(days=1)
GRACE = timedelta(hours=4)
BOT = "github-actions[bot]"


class AlertValidationError(ValueError):
    """An operator-facing diagnostic built from local, trusted text."""


class ConflictingCaptureOutcomes(AlertValidationError):
    def __init__(self, message: str, *, scope: str | None = None) -> None:
        super().__init__(message)
        self.scope = scope


def request_json(url: str, *, token: str | None = None, method: str = "GET", payload=None):
    request = Request(url, method=method, data=json.dumps(payload).encode() if payload is not None else None,
                      headers={"Accept": "application/json", "User-Agent": "MandiPulse-Operations",
                               "Cache-Control": "no-cache", "Content-Type": "application/json"})
    if token:
        request.add_unredirected_header("Authorization", f"Bearer {token}")
        request.add_header("X-GitHub-Api-Version", "2022-11-28")
    try:
        with urlopen(request, timeout=15) as response:
            return decode(response.read())
    except HTTPError as error:
        error.close()
        raise


@dataclass(frozen=True)
class Freshness:
    arrival: date
    fetched: datetime
    expected: datetime
    age: timedelta
    seed: bool

    @property
    def stale(self) -> bool:
        return self.seed or self.arrival < self.expected.date() or self.fetched < self.expected

    def facts(self) -> str:
        return (
            f"- Arrival date (IST): {self.arrival}\n"
            f"- Last fetch (IST): {self.fetched.astimezone(IST).isoformat(timespec='seconds')}"
            f"{' (seed fixture)' if self.seed else ''}\n"
            f"- Expected slot after 4-hour grace (IST): {self.expected.isoformat(timespec='minutes')}\n"
        )


def _public_timestamp(value: str) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError("Expected a public UTC timestamp")
    return parse_timestamp(value)


def assess_freshness(manifest: dict, checked_at: datetime, schedule: list[str]) -> Freshness:
    """Use the most recent pilot slot whose legacy grace period has elapsed."""
    arrival, fetched = pointer_dates(manifest, checked_at, 1)
    cutoff = (checked_at - GRACE).astimezone(IST)
    slots = sorted(time.fromisoformat(slot) for slot in schedule)
    if not slots or any(slot.tzinfo is not None for slot in slots):
        raise ValueError("Invalid IST schedule")
    today = [datetime.combine(cutoff.date(), slot, IST) for slot in slots]
    previous = datetime.combine(cutoff.date() - DAY, slots[-1], IST)
    expected = max(slot for slot in [previous, *today] if slot <= cutoff)
    return Freshness(arrival, fetched, expected, checked_at - fetched, manifest.get("captureKind") == "seed")


def pointer_dates(manifest: dict, checked_at: datetime, schema: int) -> tuple[date, datetime]:
    if not isinstance(manifest, dict) or type(manifest.get("schemaVersion")) is not int or manifest["schemaVersion"] != schema:
        raise ValueError("Invalid public manifest schema")
    for field in ("releaseId", "configRevision"):
        value = manifest.get(field)
        if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", value):
            raise ValueError(f"Invalid public manifest {field}")
    base = f"data/v{schema}/r/{manifest['releaseId']}/"
    if manifest.get("basePath") != base or manifest.get("cataloguePath") != base + "catalogue.json":
        raise ValueError("Invalid public manifest paths")
    if schema == 1 and "sourceUpdatedAt" not in manifest:
        raise ValueError("Missing public manifest sourceUpdatedAt")
    if manifest.get("sourceUpdatedAt") is not None:
        _public_timestamp(manifest["sourceUpdatedAt"])
    arrival = parse_iso_date(manifest["arrivalDate"])
    fetched = _public_timestamp(manifest["fetchedAt"])
    if fetched > checked_at or arrival > fetched.astimezone(IST).date():
        raise ValueError("Invalid public manifest dates")
    return arrival, fetched


class GitHub:
    def __init__(self, api: str, server: str, repo: str, token: str):
        self.api = f"{api}/repos/{repo}"
        self.web = f"{server}/{repo}"
        self.repo = repo
        self.token = token

    def request(self, path: str, *, method: str = "GET", payload=None):
        return request_json(self.api + path, token=self.token, method=method, payload=payload)

    def pages(self, path: str, key: str | None = None, **query):
        page = 1
        while True:
            result = self.request(f"{path}?{urlencode(dict(query, per_page=100, page=page))}")
            rows = result[key] if key else result
            yield from rows
            if len(rows) < 100:
                return
            page += 1

    def ensure_label(self, label: str) -> None:
        try:
            self.request(f"/labels/{label}")
        except HTTPError as error:
            if error.code != 404:
                raise
            self.request("/labels", method="POST", payload={"name": label, "color": "b60205"})

    def open_issue(self, label: str) -> dict | None:
        marker = f"<!-- mandi-pulse:{label} -->"
        return next((item for item in self.pages("/issues", state="open", labels=label)
                     if "pull_request" not in item and (item.get("user") or {}).get("login") == BOT
                     and (item.get("body") or "").startswith(marker)), None)

    def reconcile(self, label: str, title: str, *, incident: str | None, recovery: str = "",
                  can_change: Callable[[dict], bool] | None = None) -> None:
        if incident is None and not recovery:
            raise ValueError("Missing recovery evidence")
        issue = self.open_issue(label)
        if issue is not None and can_change is not None and not can_change(issue):
            return
        self.apply_issue(label, title, issue, incident, recovery)

    def apply_issue(self, label: str, title: str, issue: dict | None,
                    incident: str | None, recovery: str) -> None:
        marker = f"<!-- mandi-pulse:{label} -->"
        if incident is not None:
            body = f"{marker}\n\n{incident}"
            if issue is None:
                self.ensure_label(label)
                self.request("/issues", method="POST", payload={"title": title, "body": body, "labels": [label]})
            elif issue["body"] != body:
                self.request(f"/issues/{issue['number']}", method="PATCH", payload={"body": body})
        elif issue is not None:
            path = f"/issues/{issue['number']}"
            # A retry after a failed close should reuse the recovery comment.
            if not any(comment.get("body") == recovery and (comment.get("user") or {}).get("login") == BOT
                       for comment in self.pages(path + "/comments")):
                self.request(path + "/comments", method="POST", payload={"body": recovery})
            self.request(path, method="PATCH", payload={"state": "closed", "state_reason": "completed"})

    def capture_status(self) -> str:
        try:
            runs = request_json(self.api + CAPTURE_RUNS + "?branch=main&per_page=1")["workflow_runs"]
            if runs:
                run = runs[0]
                state = run["conclusion"] or run["status"]
                return f"[Latest capture run]({self.web}/actions/runs/{int(run['id'])}) is {state}."
        except (OSError, HTTPException, ValueError, KeyError, TypeError):
            pass
        return f"Latest run status unavailable. [Check capture runs]({self.web}/actions/workflows/capture.yml)."


def watchdog(github: GitHub, *, public: tuple[dict, dict] | None = None,
             checked_at: datetime | None = None, schedule: Schedule | None = None,
             retention: dict | None = None) -> datetime | None:
    # Keep the pilot freshness check usable on its own. The hosted watchdog
    # supplies the already verified public pointer and its matching health.
    if public is None:
        manifest = request_json(f"{LATEST_URL}?watchdog={int(utc_now().timestamp())}")
        checked_at = utc_now()
        pointer_dates(manifest, checked_at, 1)
        catalogue_url = urljoin(LATEST_URL, manifest["cataloguePath"].removeprefix("data/v1/"))
        catalogue = request_json(catalogue_url)
        validate_catalogue(catalogue, manifest, 1)
        health = None
    else:
        manifest, health = public
    freshness = assess_freshness(manifest, checked_at, pilot_times(schedule or Schedule()))
    verified = False
    health_live = False
    if health is not None:
        issue = github.open_issue("data-stale")
        _, status = pilot_run_evidence(github, freshness, checked_at)
        summary(status)
        health_live = (public_live(manifest, health) and health.get("status") == "ok"
                       and dated_observation(manifest, health, {"targetDate": str(freshness.expected.date())}))
        if not freshness.stale:
            verified = (health_live and freshness.fetched.astimezone(IST).date() == freshness.arrival
                        and live_publication_verified(github, freshness.fetched, checked_at,
                                                      public=public, retention=retention))
        if not freshness.stale and (not verified or not health_live):
            if issue:
                summary("Pilot data looks current. Live recovery evidence is still unknown.")
            return None
    incident = None
    if freshness.stale:
        age_hours = freshness.age.total_seconds() / 3600
        if health is None:
            status = github.capture_status()
        incident = (
            f"Pages is missing a live capture for the expected slot.\n\n{freshness.facts()}"
            f"- Data age at {checked_at.astimezone(IST).isoformat(timespec='minutes')}: {age_hours:.1f} hours\n"
            f"- {status}\n\n"
            f"Check the hosted capture run and the Mumbai proxy logs. "
            f"[Dispatch Capture mandi data]({github.web}/actions/workflows/capture.yml) on main, "
            "then check that Deploy Pages succeeds.\n"
        )
    title = "Published mandi data is overdue"
    recovery = f"Pages is serving a fresh live capture.\n\n{freshness.facts()}"
    if health is None:
        github.reconcile("data-stale", title, incident=incident, recovery=recovery)
    else:
        github.apply_issue("data-stale", title, issue, incident, recovery)
    return freshness.fetched if verified and health_live else None


def validate_catalogue(catalogue: dict, manifest: dict, schema: int) -> None:
    if (not isinstance(catalogue, dict) or type(catalogue.get("schemaVersion")) is not int
            or catalogue["schemaVersion"] != schema or catalogue.get("releaseId") != manifest["releaseId"]
            or catalogue.get("configRevision", manifest["configRevision"]) != manifest["configRevision"]):
        raise ValueError("Invalid public catalogue identity")


def pilot_times(schedule: Schedule) -> list[str]:
    minute, hours, *_ = schedule.legacy_cron.split()
    return [datetime.combine(date(2000, 1, 1), time(int(hour), int(minute)), UTC)
            .astimezone(IST).strftime("%H:%M") for hour in hours.split(",")]


def summary(message: str) -> None:
    print(message)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(path).open("a") as stream:
            stream.write(f"- {message}\n")


@dataclass(frozen=True)
class Signal:
    label: str
    path: str
    when: datetime
    message: str
    healthy: bool = False


INCIDENT_TITLES = {
    "primary-clock": "Primary IST clock delivery missed",
    "historical-final": "Yesterday's historical final missed its deadline",
    "daily-observation": "Afternoon daily observation missed its deadline",
    "daily-evening": "Evening daily check missed its deadline",
    "historical-collapse": "Historical final held for reporting collapse",
    "source-attempt": "Supplemental live source check failed",
    "state-reporting": "State reporting anomaly",
    "screening-anomaly": "Receipt screening anomaly",
    "pages-publish": "Public Pages release failed verification",
    "archive-recovery": "Mandi archive recovery failed",
}


def reconcile_signals(github: GitHub, signals: list[Signal]) -> None:
    """Keep unresolved paths in a single issue for each class, even across unknown checks."""
    for label, title in INCIDENT_TITLES.items():
        findings = [signal for signal in signals if signal.label == label]
        if not findings:
            continue
        issue = github.open_issue(label)
        pending = {}
        if issue:
            marker = re.search(r"(?m)^<!-- paths: (.+) -->$", issue["body"])
            if marker is None:
                raise ValueError("Incident paths missing")
            pending = json.loads(marker[1])
        previous = dict(pending)
        resolved = []
        for signal in sorted(findings, key=lambda item: item.when):
            old = pending.get(signal.path)
            if old and signal.when <= parse_timestamp(old[0]):
                continue
            if not signal.healthy:
                pending[signal.path] = [signal.when.isoformat(), signal.message]
            elif old:
                del pending[signal.path]
                resolved.append(signal.message)
        if pending != previous:
            body = None
            if pending:
                marker = json.dumps(pending, sort_keys=True, ensure_ascii=True)
                body = f"<!-- paths: {marker} -->\n\n" + "\n".join(
                    f"- {message}" for _, message in sorted(pending.values()))
                body += f"\n\n[Operations runbook]({github.web}/blob/main/docs/operations.md)"
            github.apply_issue(label, title, issue, body, "\n".join(resolved))


MAX_RUN_PAGES = 5
CLOCK_TARGETS = {
    "capture.yml": "Capture mandi data",
    "freshness-watchdog.yml": "Watch published data freshness",
}


def run_listing(github: GitHub, workflow: str, event: str, start: datetime,
                end: datetime) -> list[dict] | None:
    """Return None unless the filtered, bounded query is complete."""
    rows = {}
    count = None
    # GitHub's created filter uses inclusive UTC bounds with second precision.
    def utc(clock: datetime) -> str:
        return clock.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")

    try:
        for page in range(1, MAX_RUN_PAGES + 1):
            query = urlencode({"branch": "main", "event": event, "created": f"{utc(start)}..{utc(end)}",
                               "per_page": 100, "page": page})
            result = github.request(f"/actions/workflows/{workflow}/runs?{query}")
            total, batch = result["total_count"], result["workflow_runs"]
            if (type(total) is not int or not 0 <= total <= 100 * MAX_RUN_PAGES
                    or (count is not None and total != count) or not isinstance(batch, list)
                    or len(batch) != min(100, max(0, total - len(rows)))):
                return None
            count = total
            for run in batch:
                run_id = run["id"]
                created = parse_timestamp(run["created_at"])
                if (type(run_id) is not int or run_id in rows or run["head_branch"] != "main"
                        or run["event"] != event or not isinstance(run["display_title"], str)
                        or not isinstance(run["status"], str)
                        or not start.replace(microsecond=0) <= created <= end):
                    return None
                if (run.get("head_repository") or {}).get("full_name") != github.repo:
                    return None
                if run.get("run_started_at"):
                    parse_timestamp(run["run_started_at"])
                rows[run_id] = run
            if len(rows) == count:
                return list(rows.values())
    except READ_ERRORS:
        return None
    return None


def recent_slots(times: tuple[time, ...], cutoff: datetime) -> list[datetime]:
    local = cutoff.astimezone(IST)
    today = [datetime.combine(local.date(), clock, IST) for clock in times]
    return sorted(slot if slot <= local else slot - DAY for slot in today)


def watchdog_times() -> tuple[time, ...]:
    template = read_json(ROOT / "infra/aws/dispatcher/dispatcher.json")
    properties = template["Resources"]["Watchdog"]["Properties"]
    minute, hours, *_ = properties["ScheduleExpression"].removeprefix("cron(").split()
    if properties["ScheduleExpressionTimezone"] != "Asia/Kolkata":
        raise ValueError("Unexpected watchdog clock time zone")
    return tuple(time(int(hour), int(minute)) for hour in hours.split(","))


def run_link(github: GitHub, run: dict) -> str:
    return f"[run {int(run['id'])}]({github.web}/actions/runs/{int(run['id'])})"


def delivery_signals(github: GitHub, schedule: Schedule, checked_at: datetime,
                     active: bool) -> tuple[list[Signal], dict[str, str]]:
    if not active:
        summary("primary clock not activated")
        return [], {}
    signals, capture_delivery = [], {}
    for workflow, times in (("capture.yml", schedule.times), ("freshness-watchdog.yml", watchdog_times())):
        due = sorted(recent_slots(times, checked_at - schedule.delay))
        pending = sorted(slot for slot in recent_slots(times, checked_at) if slot + schedule.delay > checked_at)
        slots = due + pending
        runs = run_listing(github, workflow, "workflow_dispatch", min(slots) - schedule.tolerance, checked_at)
        for slot in slots:
            key = slot.isoformat(timespec="seconds")
            label = f"{workflow} {key}"
            after_grace = slot + schedule.delay <= checked_at
            path = f"{workflow} {slot:%H:%M}"
            if runs is None:
                detail = f"{label} delivery unknown. The Actions lookup did not cover the slot."
            else:
                matches = [run for run in runs if run["display_title"] == f"{CLOCK_TARGETS[workflow]} {key}"
                           and parse_timestamp(run["created_at"]) >= slot - schedule.tolerance]
                if matches:
                    run = min(matches, key=lambda row: parse_timestamp(row["created_at"]))
                    created = parse_timestamp(run["created_at"]).astimezone(IST)
                    detail = f"{label} delivered. {run_link(github, run)} created {created.isoformat()}, {run['status']}."
                    if run["status"] in {"queued", "requested", "waiting", "pending"}:
                        minutes = max(0, int((checked_at - created).total_seconds() // 60))
                        detail += f" Actions queue wait at least {minutes} min."
                    elif run["status"] == "in_progress":
                        detail += " Runner in progress. Source and Pages outcomes are still separate."
                    if run.get("run_started_at") and run["status"] in {"in_progress", "completed"}:
                        started = parse_timestamp(run["run_started_at"]).astimezone(IST)
                        minutes = max(0, int((started - created).total_seconds() // 60))
                        detail += f" Started {started.isoformat()} after {minutes} min in the Actions queue."
                    if after_grace:
                        # Order by slot rather than by the time this watchdog happened to run.
                        signals.append(Signal("primary-clock", path, slot + schedule.tolerance, detail, True))
                elif after_grace:
                    detail = f"{label} missing after grace. The complete Actions lookup found no exact title."
                    signals.append(Signal("primary-clock", path, slot, detail))
                else:
                    detail = f"{label} awaiting delivery within grace."
            if workflow == "capture.yml":
                capture_delivery[key] = detail
            summary(detail)
    return signals, capture_delivery


class BadPointer(ValueError):
    """Confirmed public release inconsistency."""


def read_public(schema: int, checked_at: datetime) -> tuple[dict, dict]:
    suffix = f"?watchdog={int(checked_at.timestamp())}"
    try:
        manifest = request_json(f"{PAGES}data/v{schema}/latest.json{suffix}")
        pointer_dates(manifest, checked_at, schema)
        catalogue = request_json(PAGES + manifest["cataloguePath"])
        immutable = request_json(PAGES + manifest["basePath"] + "manifest.json")
        health = request_json(f"{PAGES}data/v{schema}/health.json{suffix}")
        validate_catalogue(catalogue, manifest, schema)
        if (immutable != manifest or type(health["schemaVersion"]) is not int or health["schemaVersion"] != schema
                or any(health["lastComplete"].get(field) != manifest.get(field)
                       for field in ("releaseId", "arrivalDate", "fetchedAt", "captureKind"))):
            raise BadPointer("Release identity mismatch")
        if schema == 1:
            _public_timestamp(health["attemptedAt"])
            parse_iso_date(health["targetDate"])
            if not isinstance(health["status"], str):
                raise ValueError("Invalid public attempt outcome")
            if not isinstance(health["missingDates"], list):
                raise ValueError("Missing pilot date coverage")
            for day in health["missingDates"]:
                parse_iso_date(day)
        else:
            days = manifest["days"]
            if not isinstance(days, list) or not days:
                raise ValueError("Missing national date coverage")
            covered = [parse_iso_date(item["date"]) for item in days]
            if (covered != sorted(set(covered)) or covered[-1].isoformat() != manifest["arrivalDate"]
                    or (covered[-1] - covered[0]).days >= CROP_REPORT_WINDOW_DAYS):
                raise ValueError("Invalid national date horizon")
            for day, item in zip(covered, days):
                status, receipt = item["dayStatus"], item["historicalReceiptId"]
                if status == "so_far" and receipt is None and item["finalizedAt"] is None:
                    continue
                if (status != "final" or not isinstance(receipt, str) or not re.fullmatch(r"[0-9a-f]{64}", receipt)
                        or not day < _public_timestamp(item["finalizedAt"]).astimezone(IST).date()
                        or _public_timestamp(item["finalizedAt"]) > _public_timestamp(manifest["fetchedAt"])):
                    raise ValueError("Invalid national date status")
            _public_timestamp(health["dueSlot"]["scheduledAt"])
            if (health["dueSlot"]["status"] not in {"pending", "ok", "late", "failed"}
                    or not isinstance(health["feeds"], list)):
                raise ValueError("Invalid national slot status")
            seen = set()
            for feed in health["feeds"]:
                key = feed["source"], parse_iso_date(feed["targetDate"])
                stamp = _public_timestamp(feed["checkedAt"])
                if (key in seen or key[0] not in SOURCES or stamp > checked_at
                        or stamp.astimezone(IST).date() < key[1]
                        or feed["status"] not in GOOD_CHECKS | {"awaiting_final", "empty", "partial", "failed"}):
                    raise ValueError("Invalid national feed check")
                seen.add(key)
    except HTTPError as error:
        if error.code == 404:
            raise BadPointer("A required public release object returned HTTP 404") from error
        raise
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise BadPointer("Public pointer, catalogue or health failed verification") from error
    return manifest, health


def public_live(manifest: dict, health: dict) -> bool:
    return (manifest.get("captureKind") != "seed" and health.get("deploymentNote") != "operator_rollback")


def dated_observation(manifest: dict, health: dict, item: dict) -> bool:
    target = item["targetDate"]
    arrival = parse_iso_date(manifest["arrivalDate"])
    if not 0 <= (arrival - parse_iso_date(target)).days < CROP_REPORT_WINDOW_DAYS:
        return False
    if manifest["schemaVersion"] == 1:
        return target not in health["missingDates"]
    entry = next((day for day in manifest["days"] if day["date"] == target), None)
    return entry is not None and (item["sourceId"] != "historical" or (
        entry["dayStatus"] == "final" and entry["historicalReceiptId"] == item["receiptSha256"]))


def journal_retry_attempts(journal: Journal, schedule: Schedule, checked_at: datetime) -> Iterator[dict]:
    """Read overwritten checks from immutable commits, including across IST month rollover."""
    state = journal.state
    keys = {check.slot.isoformat() for check in due_checks(schedule, checked_at)} & state["slots"].keys()
    sequence = state.get("sequence", 0)
    for tag in sorted(journal.storage.releases, reverse=True):
        if not keys:
            break
        snapshots = sorted(((int(match[1]), match[2], asset)
                            for name, asset in journal.storage.assets(tag).items()
                            if (match := SNAPSHOT.fullmatch(name)) and int(match[1]) < sequence), reverse=True)
        for number, checksum, asset in snapshots:
            if number != sequence - 1:
                raise ValueError("Incomplete prior journal sequence")
            old = decode(journal.read_asset(asset, checksum))
            if old["sequence"] != number:
                raise ValueError("Prior journal sequence mismatch")
            slots = old["slots"]
            keys &= slots.keys()
            for key in keys:
                yield from slots[key].get("attempts", ())
            sequence = number
            if not keys:
                return


def slot_attempts(health: dict, journal: dict | None, *, prior: Iterable[dict] = ()) -> list[dict]:
    attempts = list(prior)
    if journal:
        for slot in journal["slots"].values():
            attempts.extend(slot.get("attempts", ()))
    attempts.extend(health.get("slotHealth", {}).get("attempts", ()))
    for source in health.get("sourceAttempts", {}).values():
        attempts.extend(source.values())
    unique = {(item["slot"], item["sourceId"], item["targetDate"], item["attemptedAt"]): item
              for item in attempts if item["purpose"] == "due"}
    return list(unique.values())


@dataclass(frozen=True)
class DueCheck:
    label: str
    slot: datetime
    target: date
    source: str


def due_checks(schedule: Schedule, checked_at: datetime) -> list[DueCheck]:
    checks = []
    for slot in sorted(recent_slots(schedule.times, checked_at - schedule.delay)):
        if slot.time() == schedule.times[0]:
            checks.append(DueCheck("historical-final", slot, slot.date() - DAY, "historical"))
        else:
            label = "daily-observation" if slot.time() == schedule.times[1] else "daily-evening"
            checks.append(DueCheck(label, slot, slot.date(), "daily"))
    return checks


def good_attempt(item: dict, target: date, source: str) -> bool:
    reference = item.get("receiptSha256")
    count = item.get("receivedRows")
    return (item["status"] in GOOD_CHECKS and type(count) is int and count > 0
            and count == item["expectedRows"] and isinstance(reference, str)
            and re.fullmatch(r"[0-9a-f]{64}", reference) is not None
            and (source != "historical"
                 or parse_timestamp(item["sourceUpdatedAt"]).astimezone(IST).date() > target))


def attempt_visible(item: dict, public_through: datetime | None,
                    by_feed: dict[tuple[str, str], datetime] | None = None) -> bool:
    if by_feed is not None:
        stamp = by_feed.get((item["sourceId"], item["targetDate"]))
        public_through = min(stamp, public_through) if stamp and public_through else None
    return public_through is not None and parse_timestamp(item["attemptedAt"]) <= public_through


def source_signals(schedule: Schedule, checked_at: datetime, attempts: list[dict],
                   arrival: date | None, public_through: datetime | None,
                   delivery: dict[str, str], *, rollback: bool = False,
                   by_feed: dict[tuple[str, str], datetime] | None = None,
                   fallback_health: bool = False,
                   has_observation: Callable[[dict], bool] | None = None) -> list[Signal]:
    def published(item: dict) -> bool:
        return (arrival is not None and arrival >= parse_iso_date(item["targetDate"])
                and (has_observation is None or has_observation(item)))

    signals = []
    for check in due_checks(schedule, checked_at):
        key = check.slot.isoformat(timespec="seconds")
        deadline = check.slot + schedule.delay
        matching = [item for item in attempts if item["sourceId"] == check.source
                    and item["targetDate"] == str(check.target) and item["slot"] == key
                    and check.slot <= parse_timestamp(item["attemptedAt"]) <= checked_at]
        good = [item for item in matching if good_attempt(item, check.target, check.source)]
        first_good = min(good, key=lambda item: parse_timestamp(item["attemptedAt"]), default=None)
        latest = max(matching, key=lambda item: parse_timestamp(item["attemptedAt"]), default=None)
        prefix = (f"{key} {check.source} {check.target}, deadline {deadline:%H:%M} IST")
        # A known failed recheck takes precedence over an earlier success for the slot.
        if latest and good_attempt(latest, check.target, check.source):
            observed = parse_timestamp(latest["attemptedAt"])
            first = parse_timestamp(first_good["attemptedAt"])
            status = latest["status"]
            detail = f"{prefix}. {status} at {observed.astimezone(IST).isoformat()}"
            if first < observed:
                detail += f". First verified check at {first.astimezone(IST).isoformat()}"
            dated = published(latest)
            visible = dated and attempt_visible(latest, public_through, by_feed)
            if first > deadline and check.source == "historical":
                late = f"{prefix}. First verified check at {first.astimezone(IST).isoformat()}, after deadline."
                signals.append(Signal(check.label, check.source, first, late + " " + delivery.get(key, "")))
                summary(late)
            else:
                if first > deadline:
                    detail += " The check completed after deadline."
                summary(detail)
                stamp = max(observed, deadline) + timedelta(microseconds=1)
                if visible:
                    signals.append(Signal(check.label, check.source, stamp, detail, True))
                elif not rollback and arrival is not None and not dated:
                    gap = f"{detail}. Pages lacks the required dated observation."
                    summary(gap)
                    signals.append(Signal(check.label, check.source, max(observed, deadline), gap))
            if visible:
                signals.append(Signal("pages-publish", check.label, observed + timedelta(microseconds=1),
                                      f"Verified {check.source} check and dated observation on Pages.", True))
            elif not rollback and arrival is not None:
                signals.append(Signal("pages-publish", check.label, observed,
                                      f"{detail}. Pages has yet to serve this live source check."))
            continue
        if latest:
            observed = parse_timestamp(latest["attemptedAt"])
            reason = latest.get("reason") or latest["status"]
            status = re.sub(r"[^a-z0-9_]", "", reason)[:80]
            detail = f"{prefix}. {status} at {observed.astimezone(IST).isoformat()}."
            expected, received = latest.get("expectedRows"), latest.get("receivedRows")
            if type(received) is int:
                detail += f" Rows received {received}, expected {expected if type(expected) is int else 'unknown'}."
            if check.target.weekday() == 6 and latest["status"] == "empty":
                detail += " Muted Sunday. Keep the dated gap and check the next matching live slot."
            if reason == "historical_collapse_hold":
                summary(detail)
                continue
            stamp = max(observed, deadline)
        elif fallback_health:
            summary(f"{prefix}. Source outcome unknown. Public health does not cover this slot.")
            continue
        else:
            detail = f"{prefix}. No verified live check for this source, date and slot."
            stamp = deadline
        detail += " " + delivery.get(key, "")
        summary(detail)
        signals.append(Signal(check.label, check.source, stamp, detail))
    # Supplemental checks have no deadline of their own. Report actual failed checks.
    for item in attempts:
        target = parse_iso_date(item["targetDate"])
        observed = parse_timestamp(item["attemptedAt"])
        if not checked_at - DAY <= observed <= checked_at:
            continue
        source = item["sourceId"]
        slot = parse_timestamp(item["slot"]).astimezone(IST)
        slot_age = (slot.date() - target).days
        if source == "daily" and slot_age == 0 and slot.time() == schedule.times[0]:
            path = "daily morning"
        elif source == "historical" and slot_age in (2, 3):
            path = f"historical {target}"
        else:
            path = None
        visible = published(item) and attempt_visible(item, public_through, by_feed)
        if path and item["status"] in {"failed", "partial"}:
            reason = re.sub(r"[^a-z0-9_]", "", item.get("reason") or item["status"])[:80]
            detail = f"{item['slot']} {source} {target} check failed with {reason}."
            signals.append(Signal("source-attempt", path, observed, detail))
            summary(detail)
        elif visible and good_attempt(item, target, source):
            # A later live check of this source and target can resolve a failed supplemental check.
            if source == "historical":
                path = f"historical {target}"
            if path:
                signals.append(Signal("source-attempt", path, observed, f"Live {path} check succeeded.", True))
        if source != "historical":
            continue
        if item.get("reason") == "historical_collapse_hold":
            detail = (f"{item['slot']} historical {target} held. "
                      f"{item['receivedRows']} rows received. Check the comparable row and market totals.")
            signals.append(Signal("historical-collapse", str(target), observed, detail))
            summary(detail)
        elif visible and good_attempt(item, target, "historical"):
            signals.append(Signal("historical-collapse", str(target), observed,
                                  f"Live historical final admitted for {target}.", True))
    return signals


def state_signals(check: DueCheck, current: dict, prior: list[dict],
                  counts: Callable[[dict], Counter], *, may_recover: bool) -> list[Signal]:
    if len(prior) < 3:
        summary(f"{check.source} {check.slot:%H:%M} IST state reporting is learning baseline ({len(prior)}/3).")
        return []
    current_counts = counts(current)
    prior_counts = [counts(item) for item in prior]
    observed = parse_timestamp(current["attemptedAt"])
    results = []
    for state in sorted(set().union(current_counts, *prior_counts)):
        baseline = median([sample[state] for sample in prior_counts])
        actual = current_counts[state]
        path = f"{check.source} {check.slot:%H:%M} {state}"
        if baseline >= 10 and (actual == 0 or actual * 10 <= baseline * 3
                              and prior_counts[0][state] * 10 <= baseline * 3):
            results.append(Signal("state-reporting", path, observed,
                                  f"{check.slot.isoformat()} {check.source} {check.target}, {state}: "
                                  f"{actual} raw rows, median {baseline:g} across {len(prior)} checks."))
        elif may_recover and baseline >= 10 and actual * 10 > baseline * 3:
            results.append(Signal("state-reporting", path, observed,
                                  f"{check.source} {check.slot:%H:%M} {state} returned to {actual} raw rows.", True))
    return results


def compare_states(schedule: Schedule, checked_at: datetime, attempts: list[dict],
                   counts: "ArchivedStateCounts", public_through: datetime | None,
                   by_feed: dict[tuple[str, str], datetime] | None, *,
                   has_observation: Callable[[dict], bool] | None = None) -> list[Signal]:
    signals = []
    for check in due_checks(schedule, checked_at):
        comparable = {}
        for item in attempts:
            target = parse_iso_date(item["targetDate"])
            slot = parse_timestamp(item["slot"]).astimezone(IST)
            observed = parse_timestamp(item["attemptedAt"])
            if (item["sourceId"] != check.source or slot.time() != check.slot.time() or target > check.target
                    or not slot <= observed <= checked_at
                    or slot.date() != target + (DAY if check.source == "historical" else timedelta())
                    or (target.weekday() >= 5) != (check.target.weekday() >= 5)):
                continue
            old = comparable.get(target)
            if old is None or observed > parse_timestamp(old["attemptedAt"]):
                comparable[target] = item
        current = comparable.pop(check.target, None)
        if not current or not good_attempt(current, check.target, check.source):
            continue
        prior = [comparable[day] for day in sorted(comparable, reverse=True)
                 if good_attempt(comparable[day], day, check.source)][:8]
        may_recover = (attempt_visible(current, public_through, by_feed)
                       and (has_observation is None or has_observation(current)))
        try:
            signals.extend(state_signals(check, current, prior, counts, may_recover=may_recover))
            if len(prior) >= 3:
                signals.extend(screening_signals(check, current, prior, counts.screening, may_recover=may_recover))
        except (subprocess.CalledProcessError, *READ_ERRORS):
            summary(f"{check.source} {check.slot:%H:%M} IST state reporting unknown. Raw receipt verification failed.")
    return signals


@dataclass(frozen=True)
class ScreeningCounts:
    conflict_keys: int
    unit_labels: frozenset[str]
    unresolved_identities: int


def screening_signals(check: DueCheck, current: dict, prior: list[dict], screening: Callable[[dict], ScreeningCounts],
                      *, may_recover: bool) -> list[Signal]:
    limits = read_json(ROOT / "config/capture-schedule.json")["screeningAnomaly"]
    actual = screening(current)
    samples = [screening(item) for item in prior]
    conflicts = median(sample.conflict_keys for sample in samples)
    identities = median(sample.unresolved_identities for sample in samples)
    known_labels = frozenset().union(*(sample.unit_labels for sample in samples))
    new_labels = len(actual.unit_labels - known_labels)
    metrics = (
        ("conflict keys", actual.conflict_keys >= limits["minimumConflictKeys"]
         and actual.conflict_keys > limits["conflictBaselineMultiplier"] * conflicts,
         f"{actual.conflict_keys} conflict keys, median {conflicts:g}"),
        ("unit labels", new_labels >= limits["minimumNewUnitLabels"],
         f"{new_labels} new unit labels out of {len(actual.unit_labels)} pending labels"),
        ("unresolved identities", actual.unresolved_identities - identities >= limits["minimumIdentityIncrease"],
         f"{actual.unresolved_identities} unresolved identities, median {identities:g}"),
    )
    stamp = parse_timestamp(current["attemptedAt"])
    prefix = f"{check.source} {check.slot:%H:%M}"
    signals = []
    for metric, anomalous, detail in metrics:
        if anomalous or may_recover:
            signals.append(Signal("screening-anomaly", f"{prefix} {metric}", stamp,
                                  f"{prefix} IST {check.target}: {detail}. {current['receivedRows']} raw rows, "
                                  f"{len(samples)} comparable checks.", not anomalous))
    return signals


def receipt_screening(rows: list[dict], day: date, source: SourceId, registry: Registry) -> ScreeningCounts:
    screen = screen_receipt(rows, day, adapt=SOURCES[source].adapt)
    unit_labels = set()
    unresolved = set()
    states, districts, markets = {}, {}, {}
    commodity_codes = {report: set() for report in screen.reports}
    for lot, disposition in screen.lots.items():
        commodity_codes[lot[:3], lot[3]].update(disposition.commodity_codes)
    for (source_market, label), codes in commodity_codes.items():
        state, district, _ = source_market
        if state not in states:
            states[state] = registry.resolve_state(state, feed=source, on=day).entity_id
        place = state, district
        if place not in districts:
            districts[place] = registry.resolve_district(place, feed=source, on=day).entity_id
        if source_market not in markets:
            markets[source_market] = registry.resolve_market(source_market, feed=source, on=day).entity_id
        for code in codes or {None}:
            commodity = registry.resolve_commodity(label, feed=source, on=day, state_id=states[state],
                                                   market_id=markets[source_market], code=code)
            if commodity.entity_id is None or commodity.reason_code == "commodity_code_unreviewed":
                unresolved.add(("commodity", label, code))
            if commodity.reason_code in {"unknown_commodity", "outside_reviewed_scope", "unit_pending_review"}:
                unit_labels.add(label)
    for family, identities in (("state", states), ("district", districts), ("market", markets)):
        unresolved.update((family, label) for label, resolved in identities.items() if resolved is None)
    incomplete = sum("missing_identity" in item.reasons for item in screen.incomplete.values())
    return ScreeningCounts(screen.counts["receiptConflictKeys"], frozenset(unit_labels), len(unresolved) + incomplete)


class ArchivedStateCounts:
    def __init__(self, workspace: Path):
        self.workspace = workspace
        self.storage = Releases()
        self.registry = Registry(ROOT / "config/registry")
        self.cache = {}

    def metrics(self, item: dict) -> tuple[Counter, ScreeningCounts]:
        day = parse_iso_date(item["targetDate"])
        ref = item["receiptSha256"]
        key = day, ref
        if key not in self.cache:
            directory = self.workspace / str(day)
            assets = self.storage.assets(f"data-archive-{day:%Y-%m}")
            path = directory / f"{ref}.json"
            self.storage.download(assets[f"{day}-capture-{ref}.json"], path)
            receipt = Receipt.read(directory, path)
            raw = receipt.raw_path
            if not raw.exists():
                self.storage.download(assets[f"{day}-{raw.name}"], raw)
            rows = receipt.read_records()
            state_field = dict(SOURCES[receipt.source].fields)["state"]
            labels = Counter(row[state_field] for row in rows if isinstance(row.get(state_field), str))
            counts = Counter()
            for label, count in labels.items():
                state = self.registry.resolve_state(label, feed=receipt.source, on=day).entity_id
                if state is not None:
                    counts[state] += count
            self.cache[key] = receipt, counts, receipt_screening(rows, day, receipt.source, self.registry)
        receipt, counts, screening = self.cache[key]
        if (receipt.is_seed or receipt.source != item["sourceId"] or receipt.total != item["receivedRows"]
                or receipt.metadata["updated_date"] != item["sourceUpdatedAt"]
                or receipt.fetched_at > parse_timestamp(item["attemptedAt"])):
            raise ValueError("Archive receipt and live health disagree")
        return counts, screening

    def __call__(self, item: dict) -> Counter:
        return self.metrics(item)[0]

    def screening(self, item: dict) -> ScreeningCounts:
        return self.metrics(item)[1]


def capture_steps(github: GitHub, run: dict) -> list[dict]:
    run_id, attempt = _attempt_id(run)
    return [{**step, "job_id": job.get("id")} for job in github.pages(f"/actions/runs/{run_id}/attempts/{attempt}/jobs", "jobs")
            for step in job.get("steps", [])]


def pilot_run_evidence(github: GitHub, freshness: Freshness, checked_at: datetime) -> tuple[bool, str]:
    """A v1 pointer alone cannot distinguish publication from archive replay."""
    candidates = []
    for event in ("schedule", "workflow_dispatch"):
        runs = run_listing(github, "capture.yml", event, freshness.expected, checked_at)
        if runs is not None:
            candidates.extend(runs)
    detail = "Live capture run unknown. Check Actions for a late GitHub cron or a failed capture."
    archive_completed = None
    for run in sorted(candidates, key=lambda row: parse_timestamp(row["created_at"]), reverse=True):
        created = parse_timestamp(run["created_at"])
        if run["status"] != "completed":
            # The scheduled event's cron expression isn't exposed in this record.
            if run["event"] == "schedule":
                summary(f"{run_link(github, run)} is {run['status']}. Cron work may be waiting in the queue.")
            continue
        try:
            steps = capture_steps(github, run)
            outcome = _reported_outcome(steps)
            successful_live = any(step["name"] == LIVE_STEP and step["conclusion"] == "success" for step in steps)
            started = parse_timestamp(run["run_started_at"])
            finished = parse_timestamp(run["updated_at"])
        except READ_ERRORS:
            continue
        if outcome and outcome[0] == "verified-recovery":
            archive_completed = max(archive_completed or finished, finished)
            continue
        if outcome and (outcome[0] == "no-op" or outcome[1] and not outcome[1].startswith("daily ")):
            continue
        if not successful_live and not (outcome and outcome[0] == "failure"):
            continue
        detail = (f"{run_link(github, run)} created {created.astimezone(IST).isoformat()}, started "
                  f"{started.astimezone(IST).isoformat()}, finished {finished.astimezone(IST).isoformat()}.")
        if run["event"] == "schedule":
            scheduled = max(recent_slots(tuple(time.fromisoformat(slot) for slot in pilot_times(Schedule())), created))
            minutes = int((created - scheduled).total_seconds() // 60)
            if minutes:
                detail += f" GitHub created the run {minutes} min after the preceding pilot cron time."
            if started > created:
                detail += " The Actions queue delay is separate from capture time."
        if (run["conclusion"] == "success" and successful_live and started <= freshness.fetched <= finished
                and freshness.fetched.astimezone(IST).date() == freshness.arrival
                and (archive_completed is None or archive_completed < finished)):
            return True, detail
    return False, detail




def public_slot_clock(health: dict, checked_at: datetime) -> datetime | None:
    slot = health.get("slotHealth")
    if slot is None:
        return None
    finished = parse_timestamp(slot["finishedAt"])
    if finished > checked_at:
        raise ValueError("Future public slot health")
    return finished


def recent_capture_assets(storage: Releases, through: datetime, checked_at: datetime) -> list[dict]:
    # The bundle names use the attempt's IST month, including reruns of old requests.
    oldest = through.astimezone(IST).strftime("%Y-%m")
    assets = [asset for tag in storage.releases if tag[-7:] >= oldest
              for name, asset in storage.assets(tag).items()
              if BUNDLE_ASSET.fullmatch(name) and asset["state"] == "uploaded"
              and through <= parse_timestamp(asset["created_at"]) <= checked_at]
    return sorted(assets, key=lambda asset: (parse_timestamp(asset["created_at"]), asset["id"]), reverse=True)


def bundle_matches(storage: Releases, asset: dict, public: tuple[dict, dict], workspace: Path) -> bool:
    manifest, health = public
    base = f"data/v{manifest['schemaVersion']}"
    expected = {f"{base}/latest.json": digest(manifest), f"{base}/health.json": digest(health)}
    path = workspace / "candidate.zip"
    storage.download(asset, path)
    with ZipFile(path) as archive:
        inventory = decode(archive.read(INVENTORY))
        if inventory["version"] != 1:
            raise ValueError("Unknown capture bundle inventory")
        return (all(inventory["files"].get(name) == sha for name, sha in expected.items())
                and decode(archive.read(f"{base}/latest.json")) == manifest
                and decode(archive.read(f"{base}/health.json")) == health)


def live_publication_verified(github: GitHub, through: datetime, checked_at: datetime, *,
                              public: tuple[dict, dict], retention: dict | None = None) -> bool:
    """Find an attempt whose saved bundle matches the served pointer and health."""
    if through < checked_at - DAY:
        return False
    try:
        storage = Releases()
        assembled_at = checked_at
        if retention is not None:
            month = PAIR_ASSET.fullmatch(retention["pair"])[1]
            record_digest = digest(retention)
            record = storage.assets(f"data-archive-{month}")[f"deployment-{record_digest}.json"]
            if record["state"] != "uploaded" or record.get("digest") not in (None, f"sha256:{record_digest}"):
                return False
            assembled_at = parse_timestamp(record["created_at"])
            if not through <= assembled_at <= checked_at:
                return False
        assets = recent_capture_assets(storage, through, assembled_at)
        with TemporaryDirectory() as directory:
            for asset in assets:
                if not bundle_matches(storage, asset, public, Path(directory)):
                    continue
                run_id, attempt = map(int, asset["name"].removesuffix(".zip").rsplit("-", 2)[1:])
                run = _capture_attempt(github, run_id, attempt)
                started = parse_timestamp(run["run_started_at"])
                uploaded = parse_timestamp(asset["created_at"])
                finished = parse_timestamp(run["updated_at"])
                if not started <= through <= uploaded <= finished <= checked_at:
                    return False
                steps = capture_steps(github, run)
                outcome = _reported_outcome(steps)
                successful = {step["name"] for step in steps if step["conclusion"] == "success"}
                return (not archive_path(steps) and (not outcome or outcome[0] in {"success", "failure"})
                        and SAVED_BUNDLE in successful and bool({LIVE_STEP, SLOT_LIVE_STEP} & successful))
    except (subprocess.CalledProcessError, BadZipFile, *READ_ERRORS):
        pass
    return False


DEPLOY_GATE = "Assemble and gate the complete Pages site"
DEPLOY_STEP = "Deploy to GitHub Pages"
DEPLOY_STEPS = {"Confirm Pages still serves the assembly base", DEPLOY_STEP, "Upload artifact"}


def failed_after_assembly(steps: list[dict], outcomes: dict) -> bool:
    if outcomes.get(DEPLOY_GATE) != "success":
        return False
    gate = next(step for step in steps if step["name"] == DEPLOY_GATE)
    deploy = next((step for step in steps if step["name"] == DEPLOY_STEP), {})
    for step in steps:
        if step["conclusion"] not in FAILED:
            continue
        if step["name"] in DEPLOY_STEPS or "actions/upload-pages-artifact@" in step["name"]:
            return True
        if gate.get("completed_at") and step.get("started_at"):
            assembly_end = parse_timestamp(gate["completed_at"])
            failed_start = parse_timestamp(step["started_at"])
            if assembly_end <= failed_start and (not deploy.get("started_at")
                                                  or failed_start <= parse_timestamp(deploy["started_at"])):
                return True
    return False


def deployment_signals(github: GitHub, checked_at: datetime, live_at: datetime | None) -> tuple[list[Signal], bool]:
    """Check actual deploy attempts; the existing incident job owns release-gate failures."""
    runs = []
    complete = True
    for event in ("push", "workflow_run", "workflow_dispatch"):
        batch = run_listing(github, "deploy.yml", event, checked_at - DAY, checked_at)
        if batch is None:
            complete = False
        else:
            runs.extend(batch)
    if not complete:
        summary("Pages deploy outcome unknown. The Actions lookup did not cover every trigger.")
        return [], False
    for run in sorted(runs, key=lambda item: parse_timestamp(item["updated_at"]), reverse=True):
        if run["status"] != "completed":
            continue
        try:
            steps = capture_steps(github, run)
        except READ_ERRORS:
            summary("Pages deploy outcome unknown. Could not read the latest deploy attempt steps.")
            return [], False
        outcomes = {step["name"]: step["conclusion"] for step in steps}
        stamp = parse_timestamp(run["updated_at"])
        link = run_link(github, run)
        if outcomes.get(DEPLOY_GATE) in FAILED:
            summary(f"Pages release gate blocked {link}. Check the existing release-budget issue.")
            return [], True
        if failed_after_assembly(steps, outcomes):
            detail = f"Pages deployment failed after assembly. Inspect {link} and the last served pair."
            summary(detail)
            return [Signal("pages-publish", "deploy", stamp, detail)], False
        if outcomes.get(DEPLOY_STEP) == "success" and outcomes.get(DEPLOY_GATE) == "success":
            if live_at is None or run["event"] == "workflow_dispatch":
                return [], False
            detail = f"Pages assembly and deployment succeeded on {link}, and live public paths agree."
            # The deploy workflow owns creation. Only close its bot-managed issue
            # once an automatic deploy with newer live evidence has passed the same gate.
            for issue in github.pages("/issues", state="open", labels="release-budget"):
                if (issue.get("user", {}).get("login") != BOT or "pull_request" in issue
                        or not (issue.get("body") or "").startswith("A Pages release failed its restore or promotion gate.")
                        or live_at <= parse_timestamp(issue["created_at"])
                        or stamp <= parse_timestamp(issue["created_at"])):
                    continue
                github.apply_issue("release-budget", issue["title"], issue, None, detail)
                break
            return [Signal("pages-publish", "deploy", stamp, detail, True)], False
    return [], False


def served_retention(pilot: dict, health: dict, checked_at: datetime) -> tuple[dict | None, dict[str, str]]:
    try:
        record = request_json(f"{PAGES}{RETENTION.as_posix()}?watchdog={int(checked_at.timestamp())}")
        chains, pair, pin = record["chains"], record["pair"], record["pin"]
        if (type(record["format"]) is not int or record["format"] != 1 or not PAIR_ASSET.fullmatch(pair)
                or (pin != "" and not PAIR_ASSET.fullmatch(pin))
                or bool(pin) != (health.get("deploymentNote") == "operator_rollback")
                or "v1" not in chains or chains.keys() - {"v1", "v2"}):
            raise ValueError("Invalid served retention record")
        heads = {}
        for schema, chain in chains.items():
            if (not isinstance(chain, list) or not 1 <= len(chain) <= 2
                    or len({ref["id"] for ref in chain}) != len(chain) or chain[0]["asset"] != pair
                    or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", chain[0]["id"])):
                raise ValueError("Invalid served retention chain")
            heads[schema] = chain[0]["id"]
        if heads["v1"] != pilot["releaseId"]:
            raise ValueError("Served retention and pilot pointer disagree")
        return record, heads
    except HTTPError as error:
        if error.code != 404:
            summary("Served retention unknown. Using the configured schema expectation.")
    except READ_ERRORS:
        summary("Served retention unknown. Using the configured schema expectation.")
    return None, {}


def run_watchdog(github: GitHub, checked_at: datetime, *, clock_active: bool,
                 slot_mode: bool, national: bool) -> None:
    schedule = Schedule()
    clock, delivery = delivery_signals(github, schedule, checked_at, clock_active)
    reconcile_signals(github, clock)
    signals = []

    def read_schema(schema: int, expected: str | None = None) -> tuple[dict, dict]:
        try:
            manifest, health = read_public(schema, checked_at)
            if expected is not None and manifest["releaseId"] != expected:
                raise BadPointer("Release identity disagrees with served retention")
            return manifest, health
        except BadPointer as error:
            message = f"v{schema} bad public pointer. {error}."
            summary(message)
            signals.append(Signal("pages-publish", f"v{schema}-pointer", checked_at, message))
        except READ_ERRORS:
            summary(f"v{schema} public release unknown. Pages could not be read.")
        return {}, {}

    pilot, pilot_health = read_schema(1)
    retention, heads = served_retention(pilot, pilot_health, checked_at) if pilot else (None, {})
    national = "v2" in heads if heads else national
    active_manifest, active_health = read_schema(2, heads.get("v2")) if national else (pilot, pilot_health)
    if not slot_mode:
        verified_at = None
        if pilot:
            verified_at = watchdog(github, public=(pilot, pilot_health), checked_at=checked_at,
                                   schedule=schedule, retention=retention)
            if verified_at is not None:
                signals.append(Signal("pages-publish", "v1-pointer", verified_at,
                                      "Verified v1 public pointer, catalogue and live health.", True))
        if pilot:
            deploy, _ = deployment_signals(github, checked_at, verified_at)
            signals.extend(deploy)
        reconcile_signals(github, signals)
        return

    with TemporaryDirectory() as directory:
        workspace = Path(directory)
        previous = []
        try:
            archive = Journal(ControlReleases(), workspace)
            journal = archive.state
        except (subprocess.CalledProcessError, *READ_ERRORS):
            journal = None
            summary("Slot journal unknown. Checking the available live Pages health.")
        else:
            try:
                previous.extend(journal_retry_attempts(archive, schedule, checked_at))
            except (subprocess.CalledProcessError, *READ_ERRORS):
                summary("Earlier slot attempts unknown. Checking the latest journal and public health.")
        attempts = slot_attempts(pilot_health, journal, prior=previous)
        rollback = bool((active_manifest and not public_live(active_manifest, active_health))
                        or pilot_health.get("deploymentNote") == "operator_rollback")
        through = None
        by_feed = {} if national else None
        arrival = None
        if active_manifest and not rollback:
            arrival = parse_iso_date(active_manifest["arrivalDate"])
            if not national:
                through = public_slot_clock(active_health, checked_at)
            elif active_health["dueSlot"]["status"] != "pending":
                # Match explicit national live checks with the journal. Replay-only feeds carry
                # receipt capture time, which cannot prove an unchanged or queued check.
                checked = {(item["source"], item["targetDate"], item["checkedAt"])
                           for item in active_health["feeds"] if item["status"] in GOOD_CHECKS}
                due = parse_timestamp(active_health["dueSlot"]["scheduledAt"])
                for item in attempts:
                    key = item["sourceId"], item["targetDate"]
                    stamp = parse_timestamp(item["attemptedAt"])
                    if (stamp <= checked_at and parse_timestamp(item["slot"]) <= due
                            and (*key, item["attemptedAt"]) in checked):
                        by_feed[key] = max(by_feed.get(key, stamp), stamp)
                through = max(by_feed.values(), default=None)
        if through is not None and not live_publication_verified(github, through, checked_at,
                                                                 public=(active_manifest, active_health),
                                                                 retention=retention):
            through = None
            rollback = True
            summary("Public live recovery evidence is unknown or an archive-only bundle superseded it.")
        for slot in (journal or {}).get("slots", {}).values():
            if not slot.get("startedAt"):
                continue
            intended, started = parse_timestamp(slot["slot"]), parse_timestamp(slot["startedAt"])
            if checked_at - DAY <= intended <= checked_at and started > intended + schedule.delay:
                detail = (f"{slot['slot']} runner started at {started.astimezone(IST).isoformat()}, after grace. "
                          "Late launch or Actions queue delay.")
                delivery[slot["slot"]] = " ".join(filter(None, (delivery.get(slot["slot"]), detail)))
                summary(detail)
        def has_observation(item: dict) -> bool:
            return bool(active_manifest) and dated_observation(active_manifest, active_health, item)

        if journal is not None or pilot_health:
            sources = source_signals(schedule, checked_at, attempts, arrival, through, delivery,
                                     rollback=rollback, by_feed=by_feed, fallback_health=journal is None,
                                     has_observation=has_observation)
            signals.extend(sources)
        else:
            sources = []
            summary("Live source outcomes unknown. Both the slot journal and public health are unavailable.")
        published_due = any(item.label == "pages-publish" and item.healthy for item in sources)
        if published_due and active_health.get("status") in (None, "ok"):
            schema = active_manifest["schemaVersion"]
            signals.append(Signal("pages-publish", f"v{schema}-pointer", through,
                                  f"Verified v{schema} public pointer, catalogue and live health.", True))
        if journal:
            try:
                counts = ArchivedStateCounts(workspace)
                visible_through = through if published_due else None
                signals.extend(compare_states(schedule, checked_at, attempts, counts, visible_through, by_feed,
                                              has_observation=has_observation))
            except (subprocess.CalledProcessError, *READ_ERRORS):
                summary("State reporting unknown. Archive inventory could not be read.")

    deploy, gate_blocked = deployment_signals(github, checked_at, through if published_due else None)
    publication_paths = {"historical-final", "daily-observation", "daily-evening"}
    unpublished = any(item.label == "pages-publish" and item.path in publication_paths and not item.healthy
                      for item in signals)
    if unpublished and (deploy and not deploy[0].healthy or gate_blocked
                        or next(github.pages("/issues", state="open", labels="release-budget"), None)):
        summary("The deploy failure already accounts for unpublished source checks.")
        signals = [item for item in signals if item.label != "pages-publish"
                   or item.path not in publication_paths or item.healthy]
    reconcile_signals(github, signals + deploy)


def _capture_attempt(github: GitHub, run_id: int, attempt: int) -> dict:
    run = github.request(f"/actions/runs/{run_id}/attempts/{attempt}")
    if (run["id"] != run_id or run["run_attempt"] != attempt or run["status"] != "completed"
            or not run["conclusion"] or (run.get("head_repository") or {}).get("full_name") != github.repo):
        raise AlertValidationError("Capture attempt outcome unavailable")
    return run


def _completion_order(run: dict) -> tuple[datetime, int]:
    return parse_timestamp(run["updated_at"]), int(run["id"])


def _completed_captures(github: GitHub, event_run: dict) -> list[dict]:
    # An active rerun replaces its previous result in the workflow list, even with status=completed.
    recent = github.request(f"{CAPTURE_RUNS}?branch=main&per_page=100")["workflow_runs"]
    by_id = {run["id"]: run for run in recent}
    listed = by_id.get(event_run["id"])
    if listed is None or listed["run_attempt"] <= event_run["run_attempt"]:
        by_id[event_run["id"]] = event_run
    completed = []
    for run in by_id.values():
        if (run.get("head_repository") or {}).get("full_name") != github.repo:
            continue
        run_id, attempt = int(run["id"]), int(run["run_attempt"])
        if run["status"] == "completed" and not run["conclusion"]:
            raise AlertValidationError("Capture attempt outcome unavailable")
        while run["status"] != "completed" or run["conclusion"] not in FAILED | {"success"}:
            attempt -= 1
            if attempt < 1:
                break
            if run_id == event_run["id"] and attempt == event_run["run_attempt"]:
                run = event_run
            else:
                run = _capture_attempt(github, run_id, attempt)
        else:
            completed.append(run)
    # GitHub lists by creation time. Order by completion update so a rerun counts when it finishes.
    return sorted(completed, key=_completion_order, reverse=True)


OUTCOME = re.compile(r"Capture outcome (success|verified-recovery|no-op|failure)(?: (.+))?")
SCOPE_MARKER = re.compile(r"(?m)^<!-- capture-scope: (.+) -->$")


def _validate_scope(scope: str) -> str:
    mode, key = scope.split(" ", 1)
    if mode == "daily":
        parse_iso_date(key)
    elif mode == "slot":
        if parse_timestamp(key).astimezone(IST).isoformat(timespec="seconds") != key:
            raise AlertValidationError("Invalid capture slot scope")
    else:
        raise AlertValidationError("Unknown capture scope")
    return scope


def _reported_outcome(steps: list[dict]) -> tuple[str, str | None] | None:
    outcomes = []
    for step in steps:
        match = OUTCOME.fullmatch(step["name"].strip())
        if match is None or step["conclusion"] != ("failure" if match[1] == "failure" else "success"):
            continue
        outcomes.append(match.groups())
    if len(outcomes) > 1:
        scopes = {scope for _, scope in outcomes}
        scope = scopes.pop() if len(scopes) == 1 else None
        if scope is not None:
            try:
                _validate_scope(scope)
            except (ValueError, OverflowError):
                scope = None
        raise ConflictingCaptureOutcomes("Conflicting capture outcomes", scope=scope)
    if not outcomes:
        return None
    outcome, scope = outcomes[0]
    if scope:
        _validate_scope(scope)
    if outcome == "success" and scope is None:
        raise AlertValidationError("Live capture scope unavailable")
    return outcome, scope


def _attempt_id(run: dict) -> tuple[int, int]:
    return int(run["id"]), int(run["run_attempt"])


def archive_path(steps: list[dict]) -> str | None:
    return next((step["name"] for step in steps if step["name"] in {ARCHIVE_STEP, SLOT_ARCHIVE_STEP}
                 and step["conclusion"] in FAILED | {"success"}), None)


def logged_recovery_input(github: GitHub, job_id: int) -> bool | None:
    """Read only the recover boolean exposed in the dispatch-input step's runner log."""
    request = Request(f"{github.api}/actions/jobs/{job_id}/logs", headers={
        "User-Agent": "MandiPulse-Operations", "X-GitHub-Api-Version": "2022-11-28",
    })
    request.add_unredirected_header("Authorization", f"Bearer {github.token}")
    try:
        with urlopen(request, timeout=15) as response:
            body = response.read(128 * 1024).decode("utf-8", errors="replace")
    except HTTPError as error:
        error.close()
        return None
    except READ_ERRORS:
        return None
    dispatch_group = in_environment = False
    for line in body.splitlines():
        line = re.sub(r"\x1b\[[0-9;]*m", "", line)
        if "##[group]" in line:
            title = line.split("##[group]", 1)[1]
            dispatch_group = (title.startswith("Run python3 -m pipeline slot-prepare ")
                              or title.startswith('Run if [[ "$RECOVER" == true '))
            in_environment = False
        elif "##[endgroup]" in line:
            dispatch_group = in_environment = False
        elif dispatch_group and re.search(r"(?:^|\s)env:\s*$", line):
            in_environment = True
        elif in_environment and (match := re.search(r"\sRECOVER: (true|false)\s*$", line)):
            return match[1] == "true"
    return None


def is_archive_request(github: GitHub, run: dict, steps: list[dict],
                       outcome: tuple[str, str | None] | None) -> bool:
    if archive_path(steps) or outcome and outcome[0] == "verified-recovery":
        return True
    if run.get("event") != "workflow_dispatch":
        return False
    value = (run.get("inputs") or {}).get("recover")
    if type(value) is bool or value in ("true", "false"):
        return value is True or value == "true"
    if run["conclusion"] not in FAILED or outcome and outcome[1] and outcome[1].startswith("slot "):
        return False
    job_id = next((step["job_id"] for step in steps if step["name"] in DISPATCH_INPUT_STEPS
                   and step["conclusion"] in FAILED | {"success"} and type(step.get("job_id")) is int), None)
    return job_id is not None and logged_recovery_input(github, job_id) is True


def reconcile_archive(github: GitHub, run: dict, mode: str = "request") -> None:
    run_id, attempt = _attempt_id(run)
    link = f"{github.web}/actions/runs/{run_id}/attempts/{attempt}"
    healthy = run["conclusion"] == "success"
    # The successful archive marker does not include the target date. Rerunning
    # the same request proves recovery and leaves other failed requests open.
    if healthy:
        detail = f"Archive recovery verified. [Recovery run]({link})."
    else:
        detail = (f"[Recovery run]({link}) failed in the archive/publish path. "
                  "Check the verified receipt, raw asset and bundle save steps.")
    modes = {mode, "request", ARCHIVE_STEP, SLOT_ARCHIVE_STEP} if healthy else {mode}
    reconcile_signals(github, [Signal("archive-recovery", f"{path} {run_id}",
                                      parse_timestamp(run["updated_at"]), detail, healthy) for path in sorted(modes)])


def report_archive_request(github: GitHub, event: dict, outcome: tuple[str, str | None] | None,
                           recent: list[dict]) -> None:
    # A delayed notification for an older attempt can arrive after its own verified rerun.
    newer = next((run for run in recent if run["id"] == event["id"] and run["run_attempt"] > event["run_attempt"]),
                 None)
    if newer is not None:
        if newer["conclusion"] in FAILED:
            reconcile_archive(github, newer)
            return
        try:
            retry = _reported_outcome(capture_steps(github, newer))
        except READ_ERRORS:
            summary("Latest archive attempt outcome unknown. Check the attempt's job steps.")
            return
        if retry and retry[0] == "verified-recovery":
            reconcile_archive(github, newer)
            return
    if event["conclusion"] in FAILED or outcome and outcome[0] == "verified-recovery":
        reconcile_archive(github, event)


def same_live_scope(scope: str, run: dict, failure_scope: str) -> bool:
    if scope.startswith("daily ") and failure_scope.startswith("daily "):
        started = run.get("run_started_at")
        if started is not None and scope != f"daily {parse_timestamp(started).astimezone(IST).date()}":
            return False
        return scope == failure_scope or (started is not None and scope > failure_scope)
    return scope == failure_scope


def capture_result(github: GitHub, event_run: dict, *, slot_mode: bool = False) -> None:
    runs = _completed_captures(github, event_run)
    listed = {_attempt_id(run): run for run in runs}
    pending = list(reversed(runs))
    link_pattern = re.escape(github.web) + r"/actions/runs/(\d+)/attempts/(\d+)"
    recoveries: dict[str, dict] = {}
    event_id = _attempt_id(event_run)
    dispatched = event_run.get("event") == "workflow_dispatch"
    event_read_error = None
    try:
        event_steps = capture_steps(github, event_run)
    except READ_ERRORS as error:
        event_read_error = error
        event_steps = None
    # A newer attempt may end the walk before it reaches the triggering attempt.
    event_outcome = _reported_outcome(event_steps or [])
    event_archive = dispatched and is_archive_request(github, event_run, event_steps or [], event_outcome)
    if event_archive:
        report_archive_request(github, event_run, event_outcome, runs)

    def link(run: dict) -> str:
        run_id, attempt = _attempt_id(run)
        return f"{github.web}/actions/runs/{run_id}/attempts/{attempt}"

    def issue_failure(issue: dict) -> tuple[tuple[int, int], str | None] | None:
        match = re.search(r"(?m)^\[Capture run\]\(" + link_pattern + r"\)", issue["body"])
        if not match:
            return None
        scoped = SCOPE_MARKER.search(issue["body"])
        return (int(match[1]), int(match[2])), _validate_scope(scoped[1]) if scoped else None

    def newer_than_failure(run: dict, failure_id: tuple[int, int]) -> bool:
        failure = listed.get(failure_id)
        if failure is None:
            failure = _capture_attempt(github, *failure_id)
            listed[failure_id] = failure
        return (failure["conclusion"] in FAILED
                and parse_timestamp(failure["updated_at"]) < parse_timestamp(run["updated_at"]))

    def reconcile_recovery(run: dict, scope: str | None, *, known_failure: dict | None = None) -> None:
        def can_close(issue: dict) -> bool:
            incident = issue_failure(issue)
            if incident is None:
                return False
            failure_id, failure_scope = incident
            if failure_scope is None and known_failure and failure_id == _attempt_id(known_failure):
                failure_scope = scope
            if failure_scope is not None:
                if scope is None or not same_live_scope(scope, run, failure_scope):
                    return False
            elif scope is not None and failure_id[0] != _attempt_id(run)[0]:
                # A rerun can verify its own setup failure, even if setup ended before recording scope.
                return False
            return newer_than_failure(run, failure_id)

        github.reconcile("capture-failed", "Mandi capture failed", incident=None,
                         recovery=f"A live capture succeeded. [Capture run]({link(run)}).", can_change=can_close)

    def check_previous_attempt() -> None:
        if attempt > 1:
            previous_id = (run_id, attempt - 1)
            if previous_id not in listed:
                previous = _capture_attempt(github, *previous_id)
                listed[previous_id] = previous
                pending.append(previous)
                pending.sort(key=_completion_order)

    while pending:
        run = pending.pop()
        conclusion = run["conclusion"]
        run_id, attempt = _attempt_id(run)
        if event_archive and run_id == event_run["id"]:
            continue
        if conclusion not in FAILED | {"success"}:
            check_previous_attempt()
            continue
        is_event = (run_id, attempt) == event_id
        try:
            if is_event and event_read_error is not None and not dispatched:
                raise event_read_error
            steps = event_steps if is_event and event_steps is not None else capture_steps(github, run)
        except READ_ERRORS:
            if conclusion == "success":
                raise
            steps = []
        conflict = None
        try:
            outcome = event_outcome if is_event and event_steps is not None else _reported_outcome(steps)
        except ConflictingCaptureOutcomes as error:
            if is_event:
                raise
            conflict = error
            result = "success" if error.scope is not None and conclusion == "success" else "failure"
            outcome = (result, error.scope)
        archive = ((not is_event or not dispatched or event_steps is None)
                   and is_archive_request(github, run, steps, outcome))
        if archive:
            if is_event:
                report_archive_request(github, run, outcome, runs)
            continue
        if conflict is not None and conflict.scope is None:
            # Archive evidence has been checked. An ambiguous live failure yields to a newer success.
            conclusion = "failure"
            listed[(run_id, attempt)] = {**run, "conclusion": conclusion}
            if recoveries:
                break
        if conclusion == "success":
            if outcome is not None:
                result, scope = outcome
                if result == "success" and scope is not None:
                    recoveries.setdefault(scope, run)
                elif result == "failure":
                    raise AlertValidationError("Capture outcome contradicts run conclusion")
                else:
                    # A no-op or archive-only rerun can replace a failed attempt in the run listing.
                    check_previous_attempt()
                continue
            # Runs from before the explicit handoff remain readable during rollout and reruns.
            successful_steps = {step["name"] for step in steps if step["conclusion"] == "success"}
            if LIVE_STEP in successful_steps:
                reconcile_recovery(run, None)
                break
            raise AlertValidationError("Successful capture mode unavailable")

        scope = outcome[1] if outcome is not None and outcome[0] == "failure" else None
        for recovered_scope, recovery in recoveries.items():
            if (scope is not None and same_live_scope(recovered_scope, recovery, scope)
                    and newer_than_failure(recovery, (run_id, attempt))):
                reconcile_recovery(recovery, recovered_scope, known_failure=run)
                break
        else:
            recovered_scope = None
        if recovered_scope is not None:
            del recoveries[recovered_scope]
            break

        if slot_mode and scope and scope.startswith("slot "):
            successful_steps = {step["name"] for step in steps if step["conclusion"] == "success"}
            failed_steps = {step["name"] for step in steps if step["conclusion"] in FAILED}
            if ({SLOT_LIVE_STEP, SAVED_BUNDLE} <= successful_steps
                    and len(failed_steps) == 1 and OUTCOME.fullmatch(next(iter(failed_steps)))):
                summary(f"{scope} saved partial health. The watchdog owns the source deadline incidents.")
                break

        def can_replace(issue: dict) -> bool:
            incident = issue_failure(issue)
            if incident is None:
                return False
            failure_id, _ = incident
            return failure_id == (run_id, attempt) or newer_than_failure(run, failure_id)

        failing = sorted({step["name"] for step in steps if step["conclusion"] in FAILED})
        detail = ", ".join(failing) or "Unavailable in job metadata. Check the run for setup or timeout errors."
        if conflict is not None:
            detail = "Conflicting capture outcomes in job metadata."
        elif "Report the collection result" in failing:
            detail += f" ({LIVE_STEP} reported an incomplete capture.)"
        scope_marker = f"\n<!-- capture-scope: {scope} -->\n" if scope else ""
        github.reconcile("capture-failed", "Mandi capture failed", incident=(
            f"[Capture run]({link(run)}) finished with `{conclusion}`.\n{scope_marker}\n"
            f"- Failing step(s): {detail}\n\n"
            "Open the run to inspect the failed step, resolve the cause, and dispatch a new capture.\n"
        ), can_change=can_replace)
        # A rerun can replace the open issue's failed attempt in the run listing.
        # Check its recovery even when this listed failure cannot replace the issue.
        break
    for scope, run in recoveries.items():
        reconcile_recovery(run, scope)


def safe_error_message(error: Exception) -> str:
    # Network and parser exceptions can embed credentials or response content.
    if isinstance(error, AlertValidationError):
        return str(error)
    if isinstance(error, HTTPError):
        return f"HTTP {error.code}"
    if isinstance(error, json.JSONDecodeError):
        return f"Invalid JSON at line {error.lineno}, column {error.colno}"
    if isinstance(error, OSError) and error.errno is not None:
        return os.strerror(error.errno)
    return "Check the manifest, configuration and GitHub API availability."


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("watchdog", "capture-result"))
    args = parser.parse_args()
    try:
        github = GitHub(*(os.environ[key] for key in (
            "GITHUB_API_URL", "GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_TOKEN"
        )))
        if args.mode == "watchdog":
            run_watchdog(github, utc_now(),
                         clock_active=os.environ.get("PRIMARY_CLOCK_ACTIVE") == "true",
                         slot_mode=os.environ.get("CAPTURE_MODE") == "slot",
                         national=os.environ.get("PAGES_PROMOTE_V2") == "true")
        else:
            event = read_json(Path(os.environ["GITHUB_EVENT_PATH"]))
            capture_result(github, event["workflow_run"], slot_mode=os.environ.get("CAPTURE_MODE") == "slot")
    except (OSError, HTTPException, ValueError, KeyError, TypeError) as error:
        print(f"Ops alert check failed. {type(error).__name__}: {safe_error_message(error)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
