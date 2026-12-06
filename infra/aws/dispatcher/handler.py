"""Dispatch one pinned GitHub workflow for a recent Scheduler slot."""

import http.client
import json
import os
import random
import re
import signal
import time
from collections.abc import Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from hmac import digest
from typing import Protocol

REGION = "ap-south-1"
PARAMETER_NAME = "/mandi-pulse/dispatcher/github-token"
GITHUB_HOST = "api.github.com"
GITHUB_OWNER = "deepakkmeena9414"
GITHUB_REPOSITORY = "mandi-pulse"
GITHUB_API_VERSION = "2026-03-10"
GITHUB_REF = "main"
WORKFLOWS = {"capture": "capture.yml", "watchdog": "freshness-watchdog.yml"}
SLOT_INPUT = "scheduled_slot_ist"
IST = timezone(timedelta(hours=5, minutes=30))
SLOT_MAX_AGE = 600
FUTURE_TOLERANCE = 5
IO_TIMEOUT = 3
LOG_RESERVE = 5
RETURN_RESERVE = 1
MAX_RETRIES = 2
MAX_THROTTLE_DELAY = 60
SECONDARY_THROTTLE_DELAY = 60
MAX_RESPONSE_BYTES = 16_384
HTTP_FAILURES = (OSError, http.client.HTTPException)
AWS_FAILURES = HTTP_FAILURES + (KeyError,)


class DispatchError(Exception):
    """A fixed, safe error suitable for Lambda's Errors metric."""


class DeadlineExceeded(Exception):
    """The current I/O operation reached its wall-clock deadline."""


class LambdaContext(Protocol):
    def get_remaining_time_in_millis(self) -> int: ...


@dataclass(frozen=True)
class Outcome:
    http_class: str
    run_id: int | None = None
    retry_delay: float | None = None


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def expire_deadline(_signum, _frame) -> None:
    raise DeadlineExceeded


@contextmanager
def io_deadline(deadline: float):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise DeadlineExceeded

    # The synchronous Linux Lambda handler runs on the main thread. Socket
    # timeouts alone can restart across TLS, HTTP headers and buffered reads.
    previous_handler = signal.signal(signal.SIGALRM, expire_deadline)
    try:
        signal.setitimer(signal.ITIMER_REAL, remaining)
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous_handler)


def read_json(response: http.client.HTTPResponse) -> dict:
    body = response.read(MAX_RESPONSE_BYTES + 1)
    if len(body) > MAX_RESPONSE_BYTES or response.length:
        return {}
    try:
        decoded = json.loads(body)
    except (ValueError, RecursionError):
        return {}
    return decoded if isinstance(decoded, dict) else {}


def aws_json(service: str, operation: str, payload: dict) -> tuple[int, dict]:
    """Sign a fixed AWS JSON POST using Lambda's temporary role credentials."""
    host = f"{service}.{REGION}.amazonaws.com"
    # The two AWS JSON protocols both use HTTPS and sign the payload.
    body = json.dumps(payload, separators=(",", ":")).encode()
    timestamp = utc_now().strftime("%Y%m%dT%H%M%SZ")
    date = timestamp[:8]
    headers = {
        "content-type": "application/x-amz-json-1.1",
        "host": host,
        "x-amz-date": timestamp,
        "x-amz-security-token": os.environ["AWS_SESSION_TOKEN"],
        "x-amz-target": operation,
    }
    signed_names = ";".join(sorted(headers))
    canonical_headers = "".join(f"{name}:{headers[name]}\n" for name in sorted(headers))
    canonical_request = "\n".join(
        ("POST", "/", "", canonical_headers, signed_names, sha256(body).hexdigest())
    )
    scope = f"{date}/{REGION}/{service}/aws4_request"
    to_sign = "\n".join(("AWS4-HMAC-SHA256", timestamp, scope,
                         sha256(canonical_request.encode()).hexdigest()))
    key = ("AWS4" + os.environ["AWS_SECRET_ACCESS_KEY"]).encode()
    for part in (date, REGION, service, "aws4_request"):
        key = digest(key, part.encode(), "sha256")
    signature = digest(key, to_sign.encode(), "sha256").hex()
    headers["authorization"] = (
        f"AWS4-HMAC-SHA256 Credential={os.environ['AWS_ACCESS_KEY_ID']}/{scope},"
        f"SignedHeaders={signed_names},Signature={signature}"
    )
    connection = http.client.HTTPSConnection(host, timeout=IO_TIMEOUT)
    try:
        connection.request("POST", "/", body=body, headers=headers)
        response = connection.getresponse()
        return response.status, read_json(response)
    finally:
        connection.close()


