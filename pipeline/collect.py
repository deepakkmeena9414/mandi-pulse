"""Bounded, exact-date collection from the two national data.gov.in feeds."""

import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from functools import partial
from http.client import HTTPException
from pathlib import Path
from typing import Literal
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPSHandler, HTTPRedirectHandler, Request, build_opener

from infra.aws.capture_proxy.handler import (
    DeadlineHTTPSConnection, ResponseTooLarge, read_page_body,
)

from .codec import ROOT, decode, digest, encode, parse_arrival, parse_timestamp, read_json, timestamp, utc_now
from .sigv4 import Credentials, sign_get

SourceId = Literal["daily", "historical"]


@dataclass(frozen=True)
class SourceAdapter:
    path: str
    date_filter: str
    fields: tuple[tuple[str, str], ...]

    def adapt(self, record: dict) -> dict:
        return {field: record.get(raw_name) for field, raw_name in self.fields}


DAILY_FIELDS = (
    "state", "district", "market", "commodity", "variety", "grade",
    "arrival_date", "min_price", "max_price", "modal_price",
)
SOURCES: dict[SourceId, SourceAdapter] = {
    "daily": SourceAdapter(
        "/resource/9ef84268-d588-465a-a308-a864a43d0070",
        "filters[arrival_date.keyword]", tuple((field, field) for field in DAILY_FIELDS),
    ),
    "historical": SourceAdapter(
        "/resource/35985678-0d79-46b4-9ed6-6f13308a1d24",
        "filters[Arrival_Date]",
        (
            ("state", "State"), ("district", "District"), ("market", "Market"),
            ("commodity", "Commodity"), ("variety", "Variety"), ("grade", "Grade"),
            ("arrival_date", "Arrival_Date"), ("min_price", "Min_Price"),
            ("max_price", "Max_Price"), ("modal_price", "Modal_Price"),
        ),
    ),
}
RESOURCE_PATH = SOURCES["daily"].path
UPSTREAM = "https://api.data.gov.in"
RESOURCE = f"{UPSTREAM}{RESOURCE_PATH}"
PROXY_REGION = "ap-south-1"
PROXY_URL_PATTERN = re.compile(rf"https://([a-z0-9]+\.lambda-url\.{PROXY_REGION}\.on\.aws)/?")
LIMIT = 1000
MAX_PAGES = 32
MAX_REQUESTS = 80
CALLER_TIMEOUT = 70
MAX_PAGE_ATTEMPTS = 4
MAX_RETRY_DELAY_SECONDS = 120


@dataclass(frozen=True)
class Capture:
    arrival_date: date
    fetched_at: datetime
    source_updated_at: datetime | None
    records: list[dict]
    request_count: int
    seed: bool = False
    probe: "Probe | None" = None

    def metadata(self) -> dict:
        metadata = {
            "arrivalDate": self.arrival_date.isoformat(),
            "fetchedAt": timestamp(self.fetched_at),
            "sourceUpdatedAt": timestamp(self.source_updated_at) if self.source_updated_at else None,
            "total": len(self.records), "requestCount": self.request_count,
        }
        if self.seed:
            metadata["captureKind"] = "seed"
        return metadata


class CaptureError(Exception):
    """Fixed reason codes safe for public attempt health."""

    def __init__(self, reason: str, *, status: str = "failed", expected: int | None = None,
                 received: int = 0, updated: datetime | None = None):
        super().__init__(reason)
        self.status = status
        self.expected = expected
        self.received = received
        self.updated = updated
        self.attempted_at: datetime | None = None


@dataclass(frozen=True)
class Probe:
    source: SourceId
    target: date
    total: int
    updated_date: str
    updated: int | str | None
    version: int | str | None
    echoed_date: date | None


def _adapter(source: SourceId) -> SourceAdapter:
    try:
        return SOURCES[source]
    except (KeyError, TypeError):
        raise CaptureError("unknown_source") from None


def load_key(root: Path) -> str:
    key = os.environ.get("DATA_GOV_IN_API_KEY")
    if key is None:
        try:
            for line in (root / ".env").read_text(encoding="utf-8").splitlines():
                match = re.fullmatch(r"\s*(?:export\s+)?DATA_GOV_IN_API_KEY\s*=\s*(.*?)\s*", line)
                if match:
                    key = match[1].strip("\"'")
                    break
        except (OSError, UnicodeError):
            pass
    if not key or not re.fullmatch(r"[a-zA-Z0-9_-]+", key):
        raise CaptureError("missing_or_invalid_api_key")
    return key


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class _DeadlineHTTPSHandler(HTTPSHandler):
    def https_open(self, request):
        connection = partial(DeadlineHTTPSConnection, deadline=time.monotonic() + request.timeout)
        return self.do_open(connection, request, context=self._context)


