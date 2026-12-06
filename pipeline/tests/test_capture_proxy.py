"""Offline tests for the deployed handler and the signed pipeline transport."""

import io
import json
import os
import socket
import unittest
from base64 import b64decode
from contextlib import redirect_stdout
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from email.message import Message
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit

from infra.aws.capture_proxy import handler as proxy
from pipeline import collect
from pipeline.codec import ROOT, encode, read_json
from pipeline.sigv4 import EMPTY_PAYLOAD_HASH, Credentials, sign_get

DAY = date(2026, 11, 29)
NOW = datetime(2026, 11, 29, 11, 30, 15, tzinfo=timezone.utc)
KEY = "fixture-datagov-key"
PROXY_URL = "https://fixture123.lambda-url.ap-south-1.on.aws/"
PROXY_HOST = urlsplit(PROXY_URL).hostname
AWS_ENV = {
    "CAPTURE_PROXY_URL": PROXY_URL,
    "AWS_ACCESS_KEY_ID": "ASIAEXAMPLE",
    "AWS_SECRET_ACCESS_KEY": "synthetic-secret-for-request-fixture",
    "AWS_SESSION_TOKEN": "synthetic-session-token",
}
PARAMS = {"format": "json", "limit": "1000", "offset": "0",
          "filters[arrival_date.keyword]": "29/11/2026"}
HISTORICAL_DAY = date(2026, 12, 4)
HISTORICAL_PATH = "/resource/35985678-0d79-46b4-9ed6-6f13308a1d24"
HISTORICAL_FILTER = "filters[Arrival_Date]"
FIXTURES = ROOT / "data/fixtures"
UPDATE = "2026-12-05T23:34:47Z"


def setUpModule():
    for name in ("socket", "create_connection", "getaddrinfo", "gethostbyname",
                 "gethostbyname_ex", "gethostbyaddr", "getnameinfo"):
        guard = patch.object(socket, name, side_effect=AssertionError("Network disabled in tests"))
        guard.start()
        unittest.addModuleCleanup(guard.stop)


def event(**changes):
    return {
        "version": "2.0",
        "requestContext": {"http": {"method": "GET"}, "domainName": PROXY_HOST},
        "rawPath": collect.RESOURCE_PATH,
        "rawQueryString": urlencode(PARAMS),
        "headers": {"X-DataGov-Key": KEY, "host": PROXY_HOST, "authorization": "fixture-aws-authorization"},
    } | changes


def upstream_response(body, status=200, headers=None, length=None):
    stream = io.BytesIO(body)
    stream.status = status
    stream.length = length
    stream.getheader = (headers or {}).get
    stream.getheaders = (headers or {}).items
    return stream


def page(rows, *, total=None, offset=0, limit=1000, **metadata):
    return {
        "status": "ok", "total": len(rows) if total is None else total, "count": len(rows),
        "offset": offset, "limit": limit, "updated_date": UPDATE, "updated": "1796513687",
        "records": rows,
    } | metadata


def page_response(body):
    data = encode(body)
    return upstream_response(data, length=len(data))


