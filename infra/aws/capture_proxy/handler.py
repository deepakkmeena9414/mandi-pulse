"""Buffered Function URL adapter for one data.gov.in resource."""

import base64
import json
import re
import time
from contextlib import closing
from datetime import datetime
from http.client import HTTPException, HTTPResponse, HTTPSConnection
from urllib.parse import parse_qsl, urlencode

UPSTREAM_HOST = "api.data.gov.in"
RESOURCE_PATH = "/resource/9ef84268-d588-465a-a308-a864a43d0070"
DATE_FILTER = "filters[arrival_date.keyword]"
ALLOWED_PARAMS = {"format", "offset", "limit", DATE_FILTER}
UPSTREAM_TIMEOUT = 20
READ_CHUNK = 64 * 1024
# Base64 adds four bytes per three raw bytes. Leave room for the Lambda JSON envelope.
MAX_BODY_BYTES = 4_400_000


def _response(status: int, body: bytes, headers: dict[str, str] | None = None) -> dict:
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json", "cache-control": "no-store", **(headers or {})},
        "body": base64.b64encode(body).decode("ascii"),
        "isBase64Encoded": True,
    }


def _error(status: int, reason: str, headers: dict[str, str] | None = None) -> dict:
    return _response(status, json.dumps({"error": reason}).encode("ascii"), headers)


def _query(raw: str) -> dict[str, str]:
    if not isinstance(raw, str) or len(raw) > 512:
        raise ValueError
    pairs = parse_qsl(raw, keep_blank_values=True, strict_parsing=True, errors="strict",
                      max_num_fields=len(ALLOWED_PARAMS))
    params = dict(pairs)
    if len(params) != len(pairs) or params.keys() != ALLOWED_PARAMS:
        raise ValueError
    if params["format"] != "json" or not re.fullmatch(r"[0-9]{1,12}", params["offset"]):
        raise ValueError
    limit = params["limit"]
    if not re.fullmatch(r"[0-9]{1,4}", limit) or not 1 <= int(limit) <= 1000:
        raise ValueError
    if not re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4}", params[DATE_FILTER]):
        raise ValueError
    datetime.strptime(params[DATE_FILTER], "%d/%m/%Y")
    return params


def _read_body(upstream: HTTPResponse, deadline: float) -> bytes:
    expected = upstream.length
    if expected is not None and expected > MAX_BODY_BYTES:
        raise ValueError
    body = bytearray()
    while True:
        if time.monotonic() >= deadline:
            raise TimeoutError
        chunk = upstream.read1(min(READ_CHUNK, MAX_BODY_BYTES + 1 - len(body)))
        if not chunk:
            break
        body.extend(chunk)
        if len(body) > MAX_BODY_BYTES:
            raise ValueError
    if expected is not None and expected != len(body):
        raise HTTPException
    return bytes(body)


def _proxy(event: dict, started: float) -> dict:
    if event.get("requestContext", {}).get("http", {}).get("method") != "GET":
        return _error(405, "method_not_allowed", {"allow": "GET"})
    if event.get("rawPath") != RESOURCE_PATH:
        return _error(404, "resource_not_found")
    if event.get("body"):
        return _error(400, "body_not_allowed")
    try:
        params = _query(event.get("rawQueryString", ""))
    except ValueError:
        return _error(400, "invalid_query")
    keys = [value for name, value in (event.get("headers") or {}).items()
            if name.lower() == "x-datagov-key"]
    if len(keys) != 1 or not isinstance(keys[0], str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,512}", keys[0]):
        return _error(400, "missing_or_invalid_datagov_key")
    key = keys[0]
    params["api-key"] = key

    try:
        with closing(HTTPSConnection(UPSTREAM_HOST, timeout=UPSTREAM_TIMEOUT)) as connection:
            connection.request("GET", f"{RESOURCE_PATH}?{urlencode(params)}",
                               headers={"Accept": "application/json", "User-Agent": "MandiPulse/1.0"})
            with connection.getresponse() as upstream:
                # HTTPSConnection returns redirects as-is and never follows a Location header.
                if not 200 <= upstream.status <= 599:
                    return _error(502, "invalid_upstream_status")
                headers = {}
                retry_after = upstream.getheader("Retry-After")
                if retry_after and len(retry_after) <= 128 and retry_after.isascii() \
                        and retry_after.isprintable() and key not in retry_after:
                    headers["retry-after"] = retry_after
                try:
                    body = _read_body(upstream, started + UPSTREAM_TIMEOUT)
                except (HTTPException, OSError, ValueError):
                    if upstream.status != 429:
                        raise
                    return _error(429, "upstream_body_unavailable", headers)
                if key.encode("ascii") in body:
                    return _error(502, "credential_in_upstream_response")
                content_type = upstream.getheader("Content-Type")
                if content_type and len(content_type) <= 128 and content_type.isascii() \
                        and content_type.isprintable() and key not in content_type:
                    headers["content-type"] = content_type
                return _response(upstream.status, body, headers)
    except TimeoutError:
        return _error(504, "upstream_timeout")
    except (OSError, HTTPException):
        return _error(502, "upstream_connection_error")
    except ValueError:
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