def read_token() -> str:
    try:
        status, body = aws_json("ssm", "AmazonSSM.GetParameter", {
            "Name": PARAMETER_NAME, "WithDecryption": True,
        })
    except AWS_FAILURES:
        raise DispatchError("ssm_unavailable") from None

    error = body.get("__type")
    if isinstance(error, str) and error.rsplit("#", 1)[-1] == "ParameterNotFound":
        raise DispatchError("missing_parameter")
    parameter = body.get("Parameter")
    if status != 200 or not isinstance(parameter, dict):
        raise DispatchError("ssm_unavailable")

    token = parameter.get("Value")
    if (parameter.get("Type") != "SecureString" or parameter.get("Name") != PARAMETER_NAME
            or not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,512}", token)):
        raise DispatchError("invalid_parameter")
    return token


def write_log(record: dict) -> None:
    # CloudWatch accepts concurrent PutLogEvents calls to this exact stream without sequence tokens.
    try:
        status, body = aws_json("logs", "Logs_20140328.PutLogEvents", {
            "logGroupName": os.environ["DISPATCHER_LOG_GROUP"],
            "logStreamName": os.environ["DISPATCHER_LOG_STREAM"],
            "logEvents": [{"timestamp": time.time_ns() // 1_000_000, "message": json.dumps(record)}],
        })
    except AWS_FAILURES:
        raise DispatchError("log_write_failed") from None
    if status != 200 or "rejectedLogEventsInfo" in body:
        raise DispatchError("log_write_failed")


def retry_after(value: str, now: datetime) -> float | None:
    if re.fullmatch(r"[0-9]{1,12}", value):
        return float(value)
    try:
        instant = parsedate_to_datetime(value)
        if instant.tzinfo is None:
            return None
        return max(0, (instant - now).total_seconds())
    except (ValueError, OverflowError):
        return None


def throttle_delay(response: http.client.HTTPResponse, now: datetime, after: float | None) -> float:
    if response.getheader("X-RateLimit-Remaining") == "0":
        reset = response.getheader("X-RateLimit-Reset", "")
        if re.fullmatch(r"[0-9]{1,12}", reset):
            return max(0, int(reset) - now.timestamp(), after or 0)
    return after if after is not None else SECONDARY_THROTTLE_DELAY


def github_outcome(response: http.client.HTTPResponse) -> Outcome:
    status = response.status
    if status == 204:
        return Outcome("success")
    if status == 200:
        try:
            run_id = read_json(response).get("workflow_run_id")
        except HTTP_FAILURES:
            return Outcome("possible_duplicate")
        if type(run_id) is int and 0 < run_id < 10**20:
            return Outcome("success", run_id)
        return Outcome("possible_duplicate")
    if 200 <= status < 300:
        return Outcome("possible_duplicate")
    if status == 401:
        return Outcome("http_401")
    if status in (403, 429):
        now = utc_now()
        after = retry_after(response.getheader("Retry-After", ""), now)
        if status == 403 and after is None and response.getheader("X-RateLimit-Remaining") != "0":
            try:
                message = read_json(response).get("message")
            except HTTP_FAILURES:
                message = None
            if not isinstance(message, str) or not any(
                phrase in message.lower() for phrase in ("secondary rate limit", "api rate limit exceeded")
            ):
                return Outcome("http_403_permission")
        return Outcome(f"http_{status}_throttle", retry_delay=throttle_delay(response, now, after))
    if 500 <= status < 600:
        return Outcome("http_5xx", retry_delay=0)
    if status in (400, 404, 405, 410, 422) or 300 <= status < 400:
        return Outcome("invalid_workflow_configuration")
    return Outcome("unexpected_github_status")


def dispatch_github(target: str, token: str, payload: dict, deadline: float) -> Outcome:
    path = f"/repos/{GITHUB_OWNER}/{GITHUB_REPOSITORY}/actions/workflows/{WORKFLOWS[target]}/dispatches"
    connection = http.client.HTTPSConnection(GITHUB_HOST, timeout=IO_TIMEOUT)
    post_started = False
    try:
        with io_deadline(deadline):
            connection.connect()
            if time.monotonic() >= deadline:
                return Outcome("delivery_deadline")
            post_started = True
            connection.request("POST", path, body=json.dumps(payload), headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "User-Agent": "MandiPulse-Dispatcher",
                "X-GitHub-Api-Version": GITHUB_API_VERSION,
            })
            response = connection.getresponse()
            return github_outcome(response)
    except (DeadlineExceeded, *HTTP_FAILURES) as error:
        # Once a POST may have been sent, its acceptance is unknown.
        if post_started:
            return Outcome("possible_duplicate")
        if isinstance(error, DeadlineExceeded):
            return Outcome("delivery_deadline")
        return Outcome("transport_error", retry_delay=0)
    finally:
        connection.close()


def parse_slot(value: object) -> datetime | None:
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value
    ):
        return None
    try:
        return datetime.fromisoformat(value).astimezone(IST)
    except (ValueError, OverflowError):
        return None