class HandlerTests(unittest.TestCase):
    def setUp(self):
        fake_connection = patch.object(proxy, "DeadlineHTTPSConnection")
        self.connection_type = fake_connection.start()
        self.addCleanup(fake_connection.stop)
        self.connection = self.connection_type.return_value

    def call(self, request):
        with redirect_stdout(io.StringIO()) as output:
            response = proxy.handler(request, None)
        log = json.loads(output.getvalue())
        self.assertEqual(log.keys(), {"status", "duration_ms", "bytes"})
        self.assertEqual(log["status"], response["statusCode"])
        self.assertGreaterEqual(log["duration_ms"], 0)
        self.assertNotIn(KEY, output.getvalue())
        body = b64decode(response["body"])
        self.assertEqual(log["bytes"], len(body))
        self.assertNotIn(KEY.encode(), body)
        self.assertNotIn(KEY, str(response["headers"]))
        return response, body

    def test_fixed_upstream_with_key_added_only_to_its_query(self):
        body = '{"records":[{"market":"मंडी"}]}'.encode("utf-8")
        self.connection.getresponse.return_value = upstream_response(body, length=len(body))
        with patch("infra.aws.capture_proxy.handler.time.monotonic", return_value=0):
            response, returned = self.call(event())
        self.assertEqual((response["statusCode"], returned), (200, body))
        self.connection_type.assert_called_once_with("api.data.gov.in", deadline=45)
        method, target = self.connection.request.call_args.args
        self.assertEqual((method, urlsplit(target).path), ("GET", collect.RESOURCE_PATH))
        self.assertEqual(parse_qs(urlsplit(target).query),
                         {name: [value] for name, value in (PARAMS | {"api-key": KEY}).items()})
        self.assertEqual(self.connection.request.call_args.kwargs["headers"],
                         {"Accept": "application/json", "User-Agent": "MandiPulse/1.0"})
        self.connection.close.assert_called_once()

    def test_rejects_disallowed_requests_before_contacting_upstream(self):
        for request, status, reason in (
            (event(requestContext={"http": {"method": "POST"}}), 405, "method_not_allowed"),
            (event(rawPath=collect.RESOURCE_PATH + "/"), 404, "resource_not_found"),
            (event(rawPath="/resource/other"), 404, "resource_not_found"),
            (event(body="body"), 400, "body_not_allowed"),
            (event(headers={"x-datagov-key": KEY, "Host": "api.data.gov.in"}), 400, "invalid_host"),
            (event(headers={"x-datagov-key": KEY, "x-forwarded-host": PROXY_HOST}), 400, "invalid_host"),
            (event(headers={}), 400, "missing_or_invalid_datagov_key"),
            (event(headers={"x-datagov-key": f"{KEY},second"}), 400, "missing_or_invalid_datagov_key"),
            (event(headers={"x-datagov-key": "key&offset=0"}), 400, "missing_or_invalid_datagov_key"),
        ):
            with self.subTest(reason=reason):
                response, body = self.call(request)
                self.assertEqual((response["statusCode"], json.loads(body)["error"]), (status, reason))
        query = urlencode(PARAMS)
        for rejected_query in (
            "", query + "&api-key=fixture", query + "&offset=1", query.replace("offset=0", "limit=25"),
            query.replace("limit=1000", "limit=1001"), query.replace("offset=0", "offset=-1"),
            query.replace("limit=1000", "limit=0"), query + "&host=example.invalid",
            query.replace("format=json", "format=csv"), query.replace("29%2F11", "31%2F11"),
            query.replace("arrival_date.keyword", "commodity.keyword"), query.replace("json", "%FF"),
        ):
            with self.subTest(query=rejected_query):
                response, body = self.call(event(rawQueryString=rejected_query))
                self.assertEqual((response["statusCode"], json.loads(body)["error"]), (400, "invalid_query"))
        self.connection_type.assert_not_called()

    def test_enforces_exact_filter_for_both_paths(self):
        common = {"format": "json", "limit": "1", "offset": "0"}
        for path, valid_filter, other_filter, wrong_case in (
            (collect.RESOURCE_PATH, "filters[arrival_date.keyword]", HISTORICAL_FILTER,
             "filters[Arrival_Date.keyword]"),
            (HISTORICAL_PATH, HISTORICAL_FILTER, "filters[arrival_date.keyword]", "filters[arrival_date]"),
        ):
            self.connection.getresponse.return_value = upstream_response(b'{"status":"ok"}')
            response, _ = self.call(event(rawPath=path, rawQueryString=urlencode(
                common | {valid_filter: "04/12/2026"})))
            self.assertEqual(response["statusCode"], 200)
            target = urlsplit(self.connection.request.call_args.args[1])
            self.assertEqual((target.path, parse_qs(target.query)), (path, {
                "format": ["json"], "limit": ["1"], "offset": ["0"],
                valid_filter: ["04/12/2026"], "api-key": [KEY],
            }))
            self.connection.request.reset_mock()
            for bad_filter in (other_filter, valid_filter.upper(), wrong_case):
                with self.subTest(path=path, filter=bad_filter):
                    response, body = self.call(event(rawPath=path, rawQueryString=urlencode(
                        common | {bad_filter: "04/12/2026"})))
                    self.assertEqual((response["statusCode"], json.loads(body)["error"]), (400, "invalid_query"))
            self.connection.request.assert_not_called()

    def test_passes_error_status_and_retry_after_without_unlisted_headers(self):
        for status in (429, 503):
            with self.subTest(status=status):
                self.connection.getresponse.return_value = upstream_response(
                    b'{"error":"upstream reply"}', status,
                    {"Retry-After": "45", "Set-Cookie": "sample=value", "Content-Type": "application/json"},
                )
                response, body = self.call(event())
                self.assertEqual((response["statusCode"], body), (status, b'{"error":"upstream reply"}'))
                self.assertEqual(response["headers"],
                                 {"content-type": "application/json", "cache-control": "no-store", "retry-after": "45"})

    def test_redirect_is_rejected_without_reading_body_or_forwarding_location(self):
        stream = upstream_response(b"", 302, {"Location": f"https://example.invalid/?api-key={KEY}"})
        stream.read1 = MagicMock(side_effect=AssertionError("Redirect body should stay unread"))
        self.connection.getresponse.return_value = stream
        response, body = self.call(event())
        self.assertEqual((response["statusCode"], json.loads(body)["error"]), (502, "upstream_redirect"))
        self.assertNotIn("location", response["headers"])
        self.connection.request.assert_called_once()

    def test_truncated_rate_limit_response_keeps_status_and_safe_retry_after(self):
        for retry_after, expected in (
            ("90", "90"), ("Sun, 29 Nov 2026 11:32:00 GMT", "Sun, 29 Nov 2026 11:32:00 GMT"),
            ("tomorrow", None), (f"90 {KEY}", None), ("90\r\nX-Extra: value", None),
        ):
            with self.subTest(retry_after=retry_after):
                partial_body = KEY.encode("ascii")
                self.connection.getresponse.return_value = upstream_response(
                    partial_body, 429, {"Retry-After": retry_after, "Content-Type": "text/plain"},
                    length=len(partial_body) + 10,
                )
                response, body = self.call(event())
                self.assertEqual(response["statusCode"], 429)
                self.assertEqual(response["headers"].get("retry-after"), expected)
                self.assertEqual(response["headers"]["content-type"], "application/json")
                self.assertEqual(json.loads(body), {"error": "upstream_body_unavailable"})

    def test_malformed_rate_limit_json_keeps_status_and_retry_after(self):
        self.connection.getresponse.return_value = upstream_response(b'{"bad', 429, {"Retry-After": "45"})
        response, body = self.call(event())
        self.assertEqual((response["statusCode"], response["headers"]["retry-after"]), (429, "45"))
        self.assertEqual(json.loads(body), {"error": "upstream_body_unavailable"})

    def test_rejects_echoed_key_and_suppresses_upstream_exception_text(self):
        for content, headers in (
            (KEY.encode("ascii"), {}),
            (b'{"error":"fixture\\u002ddatagov-key"}', {}),
            (b"{}", {"X-DataGov-Key": KEY}),
            (b"{}", {"Authorization": "synthetic-value"}),
            (b"{}", {"Set-Cookie": f"key={KEY}"}),
        ):
            with self.subTest(headers=headers):
                self.connection.getresponse.return_value = upstream_response(content, 403, headers)
                response, body = self.call(event())
                self.assertEqual((response["statusCode"], json.loads(body)["error"]),
                                 (502, "credential_in_upstream_response"))
        self.connection.request.side_effect = TimeoutError(f"example upstream failure with {KEY}")
        response, body = self.call(event())
        self.assertEqual((response["statusCode"], json.loads(body)["error"]), (504, "upstream_timeout"))

    def test_bounded_response_checks_declared_and_streamed_size_and_truncation(self):
        self.assertEqual(proxy.MAX_BODY_BYTES, 4_400_000)
        for stream, reason in (
            (upstream_response(b"", length=4_400_001), "upstream_response_too_large"),
            (upstream_response(b"x" * 4_400_001), "upstream_response_too_large"),
            (upstream_response(b"short", length=10), "upstream_connection_error"),
        ):
            with self.subTest(reason=reason):
                self.connection.getresponse.return_value = stream
                response, body = self.call(event())
                self.assertEqual((response["statusCode"], json.loads(body)["error"]), (502, reason))
        self.connection.getresponse.return_value = upstream_response(b"x" * proxy.MAX_BODY_BYTES)
        response, body = self.call(event())
        self.assertEqual((response["statusCode"], len(body)), (200, proxy.MAX_BODY_BYTES))
        self.assertLessEqual(len(json.dumps(response).encode("ascii")), 6_000_000)