def _natural(value) -> int:
    if type(value) is int and value >= 0:
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,12}", value):
        return int(value)
    raise ValueError("Expected nonnegative integer")


def _source_update(value) -> datetime | None:
    return parse_timestamp(value) if value is not None else None


def _validate_dates(records: list[dict], target: date, adapter: SourceAdapter) -> bool:
    try:
        return all(isinstance(row, dict) and parse_arrival(adapter.adapt(row)["arrival_date"]) == target
                   for row in records)
    except ValueError:
        return False


def _retry_delay(header: str | None, status: int | None, attempt: int) -> float:
    base = (30 if status == 429 else 2) * 2 ** attempt
    if not header:
        return base
    try:
        seconds = int(header) if header.isascii() and header.isdecimal() else (
            parsedate_to_datetime(header).astimezone(timezone.utc) - utc_now()
        ).total_seconds()
        return max(base, seconds)
    except (ValueError, TypeError, OverflowError):
        return base


def _capture_proxy() -> tuple[str, Credentials] | None:
    url = os.environ.get("CAPTURE_PROXY_URL")
    if url is None:
        return None
    match = PROXY_URL_PATTERN.fullmatch(url)
    if not match:
        raise CaptureError("invalid_capture_proxy_url")
    access_key = os.environ.get("AWS_ACCESS_KEY_ID")
    secret_key = os.environ.get("AWS_SECRET_ACCESS_KEY")
    session_token = os.environ.get("AWS_SESSION_TOKEN")
    if not access_key or not secret_key or not session_token:
        raise CaptureError("missing_capture_proxy_credentials")
    return match[1], Credentials(access_key, secret_key, session_token)


class LivePages:
    def __init__(self, key: str, target: date, source: SourceId = "daily"):
        self.adapter = _adapter(source)
        self.source = source
        self.key = key
        self.target = target
        self.requests = 0
        self.next_request = 0.0
        self.opener = build_opener(_NoRedirect(), _DeadlineHTTPSHandler())
        self.proxy = _capture_proxy()

    def _request(self, offset: int, limit: int) -> Request:
        date_filter = f"{self.target.day:02d}/{self.target.month:02d}/{self.target.year:04d}"
        params = {
            "format": "json", "limit": str(limit), "offset": str(offset),
            self.adapter.date_filter: date_filter,
        }
        headers = {"User-Agent": "MandiPulse/1.0", "Accept": "application/json"}
        if self.proxy is None:
            query = urlencode({"api-key": self.key, **params})
            return Request(f"{UPSTREAM}{self.adapter.path}?{query}", headers=headers)
        host, credentials = self.proxy
        url, signed_headers = sign_get(host, self.adapter.path, params, {"x-datagov-key": self.key},
                                      credentials, utc_now(), region=PROXY_REGION, service="lambda")
        return Request(url, headers=headers | signed_headers)

    def __call__(self, offset: int) -> dict:
        return self._fetch(offset, LIMIT)

    def probe(self) -> Probe:
        page = _parse_page(self._fetch(0, 1), 1)
        if page.offset != 0:
            raise CaptureError("offset_drift")
        if not _page_count_matches(page, 1):
            raise CaptureError("page_count_mismatch")
        if page.limit != 1:
            raise CaptureError("probe_limit_mismatch")
        if page.count != min(page.total, 1):
            raise CaptureError("probe_count_mismatch")
        if page.updated_date is None:
            raise CaptureError("missing_source_version")
        if not _validate_dates(page.records, self.target, self.adapter):
            raise CaptureError("arrival_date_drift")
        return Probe(self.source, self.target, page.total, page.updated_date, page.updated,
                     page.version, self.target if page.records else None)

    def collect(self, probe_result: Probe | None = None, *, now=utc_now) -> Capture:
        """Fetch a complete feed version, sharing the probe's request budget."""
        if probe_result is None:
            probe_result = self.probe()
        if probe_result.source != self.source or probe_result.target != self.target:
            raise CaptureError("probe_target_mismatch")
        return _collect_pages(self.target, self, now, self.source, probe_result, self.probe)

    def _fetch(self, offset: int, limit: int) -> dict:
        for attempt in range(MAX_PAGE_ATTEMPTS):
            if self.requests >= MAX_REQUESTS:
                raise CaptureError("request_budget_exceeded")
            time.sleep(max(0, self.next_request - time.monotonic()))
            self.next_request = time.monotonic() + 1.05
            self.requests += 1
            status, retry_after = None, None
            try:
                request = self._request(offset, limit)
                deadline = time.monotonic() + CALLER_TIMEOUT
                with self.opener.open(request, timeout=CALLER_TIMEOUT) as response:
                    if response.status != 200:
                        raise CaptureError("unexpected_http_status")
                    data = read_page_body(response, deadline)
                literal_key = self.key.encode("ascii")
                if literal_key in data:
                    raise CaptureError("credential_in_response")
                body = decode(data)
                if literal_key in encode(body):
                    raise CaptureError("credential_in_response")
                return body
            except HTTPError as error:
                status = error.code
                retry_after = error.headers.get("Retry-After") if error.headers else None
                error.close()
                if 300 <= status < 400:
                    raise CaptureError("http_redirect") from None
                if status not in (408, 429) and not 500 <= status < 600:
                    raise CaptureError("http_client_error") from None
            except (OSError, HTTPException):
                pass
            except ResponseTooLarge:
                raise CaptureError("oversized_response") from None
            except (ValueError, RecursionError):
                raise CaptureError("invalid_json_response") from None
            detail = "network_error"
            if status == 429:
                detail = "rate_limited"
            elif status is not None and status >= 500:
                detail = "http_server_error"
            delay = _retry_delay(retry_after, status, attempt)
            if attempt == MAX_PAGE_ATTEMPTS - 1 or delay > MAX_RETRY_DELAY_SECONDS:
                raise CaptureError(detail) from None
            self.next_request = max(self.next_request, time.monotonic() + delay)
        raise AssertionError("Retry loop must return or raise")


