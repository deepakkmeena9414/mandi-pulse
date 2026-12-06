"""Buffered Function URL adapter for two fixed data.gov.in resources."""

import base64
import io
import json
import re
import socket
import time
from contextlib import closing
from datetime import datetime, timezone
from email.utils import format_datetime, parsedate_to_datetime
from http.client import HTTPException, HTTPResponse, HTTPSConnection
from queue import Empty, Queue
from threading import Thread
from urllib.parse import parse_qsl, urlencode

UPSTREAM_HOST = "api.data.gov.in"
DATE_FILTERS = {
    "/resource/9ef84268-d588-465a-a308-a864a43d0070": "filters[arrival_date.keyword]",
    "/resource/35985678-0d79-46b4-9ed6-6f13308a1d24": "filters[Arrival_Date]",
}
UPSTREAM_TIMEOUT = 45
READ_CHUNK = 64 * 1024
# Base64 adds four bytes per three raw bytes. Leave room for the Lambda JSON envelope.
MAX_BODY_BYTES = 4_400_000

_HTTP_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
_HTTP_CLOCK = r"[0-9]{2}:[0-9]{2}:[0-9]{2}"
_RFC850_DATE = re.compile(
    r"(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday), "
    rf"([0-9]{{2}})-([A-Z][a-z]{{2}})-([0-9]{{2}}) ({_HTTP_CLOCK}) GMT"
)
_ASCTIME_DATE = re.compile(
    rf"([A-Z][a-z]{{2}}) ([A-Z][a-z]{{2}}) ([0-9]{{2}}| [0-9]) ({_HTTP_CLOCK}) ([0-9]{{4}})"
)


class ResponseTooLarge(ValueError):
    pass


def remaining_time(deadline: float) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError
    return remaining


class _DeadlineReader(io.RawIOBase):
    def __init__(self, sock: socket.socket, deadline: float):
        # The socket's file keeps it alive after HTTPConnection closes its own reference.
        self.socket = sock
        self.stream = sock.makefile("rb", buffering=0)
        self.deadline = deadline

    def readable(self):
        return True

    def readinto(self, buffer):
        self.socket.settimeout(remaining_time(self.deadline))
        return self.stream.readinto(memoryview(buffer)[:READ_CHUNK])

    def close(self):
        self.stream.close()
        super().close()


class _DeadlineSocket:
    """Supply a bounded file to http.client for headers, framing and body alike."""

    def __init__(self, sock: socket.socket, deadline: float):
        self.socket = sock
        self.deadline = deadline

    def makefile(self, mode):
        return io.BufferedReader(_DeadlineReader(self.socket, self.deadline))


def _resolve(host: str, port: int, deadline: float) -> list:
    # getaddrinfo has no timeout argument. Only resolution runs in the daemon.
    result = Queue(maxsize=1)

    def resolve():
        try:
            result.put(socket.getaddrinfo(host, port, type=socket.SOCK_STREAM))
        except OSError:
            result.put(None)

    Thread(target=resolve, daemon=True).start()
    try:
        addresses = result.get(timeout=remaining_time(deadline))
    except Empty:
        raise TimeoutError from None
    if not addresses:
        raise OSError("DNS resolution failed")
    return addresses


class DeadlineHTTPSConnection(HTTPSConnection):
    def __init__(self, host: str, *, deadline: float, **kwargs):
        super().__init__(host, **kwargs)
        self.deadline = deadline

    def response_class(self, sock, *args, **kwargs) -> HTTPResponse:
        return HTTPResponse(_DeadlineSocket(sock, self.deadline), *args, **kwargs)

    def connect(self):
        # Budget DNS, all address candidates and the TLS handshake together.
        addresses = _resolve(self.host, self.port, self.deadline)
        for family, kind, protocol, _, address in addresses:
            remaining_time(self.deadline)
            candidate = None
            try:
                candidate = socket.socket(family, kind, protocol)
                candidate.settimeout(remaining_time(self.deadline))
                candidate.connect(address)
            except OSError:
                if candidate is not None:
                    candidate.close()
                continue
            self.sock = candidate
            break
        else:
            remaining_time(self.deadline)
            raise OSError("TCP connection failed")

        try:
            if self._tunnel_host:
                self._tunnel()
            self.sock.settimeout(remaining_time(self.deadline))
            self.sock = self._context.wrap_socket(self.sock, server_hostname=self._tunnel_host or self.host)
            self.sock.settimeout(remaining_time(self.deadline))
        except BaseException:
            self.close()
            raise

    def send(self, data):
        if self.sock is not None:
            self.sock.settimeout(remaining_time(self.deadline))
        super().send(data)