class _Wire(io.RawIOBase):
    def __init__(self, clock, fragments):
        self.clock = clock
        self.fragments = iter(fragments)
        self.timeouts = []
        self.read_sizes = []

    def settimeout(self, timeout):
        self.timeouts.append(timeout)

    def makefile(self, mode, *, buffering):
        return self

    def sendall(self, data):
        pass

    def readinto(self, buffer):
        self.read_sizes.append(len(buffer))
        data, delay = next(self.fragments, (b"", 0))
        self.clock[0] += min(delay, self.timeouts[-1])
        if delay >= self.timeouts[-1]:
            raise TimeoutError
        buffer[:len(data)] = data
        return len(data)


class DeadlineTests(unittest.TestCase):
    def test_remaining_deadline_applies_to_header_and_chunk_framing_reads(self):
        clock = [0]
        wire = _Wire(clock, (
            (b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n", 10),
            (b"4\r", 10),
            (b"\nPONG\r\n", 10),
            (b"0\r\n\r\n", 0),
        ))
        connection = proxy.DeadlineHTTPSConnection("api.data.gov.in", deadline=45)
        with patch.object(proxy.time, "monotonic", side_effect=lambda: clock[0]):
            with connection.response_class(wire) as response:
                response.begin()
                self.assertEqual(proxy.read_page_body(response, 45), b"PONG")
        self.assertEqual(wire.timeouts, [45, 35, 25, 15])
        self.assertTrue(all(0 < size <= 65_536 for size in wire.read_sizes))

    def test_slow_header_cannot_reset_the_deadline(self):
        clock = [0]
        wire = _Wire(clock, ((b"HTTP/1.1 ", 44), (b"200 OK\r\n\r\n", 2)))
        connection = proxy.DeadlineHTTPSConnection("api.data.gov.in", deadline=45)
        with patch.object(proxy.time, "monotonic", side_effect=lambda: clock[0]):
            with connection.response_class(wire) as response, self.assertRaises(TimeoutError):
                response.begin()
        self.assertEqual(wire.timeouts, [45, 1])
        self.assertEqual(clock[0], 45)

    @patch.dict(os.environ, clear=True)
    @patch("pipeline.collect.time.sleep")
    def test_caller_header_and_body_share_70_second_deadline(self, _sleep):
        clock = [0]
        wire_attempts = [
            _Wire(clock, ((b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n", 69), (b"{}", 2)))
            for _ in range(collect.MAX_PAGE_ATTEMPTS)
        ]

        def connect(connection):
            connection.sock = wire_attempts.pop(0)
            self.assertEqual(connection.deadline - clock[0], 70)

        wires = list(wire_attempts)
        with patch.object(proxy.DeadlineHTTPSConnection, "connect", connect), patch.object(
            proxy.time, "monotonic", side_effect=lambda: clock[0]
        ), self.assertRaisesRegex(collect.CaptureError, "^network_error$"):
            collect.probe("historical", HISTORICAL_DAY, key=KEY)
        self.assertEqual(clock[0], 70 * collect.MAX_PAGE_ATTEMPTS)
        self.assertTrue(all(wire.timeouts[-2:] == [70, 1] for wire in wires))


@patch.dict(os.environ, clear=True)
@patch("pipeline.collect.time.sleep")
class FeedTests(unittest.TestCase):
    def setUp(self):
        self.raw = read_json(FIXTURES / "transport-historical-2026-12-04.json")

    def test_historical_rows_preserve_casing_precision_and_repeated_keys(self, _sleep):
        pages = collect.LivePages(KEY, HISTORICAL_DAY, "historical")
        total = len(self.raw)
        responses = (
            page(self.raw[:1], total=total, limit=1),
            page(self.raw[:8], total=total),
            page(self.raw[8:], total=total, offset=8),
        )
        with patch.object(pages.opener, "open", side_effect=map(page_response, responses)) as request_open:
            capture = pages.collect()
        self.assertEqual(encode(capture.records), encode(self.raw))
        self.assertEqual(capture.request_count, 3)
        self.assertEqual(capture.records[7]["Modal_Price"], Decimal("2668.77"))
        self.assertEqual(pages.adapter.adapt(capture.records[7]), {
            "arrival_date": "04/12/2026", "commodity": "Wheat", "district": "Aligarh", "grade": "FAQ",
            "market": "Aligarh APMC", "max_price": Decimal("2782.2"), "min_price": 2630,
            "modal_price": Decimal("2668.77"), "state": "Uttar Pradesh", "variety": "Dara",
        })
        raghogarh = [row for row in capture.records if row["Market"] == "Raghogarh APMC"]
        self.assertEqual([row["Modal_Price"] for row in raghogarh], [2810, 2830, 2830])
        self.assertEqual([row["Commodity_Code"] for row in raghogarh], [1, 1, 1])
        for call, limit, offset in zip(request_open.call_args_list, ("1", "1000", "1000"), ("0", "0", "8")):
            target = urlsplit(call.args[0].full_url)
            self.assertEqual((target.hostname, target.path), ("api.data.gov.in", HISTORICAL_PATH))
            self.assertEqual(parse_qs(target.query), {
                "api-key": [KEY], "format": ["json"], "limit": [limit], "offset": [offset],
                HISTORICAL_FILTER: ["04/12/2026"],
            })
            self.assertEqual(call.kwargs["timeout"], 70)

    def test_legacy_daily_preserves_lowercase_rows_and_decimal_precision(self, _sleep):
        raw = read_json(FIXTURES / "transport-daily-2026-12-06.json")
        daily = date(2026, 12, 6)
        pages = collect.LivePages(KEY, daily)
        with patch.object(pages.opener, "open", return_value=page_response(page(raw))) as request_open:
            capture = collect.collect_pages(daily, pages)
        self.assertEqual(encode(capture.records), encode(raw))
        self.assertEqual(capture.records[5]["modal_price"], Decimal("8498.6700000000001"))
        request_open.assert_called_once()
        request = urlsplit(request_open.call_args.args[0].full_url)
        self.assertEqual((request.path, parse_qs(request.query)),
                         (collect.RESOURCE_PATH, {
                             "api-key": [KEY], "format": ["json"], "limit": ["1000"], "offset": ["0"],
                             "filters[arrival_date.keyword]": ["06/12/2026"],
                         }))

    def test_limit_one_probe_validates_metadata(self, _sleep):
        collector = collect.LivePages(KEY, HISTORICAL_DAY, "historical")
        first = page(self.raw[:1], total=21_970, limit=1)
        for changes, reason in (
            ({"status": "error"}, "api_body_error"),
            ({"offset": 1}, "offset_drift"),
            ({"count": 2}, "page_count_mismatch"),
            ({"limit": 1000}, "probe_limit_mismatch"),
            ({"records": [], "count": 0}, "probe_count_mismatch"),
            ({"total": -1}, "invalid_page_metadata"),
            ({"updated_date": None}, "missing_source_version"),
            ({"updated_date": "2026-12-05"}, "invalid_page_metadata"),
            ({"records": [{"Arrival_Date": "05/12/2026"}]}, "arrival_date_drift"),
        ):
            with self.subTest(reason=reason), patch.object(
                collector.opener, "open", return_value=page_response(first | changes)
            ), self.assertRaisesRegex(collect.CaptureError, f"^{reason}$"):
                collector.probe()
        with patch.object(collector.opener, "open", return_value=page_response(page([], limit=1))):
            result = collector.probe()
        self.assertEqual((result.total, result.echoed_date), (0, None))

    def test_historical_page_with_wrong_date_fails_closed(self, _sleep):
        for row in ({"Arrival_Date": "05/12/2026"}, {"Arrival_Date": "4/12/2026"},
                    {"arrival_date": "04/12/2026"}):
            collector = collect.LivePages(KEY, HISTORICAL_DAY, "historical")
            responses = page(self.raw[:1], limit=1), page([row])
            with self.subTest(row=row), patch.object(
                collector.opener, "open", side_effect=map(page_response, responses)
            ), self.assertRaisesRegex(collect.CaptureError, "^arrival_date_drift$"):
                collector.collect()

    def test_repeated_page_at_new_offset_fails_closed(self, _sleep):
        two_rows = self.raw[:2]
        bodies = iter((page(two_rows, total=4), page(two_rows, total=4, offset=2)))
        with self.assertRaisesRegex(collect.CaptureError, "^repeated_page$") as caught:
            collect.collect_pages(HISTORICAL_DAY, lambda _: next(bodies), source="historical")
        self.assertEqual((caught.exception.status, caught.exception.received), ("partial", 2))

    def test_probe_version_drift_reprobes_from_zero_once(self, _sleep):
        first, second, third = self.raw[:3]
        versions = ({"updated_date": "2026-12-06T01:00:00Z"}, {"updated": 1796513688}, {"version": "v2"})
        for new_version in versions:
            with self.subTest(version=new_version):
                collector = collect.LivePages(KEY, HISTORICAL_DAY, "historical")
                responses = (
                    page([first], total=2, limit=1), page([first], total=2),
                    page([first], total=2, offset=1, **new_version),
                    page([second], total=2, limit=1, **new_version),
                    page([second, third], **new_version),
                )
                with patch.object(collector.opener, "open", side_effect=map(page_response, responses)) as opened:
                    capture = collector.collect(collector.probe())
                queries = [parse_qs(urlsplit(call.args[0].full_url).query) for call in opened.call_args_list]
                self.assertEqual([query["offset"] for query in queries], [["0"], ["0"], ["1"], ["0"], ["0"]])
                self.assertEqual([query["limit"] for query in queries], [["1"], ["1000"], ["1000"], ["1"], ["1000"]])
                self.assertEqual((capture.records, capture.request_count), ([second, third], 5))

    def test_second_probe_version_drift_fails_closed(self, _sleep):
        collector = collect.LivePages(KEY, HISTORICAL_DAY, "historical")
        rows = self.raw[:1]
        responses = (
            page(rows, limit=1, version="v1"), page(rows, version="v2"),
            page(rows, limit=1, version="v2"), page(rows, version="v3"),
        )
        with patch.object(collector.opener, "open", side_effect=map(page_response, responses)) as opened:
            with self.assertRaisesRegex(collect.CaptureError, "^probe_version_drift$"):
                collector.collect()
        self.assertEqual(opened.call_count, 4)

    def test_caller_rejects_oversized_response_and_redirect(self, _sleep):
        collector = collect.LivePages(KEY, HISTORICAL_DAY, "historical")
        stream = upstream_response(b"x" * 4_400_001)
        with patch.object(collector.opener, "open", return_value=stream), self.assertRaisesRegex(
            collect.CaptureError, "^oversized_response$"
        ):
            collector.probe()
        redirect = HTTPError(PROXY_URL, 302, "Redirect", None, None)
        with patch.object(collector.opener, "open", side_effect=redirect) as opened, self.assertRaisesRegex(
            collect.CaptureError, "^http_redirect$"
        ):
            collector.probe()
        opened.assert_called_once()


class SigningTests(unittest.TestCase):
    def test_aws_published_get_signatures(self):
        # AWS S3 examples use simple paths and exercise an empty value and a sorted query.
        # https://docs.aws.amazon.com/AmazonS3/latest/developerguide/sig-v4-header-based-auth.html
        credentials = Credentials("AKIAIOSFODNN7EXAMPLE", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY")
        instant = datetime(2013, 5, 24, tzinfo=timezone.utc)
        for path, params, extra_headers, signature in (
            ("/test.txt", {}, {"Range": "bytes=0-9"},
             "f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48dd91039c6036bdb41"),
            ("/", {"lifecycle": ""}, {},
             "fea454ca298b7da1c68078a5d1bdbfbbe0d65c699e0f91ac7a200a0136783543"),
            ("/", {"prefix": "J", "max-keys": "2"}, {},
             "34b48302e7b5fa45bde8084f4b7868a86f0a534bc59db6670ed5711ef69dc6f7"),
        ):
            with self.subTest(path=path, params=params):
                _, headers = sign_get("examplebucket.s3.amazonaws.com", path, params,
                                      {"X-Amz-Content-Sha256": EMPTY_PAYLOAD_HASH} | extra_headers,
                                      credentials, instant, region="us-east-1", service="s3")
                self.assertEqual(headers["authorization"].split("Signature=")[1], signature)

    @patch.dict(os.environ, AWS_ENV, clear=True)
    @patch("pipeline.collect.time.sleep")
    @patch("pipeline.collect.time.monotonic", return_value=0)
    @patch("pipeline.collect.utc_now", side_effect=[NOW, NOW + timedelta(seconds=45)])
    def test_collects_a_page_via_proxy_and_signs_each_retry(self, _clock, _monotonic, sleep):
        pages = collect.LivePages(KEY, DAY)
        row = {"arrival_date": "29/11/2026", "market": "Fixture mandi"}
        page = {"status": "ok", "count": 1, "offset": 0, "total": 1, "records": [row]}
        response = upstream_response(json.dumps(page).encode("utf-8"))
        headers = Message()
        headers["Retry-After"] = "45"
        throttled = HTTPError(PROXY_URL, 429, "Rate limit", headers, None)
        with patch.object(pages.opener, "open", side_effect=[throttled, response]) as request_open:
            capture = collect.collect_pages(DAY, pages, now=lambda: NOW)
        first, second = (call.args[0] for call in request_open.call_args_list)
        self.assertEqual(first.full_url, PROXY_URL.rstrip("/") + collect.RESOURCE_PATH
                         + "?filters%5Barrival_date.keyword%5D=29%2F11%2F2026&format=json&limit=1000&offset=0")
        self.assertEqual(first.full_url, second.full_url)
        self.assertNotIn(KEY, first.full_url)
        self.assertEqual(first.get_header("X-datagov-key"), KEY)
        self.assertEqual(first.get_header("X-amz-security-token"), AWS_ENV["AWS_SESSION_TOKEN"])
        # Independently generated with botocore's SigV4Auth and a fixed clock.
        self.assertEqual(first.get_header("Authorization"),
                         "AWS4-HMAC-SHA256 Credential=ASIAEXAMPLE/20261129/ap-south-1/lambda/aws4_request,"
                         "SignedHeaders=host;x-amz-date;x-amz-security-token;x-datagov-key,"
                         "Signature=39b5202a6ae4b29ee07355ccc07d7371a063a88f38ff0177bbc85d2c2ec542df")
        self.assertEqual(second.get_header("X-amz-date"), "20261129T113100Z")
        self.assertNotEqual(first.get_header("Authorization"), second.get_header("Authorization"))
        self.assertEqual((capture.records, capture.request_count), ([row], 2))
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [0, 45])

    def test_invalid_proxy_config_fails_closed(self):
        for url in ("", "http://fixture123.lambda-url.ap-south-1.on.aws/",
                    "https://fixture123.lambda-url.us-east-1.on.aws/",
                    PROXY_URL + "extra", "https://fixture123.lambda-url.ap-south-1.on.aws@invalid.example/"):
            with self.subTest(url=url), patch.dict(os.environ, {"CAPTURE_PROXY_URL": url}, clear=True):
                with self.assertRaisesRegex(collect.CaptureError, "^invalid_capture_proxy_url$"):
                    collect.LivePages(KEY, DAY)
        with patch.dict(os.environ, AWS_ENV | {"AWS_SESSION_TOKEN": ""}, clear=True):
            with self.assertRaisesRegex(collect.CaptureError, "^missing_capture_proxy_credentials$"):
                collect.LivePages(KEY, DAY)

    @patch.dict(os.environ, AWS_ENV, clear=True)
    @patch("pipeline.collect.time.sleep")
    def test_historical_probe_survives_29_seconds_through_proxy(self, _sleep):
        raw = read_json(FIXTURES / "transport-historical-2026-12-04.json")[:1]
        clock = [0]

        def upstream():
            clock[0] += 29
            return page_response(page(raw, limit=1, total=21_970, version="fixture-version"))

        def open_signed(_opener, request, *, timeout):
            self.assertEqual(timeout, 70)
            target = urlsplit(request.full_url)
            self.assertEqual((target.hostname, target.path), (PROXY_HOST, HISTORICAL_PATH))
            self.assertIn("x-datagov-key,", request.get_header("Authorization"))
            with redirect_stdout(io.StringIO()):
                result = proxy.handler(event(
                    rawPath=target.path, rawQueryString=target.query, headers=dict(request.header_items())
                ), None)
            return upstream_response(b64decode(result["body"]), result["statusCode"])

        with patch.object(proxy, "DeadlineHTTPSConnection") as connection, patch.object(
            proxy.time, "monotonic", side_effect=lambda: clock[0]
        ), patch("urllib.request.OpenerDirector.open", autospec=True, side_effect=open_signed):
            connection.return_value.getresponse.side_effect = upstream
            result = collect.probe("historical", HISTORICAL_DAY, key=KEY)
        self.assertEqual(result, collect.Probe("historical", HISTORICAL_DAY, 21_970, UPDATE,
                                              "1796513687", "fixture-version", HISTORICAL_DAY))
        self.assertFalse(hasattr(result, "records"))
        connection.assert_called_once_with("api.data.gov.in", deadline=45)
        self.assertEqual(clock[0], 29)