def probe(source: SourceId, target: date, *, key: str | None = None) -> Probe:
    """Return metadata from a limit-1 request without exposing its row."""
    _adapter(source)
    return LivePages(load_key(ROOT) if key is None else key, target, source).probe()


@dataclass(frozen=True)
class _Page:
    total: int
    offset: int
    count: int
    limit: int
    records: list[dict]
    updated_date: str | None
    updated: int | str | None
    version: int | str | None
    source_updated_at: datetime | None


def _parse_page(body: dict, requested_limit: int) -> _Page:
    if not isinstance(body, dict) or body.get("status") != "ok" or body.get("error"):
        raise CaptureError("api_body_error")
    try:
        updated_date = body.get("updated_date")
        updated = body.get("updated")
        epoch = None if updated is None else _natural(updated)
        parsed_date = _source_update(updated_date)
        if parsed_date is None and epoch is not None:
            parsed_date = datetime.fromtimestamp(epoch, timezone.utc)
        version = body.get("version")
        if version is not None and type(version) not in (str, int):
            raise ValueError
        return _Page(
            _natural(body["total"]), _natural(body["offset"]), _natural(body["count"]),
            _natural(body.get("limit", requested_limit)), body["records"], updated_date,
            updated, version, parsed_date,
        )
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        raise CaptureError("invalid_page_metadata") from None


def _page_count_matches(page: _Page, limit: int) -> bool:
    return (isinstance(page.records, list) and page.count == len(page.records)
            and page.count <= min(page.limit, limit) and page.offset + page.count <= page.total)


def collect_pages(target: date, fetch_page: Callable[[int], dict], now: Callable[[], datetime] = utc_now,
                  *, source: SourceId | None = None) -> Capture:
    if isinstance(fetch_page, LivePages):
        if fetch_page.target != target or (source is not None and source != fetch_page.source):
            raise CaptureError("transport_target_mismatch")
        source = fetch_page.source
    return _collect_pages(target, fetch_page, now, "daily" if source is None else source)