def deliver(target: str, slot_ist: str, deadline: float) -> Outcome:
    marker = os.environ.get(f"{target.upper()}_SLOT_INPUT", "")
    if marker not in ("", SLOT_INPUT):
        return Outcome("invalid_workflow_configuration")
    if deadline - time.monotonic() <= IO_TIMEOUT:
        return Outcome("delivery_deadline")
    try:
        with io_deadline(deadline):
            token = read_token()
    except DeadlineExceeded:
        return Outcome("delivery_deadline")
    except DispatchError as error:
        return Outcome(str(error))

    payload = {"ref": GITHUB_REF}
    if marker:
        payload["inputs"] = {marker: slot_ist}

    for attempt in range(MAX_RETRIES + 1):
        if deadline - time.monotonic() <= IO_TIMEOUT:
            return Outcome("delivery_deadline")
        outcome = dispatch_github(target, token, payload, deadline)
        if outcome.retry_delay is None:
            return outcome
        if attempt == MAX_RETRIES:
            return Outcome(f"{outcome.http_class}_retry_exhausted")
        delay = max(outcome.retry_delay, 2**attempt) + random.uniform(0.1, 0.5)
        if outcome.retry_delay > MAX_THROTTLE_DELAY or delay + IO_TIMEOUT >= deadline - time.monotonic():
            return Outcome(f"{outcome.http_class}_retry_window")
        time.sleep(delay)


def handler(event: object, context: LambdaContext) -> dict:
    started = time.monotonic()
    invocation_deadline = started + context.get_remaining_time_in_millis() / 1000
    now = utc_now()
    values = event if isinstance(event, Mapping) else {}
    supplied_target = values.get("target")
    target = supplied_target if isinstance(supplied_target, str) and supplied_target in WORKFLOWS else None
    slot = parse_slot(values.get("scheduled_time"))
    slot_ist = slot.isoformat(timespec="seconds") if slot else None

    if target is None or slot is None:
        outcome = Outcome("invalid_event")
    else:
        age = (now - slot).total_seconds()
        if age >= SLOT_MAX_AGE or age < -FUTURE_TOLERANCE:
            outcome = Outcome("invalid_slot_age")
        else:
            deadline = min(started + SLOT_MAX_AGE - age, invocation_deadline - LOG_RESERVE)
            outcome = deliver(target, slot_ist, deadline)

    record = {"slot_ist": slot_ist, "target": target, "http_class": outcome.http_class,
              "duration_ms": round((time.monotonic() - started) * 1000)}
    if outcome.run_id is not None:
        record["run_id"] = outcome.run_id
    try:
        with io_deadline(invocation_deadline - RETURN_RESERVE):
            write_log(record)
    except (DispatchError, DeadlineExceeded):
        record["log_error"] = "log_write_failed"
    if outcome.http_class not in ("success", "possible_duplicate"):
        raise DispatchError(outcome.http_class)
    return record
