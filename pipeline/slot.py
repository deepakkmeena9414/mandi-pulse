"""Serialized, budgeted two-feed capture and shadow replay."""

import fcntl
import gzip
import os
import re
import subprocess
import time
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time as clock_time, timedelta
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Callable
from urllib.error import HTTPError

from infra.aws.capture_proxy.handler import MAX_BODY_BYTES
from scripts.ci.releases import VERSION, Releases, pages

from .archive import Archive, Receipt, atomic_write, write_json
from .codec import IST, ROOT, decode, digest, encode, parse_iso_date, parse_timestamp, read_json, timestamp, utc_now
from .collect import LIMIT, MAX_PAGES, MAX_REQUESTS, SOURCES, Capture, CaptureError, LivePages, Probe, SourceId, load_key
from .coverage import Coverage, Registry
from .observations import CHECKPOINT_VERSION, MERGE_REVISION, MergedDay, MergedWindow, merge_day, replay_window
from .publish import publish, read_health, record_failure
from .reporting import CROP_REPORT_WINDOW_DAYS
from .screen import KEY_FIELDS, Quote, Screened

DAY = timedelta(days=1)
JOB_CALLS = 160
DAILY_CALLS = 480
FETCH_SECONDS = 24 * 60
MONTHLY_BYTES = 17_000_000_000  # Suspend at 85% of the initial 20 GB response allowance.
TAG = re.compile(r"capture-control-\d{4}-\d{2}")
HASH = r"[0-9a-f]{64}"
SNAPSHOT = re.compile(rf"journal-(\d{{8}})-({HASH})\.json")
CHECKPOINT = re.compile(rf"checkpoint-({HASH})\.json")
GOOD = {"ok", "unchanged"}
STORE_ERRORS = (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError)


def ist_day(clock: datetime) -> date:
    return clock.astimezone(IST).date()


class Schedule:
    def __init__(self):
        config = read_json(ROOT / "config/capture-schedule.json")
        if config["timezone"] != "Asia/Kolkata":
            raise ValueError("Invalid capture time zone")
        self.times = tuple(datetime.strptime(value, "%H:%M").time() for value in config["primaryIST"])
        self.delay = timedelta(minutes=config["fallbackDelayMinutes"])
        self.tolerance = timedelta(seconds=config["futureToleranceSeconds"])
        self.legacy_cron = config["legacyCronUTC"]
        self.fallback_crons = config["additionalFallbackCronsUTC"]
        self.retry_times = []
        for cron in (self.legacy_cron, *self.fallback_crons):
            minute, hours, *_ = cron.split()
            self.retry_times.extend(clock_time(int(hour), int(minute), tzinfo=UTC) for hour in hours.split(","))

    def instants(self, day: date) -> list[datetime]:
        return [datetime.combine(day, clock, IST) for clock in self.times]

    def slot(self, started: datetime, marker: str, *, fallback: bool) -> datetime:
        if marker:
            slot = parse_timestamp(marker).astimezone(IST)
            if (slot.isoformat(timespec="seconds") != marker or slot not in self.instants(slot.date())
                    or slot > started + self.tolerance):
                raise ValueError("Unknown or future capture slot")
            return slot
        delay = self.delay if fallback else timedelta()
        day = ist_day(started)
        return max(slot for d in (day - DAY, day) for slot in self.instants(d) if slot + delay <= started)

    def next(self, clock: datetime, *, fallbacks: bool = False, satisfied: set[str] | None = None) -> str:
        day = ist_day(clock)
        candidates = [slot for d in (day, day + DAY) for slot in self.instants(d)]
        if fallbacks:
            retries = (datetime.combine(d, retry) for d in (day - DAY, day, day + DAY) for retry in self.retry_times)
            for retry in retries:
                if retry > clock and self.slot(retry, "", fallback=True).isoformat(
                    timespec="seconds"
                ) not in (satisfied or ()):
                    candidates.append(retry)
        return timestamp(min(candidate for candidate in candidates if candidate > clock))


class ControlReleases(Releases):
    """Reuse immutable Release transfers with a separate monthly control asset namespace."""

    def __init__(self):
        self.repo = os.environ["GITHUB_REPOSITORY"]
        self.endpoint = f"repos/{self.repo}/releases"
        self.releases = {row["tag_name"]: row["id"] for row in pages(self.endpoint)
                         if not row["draft"] and TAG.fullmatch(row["tag_name"])}
        self.asset_lists = {}


