"""Bounded, exact-date collection from the data.gov.in national resource."""

import os
import re
import time
from dataclasses import dataclass
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .codec import decode, encode, parse_arrival, parse_timestamp, read_json, timestamp, utc_now
from .sigv4 import Credentials, sign_get

RESOURCE_PATH = "/resource/9ef84268-d588-465a-a308-a864a43d0070"
RESOURCE = f"https://api.data.gov.in{RESOURCE_PATH}"
PROXY_REGION = "ap-south-1"
PROXY_URL_PATTERN = re.compile(rf"https://([a-z0-9]+\.lambda-url\.{PROXY_REGION}\.on\.aws)/?")
LIMIT = 1000
MAX_PAGES = 32
MAX_REQUESTS = 80
MAX_BODY_BYTES = 8 * 1024 * 1024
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


def _natural(value) -> int:
    if type(value) is int and value >= 0:
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,12}", value):
        return int(value)
    raise ValueError("Expected nonnegative integer")


def _source_update(value) -> datetime | None:
    return parse_timestamp(value) if value is not None else None


def _validate_dates(records: list[dict], target: date) -> bool:
    try:
        return all(isinstance(row, dict) and parse_arrival(row.get("arrival_date")) == target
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
    def __init__(self, key: str, target: date):
        self.key = key
        self.target = target
        self.requests = 0
        self.next_request = 0.0
        self.opener = build_opener(_NoRedirect())
        self.proxy = _capture_proxy()

    def _request(self, offset: int) -> Request:
        params = {
            "format": "json", "limit": str(LIMIT), "offset": str(offset),
            "filters[arrival_date.keyword]": self.target.strftime("%d/%m/%Y"),
        }
        headers = {"User-Agent": "MandiPulse/1.0", "Accept": "application/json"}
        if self.proxy is None:
            query = urlencode({"api-key": self.key, **params})
            return Request(f"{RESOURCE}?{query}", headers=headers)
        host, credentials = self.proxy
        url, signed_headers = sign_get(host, RESOURCE_PATH, params, {"x-datagov-key": self.key},
                                      credentials, utc_now(), region=PROXY_REGION, service="lambda")
        return Request(url, headers=headers | signed_headers)

    def __call__(self, offset: int) -> dict:
        for attempt in range(MAX_PAGE_ATTEMPTS):
            if self.requests >= MAX_REQUESTS:
                raise CaptureError("request_budget_exceeded")
            time.sleep(max(0, self.next_request - time.monotonic()))
            self.next_request = time.monotonic() + 1.05
            self.requests += 1
            status, retry_after = None, None
            try:
                with self.opener.open(self._request(offset), timeout=25) as response:
                    if response.status != 200:
                        raise CaptureError("unexpected_http_status")
                    expected_bytes = getattr(response, "length", None)
                    data = response.read(MAX_BODY_BYTES + 1)
                if len(data) > MAX_BODY_BYTES:
                    raise CaptureError("oversized_response")
                if expected_bytes is not None and len(data) < expected_bytes:
                    raise HTTPException("Response ended before Content-Length")
                body = decode(data)
                if self.key.encode("ascii") in encode(body):
                    raise CaptureError("credential_in_response")
                return body
            except HTTPError as error:
                status = error.code
                retry_after = error.headers.get("Retry-After") if error.headers else None
                error.close()
                if status not in (408, 429) and not 500 <= status < 600:
                    raise CaptureError("http_client_error") from None
            except (OSError, HTTPException):
                pass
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


def collect_pages(target: date, fetch_page, now=utc_now) -> Capture:
    requests = 0
    for restart in range(2):
        records = []
        expected, source_token, updated = None, None, None

        def failure(reason: str, status: str | None = None) -> CaptureError:
            return CaptureError(reason, status=status or ("partial" if records else "failed"),
                                expected=expected, received=len(records), updated=updated)

        for _ in range(MAX_PAGES):
            offset = len(records)
            try:
                body = fetch_page(offset)
                requests += 1
            except CaptureError as error:
                raise failure(str(error)) from None
            if not isinstance(body, dict) or body.get("status") != "ok" or body.get("error"):
                raise failure("api_body_error")
            try:
                total = _natural(body["total"])
                page_offset = _natural(body["offset"])
                count = _natural(body["count"])
                limit = _natural(body.get("limit", LIMIT))
                page = body["records"]
                epoch = body.get("updated")
                if epoch is not None:
                    epoch = _natural(epoch)
                page_updated = _source_update(body.get("updated_date"))
                if page_updated is None and epoch is not None:
                    page_updated = datetime.fromtimestamp(epoch, timezone.utc)
                page_token = (page_updated, epoch)
            except (KeyError, TypeError, ValueError, OverflowError, OSError):
                raise failure("invalid_page_metadata") from None
            if expected is None:
                expected, source_token, updated = total, page_token, page_updated
            if page_offset != offset:
                raise failure("offset_drift")
            if total != expected or page_token != source_token:
                if restart == 0:
                    break
                raise failure("source_rollover", "partial")
            if not isinstance(page, list) or count != len(page) or count > min(limit, LIMIT) or offset + count > total:
                raise failure("page_count_mismatch")
            if total == 0:
                raise failure("no_rows", "empty")
            if not page:
                raise failure("empty_page", "partial")
            if offset + count < total and page_updated is None:
                raise failure("missing_source_version", "partial")
            if total > MAX_PAGES * LIMIT or (limit < LIMIT and offset + count < total):
                raise failure("page_cap_or_budget", "partial")
            if not _validate_dates(page, target):
                if restart == 0:
                    break
                raise failure("arrival_date_drift", "partial")
            records.extend(page)
            if len(records) == expected:
                return Capture(target, now(), updated, records, getattr(fetch_page, "requests", requests))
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
    if not _validate_dates(records, target):
        raise CaptureError("arrival_date_drift", status="partial", expected=expected,
                           received=len(records), updated=updated)
    return Capture(target, fetched_at, updated, records, request_count)
