"""Offline tests for the deployed handler and the signed pipeline transport."""

import io
import json
import os
import socket
import unittest
from base64 import b64decode
from contextlib import redirect_stdout
from datetime import date, datetime, timedelta, timezone
from email.message import Message
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit

from infra.aws.capture_proxy import handler as proxy
from pipeline import collect
from pipeline.sigv4 import EMPTY_PAYLOAD_HASH, Credentials, sign_get

DAY = date(2026, 11, 29)
NOW = datetime(2026, 11, 29, 11, 30, 15, tzinfo=timezone.utc)
KEY = "fixture-datagov-key"
PROXY_URL = "https://fixture123.lambda-url.ap-south-1.on.aws/"
AWS_ENV = {
    "CAPTURE_PROXY_URL": PROXY_URL,
    "AWS_ACCESS_KEY_ID": "ASIAEXAMPLE",
    "AWS_SECRET_ACCESS_KEY": "synthetic-secret-for-request-fixture",
    "AWS_SESSION_TOKEN": "synthetic-session-token",
}
PARAMS = {"format": "json", "limit": "1000", "offset": "0",
          "filters[arrival_date.keyword]": "29/11/2026"}


def setUpModule():
    for name in ("socket", "create_connection", "getaddrinfo"):
        guard = patch.object(socket, name, side_effect=AssertionError("Network disabled in tests"))
        guard.start()
        unittest.addModuleCleanup(guard.stop)


def event(**changes):
    return {
        "version": "2.0",
        "requestContext": {"http": {"method": "GET"}},
        "rawPath": collect.RESOURCE_PATH,
        "rawQueryString": urlencode(PARAMS),
        "headers": {"X-DataGov-Key": KEY, "authorization": "fixture-aws-authorization"},
    } | changes


def upstream_response(body, status=200, headers=None, length=None):
    stream = io.BytesIO(body)
    stream.status = status
    stream.length = length
    stream.getheader = (headers or {}).get
    return stream


class HandlerTests(unittest.TestCase):
    def setUp(self):
        fake_connection = patch.object(proxy, "HTTPSConnection")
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
        return response, body

    def test_fixed_upstream_with_key_added_only_to_its_query(self):
        body = '{"records":[{"market":"मंडी"}]}'.encode("utf-8")
        self.connection.getresponse.return_value = upstream_response(body, length=len(body))
        response, returned = self.call(event())
        self.assertEqual((response["statusCode"], returned), (200, body))
        self.connection_type.assert_called_once_with("api.data.gov.in", timeout=20)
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
            query.replace("format=json", "format=csv"), query.replace("29%2F11", "31%2F11"),
            query.replace("arrival_date.keyword", "commodity.keyword"), query.replace("json", "%FF"),
        ):
            with self.subTest(query=rejected_query):
                response, body = self.call(event(rawQueryString=rejected_query))
                self.assertEqual((response["statusCode"], json.loads(body)["error"]), (400, "invalid_query"))
        self.connection_type.assert_not_called()

    def test_passes_upstream_status_and_retry_after_without_location_or_cookies(self):
        for status in (302, 429, 503):
            with self.subTest(status=status):
                self.connection.getresponse.return_value = upstream_response(
                    b"upstream reply", status,
                    {"Retry-After": "45", "Location": f"https://example.invalid/?api-key={KEY}",
                     "Set-Cookie": f"key={KEY}", "Content-Type": "text/plain"},
                )
                response, body = self.call(event())
                self.assertEqual((response["statusCode"], body), (status, b"upstream reply"))
                self.assertEqual(response["headers"],
                                 {"content-type": "text/plain", "cache-control": "no-store", "retry-after": "45"})
        self.assertEqual(self.connection.request.call_count, 3)

    def test_truncated_rate_limit_response_keeps_status_and_safe_retry_after(self):
        for retry_after, expected in (("90", "90"), (f"90 {KEY}", None), ("90\r\nX-Extra: value", None)):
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

    def test_rejects_echoed_key_and_suppresses_upstream_exception_text(self):
        self.connection.getresponse.return_value = upstream_response(KEY.encode("ascii"), 403)
        response, body = self.call(event())
        self.assertEqual((response["statusCode"], json.loads(body)["error"]),
                         (502, "credential_in_upstream_response"))
        self.connection.request.side_effect = TimeoutError(f"example upstream failure with {KEY}")
        response, body = self.call(event())
        self.assertEqual((response["statusCode"], json.loads(body)["error"]), (504, "upstream_timeout"))

    def test_bounded_response_checks_declared_and_streamed_size_and_truncation(self):
        for stream, reason in (
            (upstream_response(b"", length=proxy.MAX_BODY_BYTES + 1), "upstream_response_too_large"),
            (upstream_response(b"x" * (proxy.MAX_BODY_BYTES + 1)), "upstream_response_too_large"),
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