class Journal:
    """An immutable hashed snapshot per reservation and completed commit."""

    def __init__(self, storage: Releases, workspace: Path):
        self.storage = storage
        self.workspace = workspace
        self.state = {
            "schemaVersion": 1, "sequence": 0, "usage": {}, "reservations": {}, "slots": {},
            "attempts": {"daily": {}, "historical": {}}, "history": {}, "forced": {},
            "inventory": {}, "promotedDate": None, "checkpoint": None, "latestSlot": None, "mergedDay": None,
        }
        for tag in sorted(storage.releases, reverse=True):
            assets = storage.assets(tag)
            snapshots = [(int(match[1]), match[2], asset) for name, asset in assets.items()
                         if (match := SNAPSHOT.fullmatch(name))]
            if any(name.startswith("journal-") and not SNAPSHOT.fullmatch(name) for name in assets):
                raise ValueError("Invalid slot journal name")
            if not snapshots:
                # A Release can exist before its first successful upload.
                continue
            sequences = sorted(item[0] for item in snapshots)
            if sequences != list(range(sequences[0], sequences[-1] + 1)):
                raise ValueError("Incomplete slot journal sequence")
            sequence, sha, asset = max(snapshots, key=lambda item: item[0])
            body = self.read_asset(asset, sha)
            state = decode(body)
            if (not isinstance(state, dict) or state.keys() != self.state.keys()
                    or state["schemaVersion"] != 1 or state["sequence"] != sequence
                    or any(not isinstance(state[key], dict) for key in (
                        "usage", "reservations", "slots", "attempts", "history", "forced", "inventory"
                    ))):
                raise ValueError("Invalid slot journal schema")
            self.state = state
            break

    def read_asset(self, asset: dict, sha: str) -> bytes:
        if asset["state"] != "uploaded":
            raise ValueError("Uncommitted control Release asset")
        with TemporaryDirectory(dir=self.workspace) as directory:
            path = Path(directory) / "asset"
            self.storage.download(asset, path)
            body = path.read_bytes()
        if sha256(body).hexdigest() != sha:
            raise ValueError("Control asset checksum mismatch")
        return body

    def save(self, day: date) -> None:
        self.state["sequence"] += 1
        name = f"journal-{self.state['sequence']:08d}-{digest(self.state)}.json"
        self.upload(day, name, self.state)

    def upload(self, day: date, name: str, body) -> None:
        with TemporaryDirectory(dir=self.workspace) as directory:
            path = Path(directory) / name
            if isinstance(body, bytes):
                atomic_write(path, body)
            else:
                write_json(path, body)
            self.storage.upload(f"capture-control-{day:%Y-%m}", [path])

    def reserve(self, job: str, slot: str, started: datetime) -> dict[str, int]:
        day = ist_day(started)
        if job in self.state["reservations"]:
            raise ValueError("Existing job reservation")
        usage = self.state["usage"]
        reserved = {}
        days = sorted({day, ist_day(started + timedelta(minutes=30))})
        for candidate in days:
            month = candidate.strftime("%Y-%m")
            charged = 0
            for key, count in usage.items():
                parse_iso_date(key)
                if type(count) is not int or not 0 <= count <= DAILY_CALLS:
                    raise ValueError("Unreadable proxy allowance")
                if key[:7] == month:
                    charged += count
            key = str(candidate)
            calls = min(JOB_CALLS, DAILY_CALLS - usage.get(key, 0),
                        MONTHLY_BYTES // MAX_BODY_BYTES - charged)
            reserved[key] = max(0, calls)
            usage[key] = usage.get(key, 0) + reserved[key]
        self.state["reservations"][job] = {"slot": slot, "allowance": reserved, "startedAt": timestamp(started)}
        self.save(day)
        return reserved

    def settle(self, job: str, calls: dict[str, int]) -> None:
        reservation = self.state["reservations"].pop(job)["allowance"]
        for day, allowance in reservation.items():
            used = calls.get(day, 0)
            if not 0 <= used <= allowance:
                raise ValueError("Usage exceeded reservation")
            self.state["usage"][day] -= allowance - used

    def checkpoint(self) -> tuple[str, bytes] | None:
        entry = self.state["checkpoint"]
        if entry is None:
            return None
        tag, name = entry
        if not TAG.fullmatch(tag) or not (match := CHECKPOINT.fullmatch(name)):
            raise ValueError("Invalid checkpoint reference")
        return match[1], self.read_asset(self.storage.assets(tag)[name], match[1])


@dataclass
class FetchBudget:
    allowance: dict[str, int]
    deadline: float
    now: Callable[[], datetime] = utc_now
    monotonic: Callable[[], float] = time.monotonic
    calls: dict[str, int] = field(default_factory=dict)
    requests: dict[tuple[SourceId, date], int] = field(default_factory=dict)
    pages: dict[tuple[SourceId, date], int] = field(default_factory=dict)

    def check(self, source: SourceId, target: date, deadline: float, *, full: bool = False) -> str:
        day = ist_day(self.now())
        if source == "daily" and target != day:
            raise CaptureError("daily_midnight_rollover")
        if self.monotonic() >= deadline:
            raise CaptureError("fetch_time_budget_exceeded")
        key = str(day)
        if sum(self.calls.values()) >= JOB_CALLS:
            raise CaptureError("job_call_budget_exceeded")
        if self.calls.get(key, 0) >= self.allowance.get(key, 0):
            raise CaptureError("proxy_allowance_exhausted")
        if self.requests.get((source, target), 0) >= MAX_REQUESTS:
            raise CaptureError("request_budget_exceeded")
        if full and self.pages.get((source, target), 0) >= MAX_PAGES:
            raise CaptureError("oversize_capture", status="partial")
        return key


class SlotPages(LivePages):
    """Meter the existing transport at its request and retry boundaries."""

    def __init__(self, key: str, target: date, source: SourceId, budget: FetchBudget, deadline: float):
        self.budget = budget
        self.deadline = deadline
        self.last_status = None
        super().__init__(key, target, source)
        if self.proxy is None:
            raise CaptureError("missing_capture_proxy_url")
        self.transport = self.opener
        self.opener = self
        self.full_page = False

    @property
    def next_request(self) -> float:
        return self._next_request

    @next_request.setter
    def next_request(self, value: float) -> None:
        if value >= self.deadline:
            reason = "rate_limited" if self.last_status == 429 else "fetch_time_budget_exceeded"
            raise CaptureError(reason)
        self._next_request = value

    def _fetch(self, offset: int, limit: int) -> dict:
        self.full_page = limit == LIMIT
        self.budget.check(self.source, self.target, self.deadline, full=self.full_page)
        if self.next_request >= self.deadline:
            raise CaptureError("fetch_time_budget_exceeded")
        return super()._fetch(offset, limit)

    def open(self, request, *, timeout):
        budget = self.budget
        key = budget.check(self.source, self.target, self.deadline, full=self.full_page)
        pair = self.source, self.target
        budget.calls[key] = budget.calls.get(key, 0) + 1
        budget.requests[pair] = budget.requests.get(pair, 0) + 1
        self.last_status = None
        try:
            response = self.transport.open(request, timeout=min(timeout, self.deadline - budget.monotonic()))
        except HTTPError as error:
            self.last_status = error.code
            raise
        if self.full_page and response.status == 200:
            budget.pages[pair] = budget.pages.get(pair, 0) + 1
        return response


def is_final(receipt: Receipt) -> bool:
    return (receipt.source == "historical" and not receipt.is_seed
            and all(ist_day(clock) > receipt.day for clock in receipt.version_order[:2]))


def reporting_markets(rows: list[dict], source: SourceId) -> int:
    places = set()
    for record in rows:
        fields = SOURCES[source].adapt(record)
        place = tuple(fields[field] for field in ("state", "district", "market"))
        if all(isinstance(value, str) and value.strip() for value in place):
            places.add(place)
    return len(places)


class Coordinator:
    def __init__(self, archive: Archive, state: dict, schedule: Schedule, slot: datetime, budget: FetchBudget,
                 transport: Callable[[SourceId, date, float], LivePages], *, started: datetime,
                 fallback_enabled: bool = False):
        self.archive = archive
        self.state = state
        self.schedule = schedule
        self.slot = slot
        self.budget = budget
        self.transport = transport
        self.started = started
        self.fallback_enabled = fallback_enabled
        self.day = ist_day(started)
        self.key = slot.isoformat(timespec="seconds")
        self.due: dict[tuple[SourceId, date], dict] = {}
        self.archive_repairs: list[dict] = []
        self.verified: dict[date, list[Receipt]] = {}
        self.promoted = parse_iso_date(state["promotedDate"]) if state["promotedDate"] else None

    def receipts(self, day: date) -> list[Receipt]:
        if day not in self.verified:
            self.verified[day] = self.archive.complete_receipts(day)
        return self.verified[day]

    def admit(self, receipt: Receipt) -> None:
        day = receipt.day
        refs = self.state["inventory"].setdefault(str(day), [])
        if receipt.receipt_sha256 not in refs:
            refs.append(receipt.receipt_sha256)
            refs.sort()

    def stored(self, day: date) -> list[Receipt]:
        refs = self.state["inventory"].get(str(day), [])
        return [item for item in self.receipts(day) if item.receipt_sha256 in refs]

    def collapse(self, candidate: Receipt, records: list[dict]) -> bool:
        comparable = [item for item in self.stored(candidate.day) if is_final(item)
                      and item.receipt_sha256 != candidate.receipt_sha256]
        if self.promoted is not None and not comparable:
            # Compare nearby admitted finals once a baseline exists.
            for days_ago in range(1, 4):
                neighbour = candidate.day - days_ago * DAY
                if str(neighbour) in self.state["inventory"]:
                    comparable = [item for item in self.stored(neighbour) if is_final(item)]
                    if comparable:
                        break
        if not comparable and candidate.total == 1:
            return True
        if comparable:
            baseline = max(comparable, key=lambda item: item.version_order)
        else:
            baseline = next((item for item in self.receipts(candidate.day)
                             if item.source == "daily" and not item.is_seed and item.total >= 1000), None)
        return baseline is not None and (
            candidate.total * 10 < baseline.total * 3
            or reporting_markets(records, "historical") * 10
            < reporting_markets(baseline.read_records(), baseline.source) * 3
        )

    def admit_archived(self, day: date, *, require_source_aware: bool = False) -> bool:
        qualifying_receipt = False
        for receipt in sorted(self.receipts(day), key=lambda item: item.version_order):
            if receipt.is_seed:
                continue
            if receipt.source == "daily":
                if receipt.schema_version == 2 and ist_day(receipt.fetched_at) != day:
                    continue
            elif (day >= self.day or not is_final(receipt) or
                  (receipt.receipt_sha256 not in self.state["inventory"].get(str(day), ())
                   and self.collapse(receipt, receipt.read_records()))):
                continue
            self.admit(receipt)
            if receipt.schema_version == 2 or not require_source_aware:
                qualifying_receipt = True
        return qualifying_receipt

    def attempt(self, source: SourceId, day: date, *, deadline: float, force: bool = False,
                purpose: str = "due", transport_failure: str | None = None) -> dict:
        started = self.budget.now()
        calls_before = self.budget.requests.get((source, day), 0)
        result = {"sourceId": source, "targetDate": str(day), "slot": self.key, "purpose": purpose,
                  "startedAt": timestamp(started), "status": "failed", "reason": None,
                  "expectedRows": None, "receivedRows": 0, "sourceUpdatedAt": None,
                  "receiptSha256": None, "fullVerification": force}
        probe: Probe | None = None
        receipt = None
        try:
            if transport_failure:
                raise CaptureError(transport_failure)
            self.budget.check(source, day, deadline)
            transport = self.transport(source, day, deadline)
            probe = transport.probe()
            if source == "daily" and ist_day(self.budget.now()) != day:
                raise CaptureError("daily_midnight_rollover")
            if not probe.total:
                raise CaptureError("no_rows", status="empty", expected=0)
            if probe.total > MAX_PAGES * LIMIT:
                raise CaptureError("oversize_capture", status="partial")
            if source == "historical" and day >= ist_day(started):
                raise CaptureError("late_historical_refresh", status="awaiting_final")

            previous = self.state["attempts"][source].get(str(day), {})
            verify = force or previous.get("reason") == "historical_collapse_hold"
            checked = None if verify else self.archive.check_unchanged(probe, self.budget.now())
            if checked is None:
                capture = transport.collect(probe, now=self.budget.now)
                if source == "daily" and ist_day(capture.fetched_at) != day:
                    raise CaptureError("daily_midnight_rollover")
                receipt = self.archive.store_source(capture)
                self.verified.pop(day, None)
                result["status"] = "ok"
            else:
                receipt = checked.receipt
                result["status"] = "unchanged"
            result.update(expectedRows=receipt.total, receivedRows=receipt.total,
                          sourceUpdatedAt=receipt.metadata["updated_date"], receiptSha256=receipt.receipt_sha256)
            if source == "historical":
                if not is_final(receipt) or day >= self.day:
                    raise CaptureError("late_historical_refresh", status="awaiting_final")
                admitted = receipt.receipt_sha256 in self.state["inventory"].get(str(day), [])
                if not admitted and self.collapse(receipt, receipt.read_records()):
                    raise CaptureError("historical_collapse_hold", status="held")
            if purpose != "archive":
                self.admit(receipt)
                for daily in self.receipts(day):
                    if daily.source == "daily" and not daily.is_seed:
                        self.admit(daily)
        except CaptureError as error:
            reason = str(error)
            if reason in {"page_cap_or_budget", "page_budget_exceeded"}:
                reason = "oversize_capture"
            if self.budget.now().astimezone(IST).date() != day and source == "daily" and not transport_failure:
                reason = "daily_midnight_rollover"
            result.update(status=error.status, reason=reason)
            if result["sourceUpdatedAt"] is None:
                result.update(expectedRows=error.expected if error.expected is not None else (
                    probe.total if probe else None), receivedRows=error.received,
                    sourceUpdatedAt=timestamp(error.updated) if error.updated else (
                        probe.updated_date if probe else None))

        finished = self.budget.now()
        result.update(attemptedAt=timestamp(finished), nextAttemptAt=self.schedule.next(max(finished, self.slot)),
                      requestCount=self.budget.requests.get((source, day), 0) - calls_before)
        if purpose == "due":
            self.due[source, day] = result
            previous = self.state["attempts"][source].get(str(day))
            if not previous or parse_timestamp(previous["attemptedAt"]) <= finished:
                self.state["attempts"][source][str(day)] = result
        elif purpose == "history":
            self.state["history"][str(day)] = result
        else:
            self.archive_repairs.append(result)
        return result

    def due_work(self, *, transport_failure: str | None = None) -> None:
        deadline = self.budget.deadline
        historical_deadline = min(deadline, self.budget.monotonic() + 8 * 60)

        def historical(target: date, stop: float) -> dict:
            forced_offset = 1 + self.day.toordinal() % 3
            forced = target == self.day - forced_offset * DAY and str(self.day) not in self.state["forced"]
            result = self.attempt("historical", target, deadline=stop, force=forced,
                                  transport_failure=transport_failure)
            if forced and result["status"] in GOOD:
                self.state["forced"][str(self.day)] = str(target)
            return result

        while True:
            historical(self.day - DAY, historical_deadline)
            if not transport_failure:
                actual = ist_day(self.budget.now())
                if actual != self.day:
                    self.day = actual
                    continue
            today = self.attempt("daily", self.day, deadline=deadline, transport_failure=transport_failure)
            if today["reason"] != "daily_midnight_rollover":
                break
            self.day = ist_day(self.budget.now())

        for offset in (2, 3):
            target = self.day - offset * DAY
            if ("historical", target) not in self.due:
                historical(target, deadline)

        yesterday = self.due["historical", self.day - DAY]
        for attempt in (yesterday, today):
            if attempt["status"] in GOOD:
                candidate = parse_iso_date(attempt["targetDate"])
                self.promoted = max(self.promoted or candidate, candidate)
        self.state["promotedDate"] = str(self.promoted) if self.promoted else None

        missed = self.slot.date()
        if missed < self.day and ("historical", missed) not in self.due and not transport_failure:
            # Very late delivery can preserve a receipt without changing the serving window.
            window_start = (self.promoted or self.day) - 29 * DAY
            purpose = "due" if missed >= window_start else "archive"
            self.attempt("historical", missed, deadline=deadline, purpose=purpose)

    def warm_history(self, *, fetch: bool = True) -> dict:
        if self.promoted is None:
            return {"throughDate": None, "observedDays": 0, "pendingDates": [], "lastVerifiedAt": None}
        dates = [self.promoted - n * DAY for n in range(30)]
        history = self.state["history"]
        pending = []
        for target in dates:
            key = str(target)
            if key in self.state["inventory"] or target >= self.day:
                continue
            if self.admit_archived(target):
                history[key] = {"status": "reused", "attemptedAt": timestamp(self.budget.now())}
            elif ("historical", target) not in self.due:
                pending.append(target)
        if fetch:
            pending.sort(key=lambda target: history.get(str(target), {}).get("attemptedAt", ""))
            for target in pending[:2]:
                try:
                    self.budget.check("historical", target, self.budget.deadline)
                except CaptureError:
                    break
                self.attempt("historical", target, deadline=self.budget.deadline, purpose="history")
        missing = [str(day) for day in dates if str(day) not in self.state["inventory"]]
        verified = [history[str(day)]["attemptedAt"] for day in dates if str(day) in history
                    and history[str(day)]["status"] in GOOD | {"reused", "empty"}]
        verified.extend(attempt["attemptedAt"] for attempt in self.due.values()
                        if attempt["status"] in GOOD and attempt["targetDate"] in self.state["inventory"])
        previous = self.state["slots"].get(self.state["latestSlot"], {}).get("history", {})
        if previous.get("lastVerifiedAt"):
            verified.append(previous["lastVerifiedAt"])
        return {"throughDate": str(self.promoted), "observedDays": 30 - len(missing), "pendingDates": missing,
                "lastVerifiedAt": max(verified, default=None)}

    def slot_health(self, history: dict) -> dict:
        today = self.due["daily", self.day]
        missed_slot_date = self.slot.date() != self.day
        early_empty = (not missed_slot_date and self.slot.time() == self.schedule.times[0]
                       and today["status"] == "empty")

        def satisfied(attempt: dict) -> bool:
            if attempt["status"] in GOOD:
                return True
            if attempt is today:
                return early_empty
            if attempt["sourceId"] == "daily" and attempt["reason"] == "daily_midnight_rollover":
                return True
            day = parse_iso_date(attempt["targetDate"])
            return self.day - day in (2 * DAY, 3 * DAY) and attempt["status"] == "empty"

        attempts = [*self.due.values(), *self.archive_repairs]
        complete = not missed_slot_date and all(satisfied(attempt) for attempt in attempts)
        finished = self.budget.now()
        next_attempt = self.schedule.next(
            max(finished, self.slot), fallbacks=self.fallback_enabled and not complete,
            satisfied={slot for slot, result in self.state["slots"].items() if result["status"] == "satisfied"},
        )
        for attempt in attempts:
            if not satisfied(attempt):
                attempt["nextAttemptAt"] = next_attempt
        health = {"slot": self.key, "startedAt": timestamp(self.started), "executionDate": str(self.day),
                  "finishedAt": timestamp(finished), "nextAttemptAt": next_attempt,
                  "status": "satisfied" if complete else "incomplete",
                  "attempts": list(self.due.values()), "archiveRepairs": self.archive_repairs, "history": history,
                  "proxyCalls": dict(self.budget.calls)}
        if missed_slot_date:
            health["reason"] = "missed_slot_date"
        self.state["slots"][self.key] = health
        latest = self.state["latestSlot"]
        if latest is None or parse_timestamp(latest) <= self.slot:
            self.state["latestSlot"] = self.key
        return health


@dataclass(frozen=True)
class PilotReceipt(Receipt):
    projection: Screened

    def screened(self, coverage: Coverage) -> Screened:
        return self.projection


class PilotProjection:
    """Supply v1 observations from admitted receipts without writing synthetic archive rows."""

    def __init__(self, coverage: Coverage, registry: Registry):
        self.coverage = coverage
        self.registry = registry
        self.pilot_places = {market["id"]: place for place, market in coverage.markets.items()}
        self.projected: dict[date, PilotReceipt] = {}
        self.finals: set[date] = set()

    def add(self, merged: MergedDay, *, active: bool) -> None:
        selected = merged.historical or max(
            (ref for ref, role in merged.roles.items() if role == "applicable"),
            key=lambda ref: merged.receipts[ref].receipt.version_order)
        part = merged.receipts[selected]
        receipt = part.receipt
        feed = receipt.source
        day = merged.day
        if merged.historical:
            self.finals.add(day)
        uncertain = {key for key, lot in part.screen.lots.items()
                     if lot.prices is not None and lot.commodity_codes and lot.rows - lot.copies > 1}
        missing_codes = set()
        if feed == "historical" and uncertain:
            # The checkpoint tracks supplied codes. Check for an uncoded equivalent raw row as well.
            for raw in receipt.read_records():
                if raw.get("Commodity_Code") is None:
                    adapted = SOURCES[feed].adapt(raw)
                    key = tuple(adapted[field] for field in KEY_FIELDS[:-1])
                    if all(isinstance(value, str) for value in key) and key in uncertain:
                        missing_codes.add(key)

        @lru_cache(maxsize=None)
        def comparable(place, crop, codes):
            state = self.registry.resolve_state(place[0], feed=feed, on=day)
            market = self.registry.resolve_market(place, feed=feed, on=day)
            return not any(code is not None and not code.strip() for code in codes) and all(
                self.registry.resolve_commodity(crop, feed=feed, on=day, state_id=state.entity_id,
                                                market_id=market.entity_id, code=code).comparable
                for code in codes
            )

        quotes = []
        for decision in merged.lots.values():
            winner = decision.winner
            # V1 has one capture time for all the prices on this date.
            if decision.prices is None or winner.receipt != selected or winner.key in missing_codes:
                continue
            place, crop = winner.key[:3], winner.key[3]
            codes = tuple(sorted(part.screen.lots[winner.key].commodity_codes)) or (None,)
            if feed == "historical" and codes == (None,):
                continue
            if self.coverage.pair(place[0], crop) is not None and comparable(place, crop, codes):
                pilot_place = self.pilot_places.get(decision.lot[0][0], place) if len(decision.lot[0]) == 1 else place
                quotes.append(Quote(pilot_place, crop, *winner.key[4:], day, decision.prices))

        quality = {}
        if active:
            original = receipt.screened(self.coverage)
            quality = dict(original.quality, screened=len(quotes), excluded=receipt.total - len(quotes))
        reports = {(self.pilot_places.get(canonical[0], place) if len(canonical) == 1 else place, crop)
                   for _, place, crop, canonical in merged.reports}
        screened = Screened(quotes, [], quality, {}, reports)
        metadata = {
            "arrivalDate": str(day), "fetchedAt": receipt.metadata["fetchedAt"],
            "sourceUpdatedAt": receipt.metadata.get("updated_date", receipt.metadata.get("sourceUpdatedAt")),
            "total": receipt.total, "requestCount": receipt.metadata["requestCount"],
            "recordsSha256": receipt.metadata["recordsSha256"],
        }
        if receipt.is_seed:
            metadata["captureKind"] = "seed"
        self.projected[day] = PilotReceipt(receipt.directory, metadata, screened)

    def receipts(self, window_days: int) -> dict[date, list[Receipt]]:
        first = max(self.projected) - (window_days - 1) * DAY
        return {day: [receipt] for day, receipt in self.projected.items() if day >= first}


def restore_inputs(storage: Releases, coordinator: Coordinator, site: Path, *, cached_before: date) -> None:
    archive = coordinator.archive.path
    current = coordinator.day
    # A yesterday promotion ends its 30-day window one day before today's window.
    served_day = parse_iso_date(read_json(site / VERSION / "latest.json")["arrivalDate"])
    if served_day < current:
        storage.restore_archive(archive, site, current - DAY)
    storage.restore_archive(archive, site, current)
    oldest = (coordinator.promoted or current) - 29 * DAY
    if coordinator.promoted and coordinator.promoted < current - DAY:
        storage.restore_archive(archive, site, coordinator.promoted)
    missed = coordinator.slot.date()
    if missed < current - 29 * DAY and missed < oldest:
        storage.restore_archive(archive, site, missed)

    for day, refs in coordinator.state["inventory"].items():
        # The verified checkpoint covers unchanged older last-quote context.
        if day < str(cached_before):
            continue
        captures = archive / day / "captures"
        if any(not (captures / f"{ref}.json").is_file() for ref in refs):
            storage.restore_archive(archive, site, parse_iso_date(day))


def seed_from_pilot(coordinator: Coordinator, site: Path) -> None:
    manifest = read_json(site / VERSION / "latest.json")
    day = parse_iso_date(manifest["arrivalDate"])
    if (manifest.get("captureKind") == "seed" or day > coordinator.day
            or (coordinator.promoted is not None and day <= coordinator.promoted)):
        return
    for receipt in coordinator.receipts(day):
        if (receipt.schema_version == 1 and not receipt.is_seed
                and receipt.metadata["recordsSha256"] == manifest["captureSha256"]
                and receipt.metadata["fetchedAt"] == manifest["fetchedAt"]):
            coordinator.admit(receipt)
            coordinator.promoted = day
            coordinator.state["promotedDate"] = str(day)
            break


def shadow_publish_v2_hook(journal: Journal, day: date, merged: MergedDay, window: MergedWindow) -> None:
    """Store shadow artifacts in Releases. MP-42 supplies the public v2 publisher here."""
    checkpoint = window.checkpoint()
    checkpoint_name = f"checkpoint-{sha256(checkpoint).hexdigest()}.json"
    body = encode(merged.record())
    merged_name = f"merged-{sha256(body).hexdigest()}.json.gz"
    journal.upload(day, checkpoint_name, checkpoint)
    journal.upload(day, merged_name, gzip.compress(body, mtime=0))
    tag = f"capture-control-{day:%Y-%m}"
    journal.state["checkpoint"] = [tag, checkpoint_name]
    journal.state["mergedDay"] = [tag, merged_name]


def checkpoint_prefix(checkpoint: tuple[str, bytes] | None, state: dict, registry: Registry) -> date:
    if checkpoint is None:
        return date.min
    value = decode(checkpoint[1])
    if (not isinstance(value, dict) or value.get("schemaVersion") != CHECKPOINT_VERSION
            or value.get("algorithmRevision") != MERGE_REVISION or value.get("configRevision") != registry.revision):
        return date.min
    first = parse_iso_date(value["throughDate"]) - 29 * DAY
    prefix = {day: refs for day, refs in state["inventory"].items() if day < str(first)}
    return first if value["olderInventory"] == prefix else date.min


def replay(coordinator: Coordinator, registry: Registry,
           checkpoint: tuple[str, bytes] | None) -> tuple[MergedDay, MergedWindow] | None:
    through = coordinator.promoted
    if through is None:
        return None
    inventory = {parse_iso_date(key): refs for key, refs in coordinator.state["inventory"].items()
                 if parse_iso_date(key) <= through}
    for offset in range(30):
        inventory.setdefault(through - offset * DAY, [])
    merged = merge_day(coordinator.archive, through, registry, execution_day=coordinator.day,
                       receipt_ids=inventory[through])
    window = replay_window(coordinator.archive, through, registry, execution_day=coordinator.day,
                           inventory=inventory, checkpoint=checkpoint)
    return merged, window


def publish_window(site: Path, coverage: Coverage, registry: Registry, shadow: tuple[MergedDay, MergedWindow],
                   *, active_verified: bool, attempted: datetime, preserve_attempt: bool = False) -> None:
    merged, window = shadow
    prior = read_json(site / VERSION / "latest.json")
    active_day = parse_iso_date(prior["arrivalDate"])
    head = max(active_day, merged.day if active_verified else active_day,
               max((day for day, candidate in window.days.items() if candidate.historical), default=active_day))
    first = head - (CROP_REPORT_WINDOW_DAYS - 1) * DAY
    projection = PilotProjection(coverage, registry)
    for day, candidate in window.days.items():
        if not first <= day <= head or not candidate.status:
            continue
        if day < head or candidate.historical or (day == merged.day and active_verified):
            projection.add(candidate, active=day == head)
    if projection.projected:
        selected = projection.projected[max(projection.projected)]
        publish(projection, site, coverage, attempted, selected, final_dates=frozenset(projection.finals),
                preserve_attempt=preserve_attempt or selected.day < active_day)


def publish_pilot(coordinator: Coordinator, site: Path, slot_health: dict,
                  shadow: tuple[MergedDay, MergedWindow] | None, *, registry: Registry | None = None) -> None:
    coverage = Coverage(ROOT)
    today = coordinator.due["daily", coordinator.day]
    attempted = parse_timestamp(today["attemptedAt"])
    if shadow:
        publish_window(site, coverage, registry if registry is not None else Registry(ROOT / "config/registry"),
                       shadow, active_verified=today["status"] in GOOD, attempted=attempted,
                       preserve_attempt=today["status"] not in GOOD)
    if today["status"] not in GOOD:
        updated = today["sourceUpdatedAt"]
        record_failure(site, coverage, attempted, coordinator.day,
                       CaptureError(today["reason"], status=today["status"], expected=today["expectedRows"],
                                    received=today["receivedRows"], updated=parse_timestamp(updated) if updated else None))
    path = site / VERSION / "health.json"
    health = read_json(path)
    latest = coordinator.state["latestSlot"]
    next_attempt = coordinator.state["slots"][latest]["nextAttemptAt"]
    if today["status"] in GOOD and (health["targetDate"], parse_timestamp(health["attemptedAt"])) <= (
        today["targetDate"], attempted
    ):
        reason = health["reason"] if health["reason"] == "same_day_thinner_capture" else None
        health.update(targetDate=today["targetDate"], attemptedAt=today["attemptedAt"], status="ok", reason=reason,
                      expectedRows=today["expectedRows"], receivedRows=today["receivedRows"],
                      sourceUpdatedAt=today["sourceUpdatedAt"], nextAttemptAt=next_attempt)
    elif health["attemptedAt"] == today["attemptedAt"]:
        health["nextAttemptAt"] = next_attempt
    health.update(slotHealth=coordinator.state["slots"][latest], captureHistory=slot_health["history"],
                  sourceAttempts={source: {day: item for day, item in attempts.items()
                                           if parse_iso_date(day) >= coordinator.day - 3 * DAY}
                                  for source, attempts in coordinator.state["attempts"].items()})
    write_json(path, health)


def route(mode: str, default: str, event: str, cron: str, marker: str, date_input: str, recover: bool,
          schedule: Schedule) -> str:
    if mode not in {"", "auto", "daily", "slot"} or default not in {"", "daily", "slot"}:
        raise ValueError("Unknown capture mode")
    if event == "schedule":
        if cron not in [schedule.legacy_cron, *schedule.fallback_crons]:
            raise ValueError("Unknown capture cron")
        if default == "slot":
            return "slot"
        return "daily" if cron == schedule.legacy_cron else "skip"
    if event != "workflow_dispatch":
        raise ValueError("Unknown capture trigger")
    if date_input:
        parse_iso_date(date_input)
    if recover:
        if marker or not date_input:
            raise ValueError("Recovery uses an arrival date")
        return "slot-recover" if mode == "slot" or (mode != "daily" and default == "slot") else "daily"
    if (marker and mode == "daily") or ((marker or mode == "slot") and date_input):
        raise ValueError("Slot calls use the execution date")
    return "slot" if marker or mode == "slot" else "daily"


class ReleaseArchive(Archive):
    """Checkpoint complete captures before the runner can lose its workspace."""

    def __init__(self, path: Path, storage: Releases):
        super().__init__(path)
        self.storage = storage

    def store_source(self, capture: Capture, *, page_size: int = LIMIT) -> Receipt:
        receipt = super().store_source(capture, page_size=page_size)
        day = receipt.day
        tag = f"data-archive-{day:%Y-%m}"
        with TemporaryDirectory(dir=self.path) as directory:
            staging = Path(directory)
            raw = staging / f"{day}-{receipt.raw_path.name}"
            os.link(receipt.raw_path, raw)
            self.storage.upload(tag, [raw])
            path = staging / f"{day}-capture-{receipt.receipt_sha256}.json"
            write_json(path, receipt.metadata)
            self.storage.upload(tag, [path])
        return receipt


def prepare_slot(ticket: Path, *, started: datetime, marker: str, fallback: bool, job: str,
                 schedule: Schedule, storage: Releases | None = None) -> tuple[str, bool]:
    slot = schedule.slot(started, marker, fallback=fallback)
    key = slot.isoformat(timespec="seconds")
    ticket.parent.mkdir(parents=True, exist_ok=True)
    journal = Journal(storage if storage is not None else ControlReleases(), ticket.parent)
    if journal.state["slots"].get(key, {}).get("status") == "satisfied":
        return "skip", False
    allowance = journal.reserve(job, key, started)
    write_json(ticket, {"job": job, "slot": key, "startedAt": timestamp(started)})
    return "slot", any(allowance.values())


def finish_slot(ticket: Path, archive_path: Path, site: Path, prior: Path, *, transport_failure: str | None,
                fallback_enabled: bool = False, bundle_saved: Callable[[], None] | None = None,
                now: Callable[[], datetime] = utc_now) -> int:
    if archive_path.resolve().is_relative_to(site.resolve()):
        raise ValueError("Archive directory must be outside Pages")
    request = read_json(ticket)
    started = parse_timestamp(request["startedAt"])
    elapsed = max(0, (now() - started).total_seconds())
    deadline = time.monotonic() + min(FETCH_SECONDS, max(0, 27 * 60 - elapsed))
    archive_path.mkdir(parents=True, exist_ok=True)
    with (archive_path / ".run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        journal = Journal(ControlReleases(), ticket.parent)
        reservation = journal.state["reservations"][request["job"]]
        if reservation["slot"] != request["slot"] or reservation["startedAt"] != request["startedAt"]:
            raise ValueError("Slot reservation mismatch")
        # A workflow rerun receives a new run-attempt reservation. A consumed local
        # ticket cannot spend its reservation a second time after an interrupted process.
        ticket.unlink()
        budget = FetchBudget(reservation["allowance"], deadline, now=now)

        def transport(source: SourceId, day: date, stop: float) -> LivePages:
            return SlotPages(load_key(ROOT), day, source, budget, stop)

        schedule = Schedule()
        slot = parse_timestamp(request["slot"]).astimezone(IST)
        storage = Releases()
        coordinator = Coordinator(ReleaseArchive(archive_path, storage), journal.state, schedule, slot, budget,
                                  transport, started=started, fallback_enabled=fallback_enabled)
        registry = Registry(ROOT / "config/registry")
        checkpoint, cached_before = restore_checkpoint(journal, registry)
        restore_inputs(storage, coordinator, site, cached_before=cached_before)
        seed_from_pilot(coordinator, site)
        coordinator.due_work(transport_failure=transport_failure)
        history = coordinator.warm_history(fetch=transport_failure is None)
        health = coordinator.slot_health(history)
        shadow = replay(coordinator, registry, checkpoint)
        publish_pilot(coordinator, site, health, shadow, registry=registry)
        day = ist_day(now())
        month = day.strftime("%Y-%m")
        storage.save(archive_path, site, prior, f"bundle-{month}-{request['job']}.zip")
        if bundle_saved is not None:
            bundle_saved()
        if shadow:
            shadow_publish_v2_hook(journal, day, *shadow)
        journal.settle(request["job"], budget.calls)
        prune_health(journal.state, day)
        journal.save(day)
    return int(health["status"] != "satisfied")


def restore_checkpoint(journal: Journal, registry: Registry) -> tuple[tuple[str, bytes] | None, date]:
    try:
        checkpoint = journal.checkpoint()
        return checkpoint, checkpoint_prefix(checkpoint, journal.state, registry)
    except STORE_ERRORS:
        # An unavailable derived checkpoint can be rebuilt from verified raw inputs.
        return None, date.min


def recover_slot(target: date, archive_path: Path, site: Path, prior: Path, *, job: str,
                 bundle_saved: Callable[[], None], now: datetime) -> bool:
    if archive_path.resolve().is_relative_to(site.resolve()) or target > ist_day(now):
        raise ValueError("Invalid archive recovery target")
    archive_path.mkdir(parents=True, exist_ok=True)
    with (archive_path / ".run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        journal = Journal(ControlReleases(), archive_path.parent)
        storage = Releases()
        schedule = Schedule()

        def archive_only(source: SourceId, day: date, deadline: float) -> LivePages:
            raise AssertionError("Archive recovery cannot fetch upstream")

        coordinator = Coordinator(Archive(archive_path), journal.state, schedule,
                                  schedule.slot(now, "", fallback=False), FetchBudget({}, 0, now=lambda: now),
                                  archive_only, started=now)
        registry = Registry(ROOT / "config/registry")
        checkpoint, cached_before = restore_checkpoint(journal, registry)
        restore_inputs(storage, coordinator, site, cached_before=cached_before)
        storage.restore_archive(archive_path, site, target)
        seed_from_pilot(coordinator, site)
        if not coordinator.admit_archived(target, require_source_aware=True):
            raise ValueError("No admissible source-aware receipt for the recovery date")
        served_day = parse_iso_date(read_json(site / VERSION / "latest.json")["arrivalDate"])
        if target < max(served_day, coordinator.promoted or served_day) - (CROP_REPORT_WINDOW_DAYS - 1) * DAY:
            return False
        coordinator.promoted = max(target, coordinator.promoted or target)
        journal.state["promotedDate"] = str(coordinator.promoted)
        history = coordinator.warm_history(fetch=False)
        shadow = replay(coordinator, registry, checkpoint)
        assert shadow is not None
        previous = read_health(site) or {}
        publish_window(site, Coverage(ROOT), registry, shadow, active_verified=coordinator.promoted == target,
                       attempted=now, preserve_attempt=True)
        path = site / VERSION / "health.json"
        health = read_json(path)
        for field in ("slotHealth", "sourceAttempts"):
            if field in previous:
                health[field] = previous[field]
        health["captureHistory"] = history
        write_json(path, health)
        day = ist_day(now)
        storage.save(archive_path, site, prior, f"bundle-{day:%Y-%m}-{job}.zip")
        bundle_saved()
        shadow_publish_v2_hook(journal, day, *shadow)
        journal.save(day)
    return True


def prune_health(state: dict, day: date) -> None:
    first = str(day - 35 * DAY)
    for slot, health in list(state["slots"].items()):
        started = health.get("startedAt")
        if slot != state["latestSlot"] and started and ist_day(parse_timestamp(started)) < day - 35 * DAY:
            if health["status"] == "satisfied":
                state["slots"][slot] = {"status": "satisfied"}
            else:
                del state["slots"][slot]
    for key in ("history", "forced", "usage"):
        for stamp in list(state[key]):
            if stamp[:10] < first:
                del state[key][stamp]
    for attempts in state["attempts"].values():
        for stamp in list(attempts):
            if stamp < first:
                del attempts[stamp]
    for job, reservation in list(state["reservations"].items()):
        if ist_day(parse_timestamp(reservation["startedAt"])) < day - 35 * DAY:
            del state["reservations"][job]