def read_page_body(upstream: HTTPResponse, deadline: float) -> bytes:
    expected = getattr(upstream, "length", None)
    if expected is not None and expected > MAX_BODY_BYTES:
        raise ResponseTooLarge
    body = bytearray()
    while True:
        remaining_time(deadline)
        chunk = upstream.read1(min(READ_CHUNK, MAX_BODY_BYTES + 1 - len(body)))
        remaining_time(deadline)
        if not chunk:
            break
        body.extend(chunk)
        if len(body) > MAX_BODY_BYTES:
            raise ResponseTooLarge
    if expected is not None and expected != len(body):
        raise HTTPException("Incomplete response body")
    return bytes(body)


def _response(status: int, body: bytes, headers: dict[str, str] | None = None) -> dict:
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json", "cache-control": "no-store", **(headers or {})},
        "body": base64.b64encode(body).decode("ascii"),
        "isBase64Encoded": True,
    }


def _error(status: int, reason: str, headers: dict[str, str] | None = None) -> dict:
    return _response(status, json.dumps({"error": reason}).encode("ascii"), headers)


def _query(raw: str, date_filter: str) -> dict[str, str]:
    allowed = {"format", "offset", "limit", date_filter}
    if not isinstance(raw, str) or len(raw) > 512:
        raise ValueError
    pairs = parse_qsl(raw, keep_blank_values=True, strict_parsing=True, errors="strict",
                      max_num_fields=len(allowed))
    params = dict(pairs)
    if len(params) != len(pairs) or params.keys() != allowed:
        raise ValueError
    if params["format"] != "json" or not re.fullmatch(r"[0-9]{1,12}", params["offset"]):
        raise ValueError
    limit = params["limit"]
    if not re.fullmatch(r"[0-9]{1,4}", limit) or not 1 <= int(limit) <= 1000:
        raise ValueError
    if not re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4}", params[date_filter]):
        raise ValueError
    datetime.strptime(params[date_filter], "%d/%m/%Y")
    return params


def _normalise_http_date(value: str) -> str:
    if rfc850 := _RFC850_DATE.fullmatch(value):
        weekday, day, month, short_year, clock = rfc850.groups()
        # Use the most recent matching year no more than 50 years ahead.
        now = datetime.now(timezone.utc)
        latest_year = now.year + 50
        year = latest_year - (latest_year - int(short_year)) % 100
        date_and_time = (_HTTP_MONTHS.index(month) + 1, int(day), clock)
        if year == latest_year and date_and_time > (now.month, now.day, now.strftime("%H:%M:%S")):
            year -= 100
        value = f"{weekday[:3]}, {day} {month} {year:04d} {clock} GMT"
    elif asctime := _ASCTIME_DATE.fullmatch(value):
        weekday, month, day, clock, year = asctime.groups()
        value = f"{weekday}, {int(day):02d} {month} {year} {clock} GMT"

    # A strict round trip rejects impossible dates, wrong weekdays and extra text.
    if format_datetime(parsedate_to_datetime(value), usegmt=True) != value:
        raise ValueError("Invalid HTTP date")
    return value


def _retry_after(value: str | None, key: str) -> dict[str, str]:
    if not value or len(value) > 128 or not value.isascii() or not value.isprintable() or key in value:
        return {}
    if not value.isdecimal():
        try:
            value = _normalise_http_date(value)
        except (ValueError, TypeError, OverflowError):
            return {}
        if key in value:
            return {}
    return {"retry-after": value}