def _collect_pages(target: date, fetch_page: Callable[[int], dict], now: Callable[[], datetime],
                   source: SourceId, probe_result: Probe | None = None,
                   reprobe: Callable[[], Probe] | None = None) -> Capture:
    adapter = _adapter(source)
    requests = 0
    for restart in range(2):
        records = []
        seen_pages = set()
        expected, source_token, updated = None, None, None

        def failure(reason: str, status: str | None = None) -> CaptureError:
            return CaptureError(reason, status=status or ("partial" if records else "failed"),
                                expected=expected, received=len(records), updated=updated)

        for _ in range(MAX_PAGES):
            offset = len(records)
            try:
                body = fetch_page(offset)
                requests += 1
                page = _parse_page(body, LIMIT)
                if source == "daily" and probe_result is None:
                    # Preserve the legacy daily comparison of normalized timestamps and epochs.
                    epoch = None if page.updated is None else _natural(page.updated)
                    page_token = (page.source_updated_at, epoch, page.version)
                else:
                    page_token = (page.updated_date, page.updated, page.version)
                if expected is None:
                    expected, source_token, updated = page.total, page_token, page.source_updated_at
                if page.offset != offset:
                    raise CaptureError("offset_drift")
            except CaptureError as error:
                raise failure(str(error)) from None
            if probe_result is not None:
                expected = probe_result.total
                source_token = (probe_result.updated_date, probe_result.updated, probe_result.version)
            if page.total != expected or page_token != source_token:
                if restart:
                    reason = "probe_version_drift" if probe_result is not None else "source_rollover"
                    raise failure(reason, "partial")
                if reprobe is not None:
                    try:
                        probe_result = reprobe()
                    except CaptureError as error:
                        raise failure(str(error)) from None
                break
            if not _page_count_matches(page, LIMIT):
                raise failure("page_count_mismatch")
            if page.total == 0:
                raise failure("no_rows", "empty")
            if not page.records:
                raise failure("empty_page", "partial")
            incomplete = offset + page.count < page.total
            if incomplete and page.source_updated_at is None:
                raise failure("missing_source_version", "partial")
            if page.total > MAX_PAGES * LIMIT or (page.limit < LIMIT and incomplete):
                raise failure("page_cap_or_budget", "partial")
            if not _validate_dates(page.records, target, adapter):
                if source == "daily" and probe_result is None and restart == 0:
                    break
                raise failure("arrival_date_drift", "partial")
            # Sort only the row digests. Keep multiplicity and leave archive order intact.
            page_digest = digest(sorted(digest(row) for row in page.records))
            if page_digest in seen_pages:
                raise failure("repeated_page", "partial")
            seen_pages.add(page_digest)
            records.extend(page.records)
            if len(records) == expected:
                return Capture(target, now(), updated, records, getattr(fetch_page, "requests", requests),
                               probe=probe_result)
        else:
            raise failure("page_budget_exceeded", "partial")
    raise AssertionError("Restart loop must return or raise")


def read_capture(path: Path, target: date) -> Capture:
    """Read a saved national snapshot or a scripted page fixture."""
    try:
        snapshot = read_json(path)
        metadata = snapshot["metadata"]
        fetched_at = parse_timestamp(metadata["fetched_at"])
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
        raise CaptureError("invalid_offline_fixture") from None
    try:
        try:
            return _read_snapshot(snapshot, metadata, fetched_at, target)
        except (ValueError, KeyError, TypeError, OverflowError):
            raise CaptureError("invalid_offline_fixture") from None
    except CaptureError as error:
        error.attempted_at = fetched_at
        raise


def _read_snapshot(snapshot, metadata, fetched_at: datetime, target: date) -> Capture:
    updated = _source_update(metadata.get("source_updated_at"))
    if "pages" in snapshot:
        pages = iter(snapshot["pages"])
        end = object()

        def fetch_page(offset):
            try:
                return next(pages)
            except StopIteration:
                raise CaptureError("fixture_pages_exhausted") from None

        capture = collect_pages(target, fetch_page, now=lambda: fetched_at)
        if next(pages, end) is not end:
            raise CaptureError("unexpected_fixture_pages")
        return capture
    expected = _natural(metadata["total"])
    request_count = _natural(metadata.get("request_count", 0))
    records = snapshot["records"]
    if not isinstance(records, list):
        raise ValueError("Expected record list")
    if expected != len(records) or metadata.get("status", "ok") != "ok":
        raise CaptureError("incomplete_offline_capture", status="partial", expected=expected,
                           received=len(records), updated=updated)
    if not records:
        raise CaptureError("no_rows", status="empty", expected=0, updated=updated)
    if not _validate_dates(records, target, SOURCES["daily"]):
        raise CaptureError("arrival_date_drift", status="partial", expected=expected,
                           received=len(records), updated=updated)
    return Capture(target, fetched_at, updated, records, request_count)