def _body_echoes_key(body: bytes, key: str) -> bool:
    literal = key.encode("ascii")
    if literal in body:
        return True
    # Every allowed key character can also be represented by a JSON Unicode escape.
    unescaped = re.sub(rb"\\u00([0-7][0-9a-fA-F])", lambda match: bytes([int(match[1], 16)]), body)
    return literal in unescaped


def _upstream_response(upstream: HTTPResponse, key: str, deadline: float) -> dict:
    status = upstream.status
    if 300 <= status < 400:
        return _error(502, "upstream_redirect")
    if not 200 <= status <= 599:
        return _error(502, "invalid_upstream_status")
    headers = _retry_after(upstream.getheader("Retry-After"), key)
    try:
        body = read_page_body(upstream, deadline)
    except (HTTPException, OSError, ResponseTooLarge):
        if status == 429:
            return _error(429, "upstream_body_unavailable", headers)
        raise

    # Forward only the expected response headers, and never echo a credential.
    echoed_header = any(
        name.lower() in {"authorization", "proxy-authorization", "x-amz-security-token", "x-datagov-key"}
        or key in name or key in value for name, value in upstream.getheaders()
    )
    if echoed_header or _body_echoes_key(body, key):
        return _error(429 if status == 429 else 502, "credential_in_upstream_response", headers)
    if upstream.getheader("Content-Encoding", "identity").lower() != "identity":
        return _error(429 if status == 429 else 502, "unsupported_upstream_encoding", headers)
    if status == 429:
        try:
            json.loads(body)
        except (ValueError, RecursionError):
            return _error(429, "upstream_body_unavailable", headers)
    content_type = upstream.getheader("Content-Type")
    if content_type and re.fullmatch(r"[a-zA-Z0-9.+-]+/[a-zA-Z0-9.+-]+(?:; charset=[a-zA-Z0-9_-]+)?",
                                     content_type) and len(content_type) <= 128:
        headers["content-type"] = content_type
    return _response(status, body, headers)


def _proxy(event: dict, started: float) -> dict:
    context = event.get("requestContext", {})
    if context.get("http", {}).get("method") != "GET":
        return _error(405, "method_not_allowed", {"allow": "GET"})
    path = event.get("rawPath")
    if not isinstance(path, str) or path not in DATE_FILTERS:
        return _error(404, "resource_not_found")
    if event.get("body"):
        return _error(400, "body_not_allowed")
    try:
        params = _query(event.get("rawQueryString", ""), DATE_FILTERS[path])
    except ValueError:
        return _error(400, "invalid_query")

    # AWS_IAM on the Function URL verifies SigV4 before invoking the handler.
    request_headers = event.get("headers") or {}
    hosts = [value for name, value in request_headers.items() if name.lower() == "host"]
    if (hosts and hosts != [context.get("domainName")]) or any(
        name.lower() in {"forwarded", "x-forwarded-host"} for name in request_headers
    ):
        return _error(400, "invalid_host")
    keys = [value for name, value in request_headers.items() if name.lower() == "x-datagov-key"]
    if len(keys) != 1 or not isinstance(keys[0], str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,512}", keys[0]):
        return _error(400, "missing_or_invalid_datagov_key")
    key = keys[0]
    params["api-key"] = key

    deadline = started + UPSTREAM_TIMEOUT
    try:
        with closing(DeadlineHTTPSConnection(UPSTREAM_HOST, deadline=deadline)) as connection:
            connection.request("GET", f"{path}?{urlencode(params)}",
                               headers={"Accept": "application/json", "User-Agent": "MandiPulse/1.0"})
            with connection.getresponse() as upstream:
                return _upstream_response(upstream, key, deadline)
    except TimeoutError:
        return _error(504, "upstream_timeout")
    except (OSError, HTTPException):
        return _error(502, "upstream_connection_error")
    except ResponseTooLarge:
        return _error(502, "upstream_response_too_large")


def handler(event: dict, _context) -> dict:
    started = time.monotonic()
    result = _proxy(event, started)
    encoded = result["body"]
    padding = len(encoded) - len(encoded.rstrip("="))
    byte_count = len(encoded) // 4 * 3 - padding
    print(json.dumps({"status": result["statusCode"], "duration_ms": round((time.monotonic() - started) * 1000),
                      "bytes": byte_count}))
    return result
