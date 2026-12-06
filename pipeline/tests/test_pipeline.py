import gzip
from hashlib import sha256
import io
import math
import os
import socket
import tempfile
import unittest
from collections import Counter
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from email.message import Message
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from pipeline import archive, collect, publish
from pipeline.__main__ import main, run
from pipeline.codec import IST, ROOT, decode, digest, encode, read_json
from pipeline.collect import CaptureError, collect_pages, read_capture
from pipeline.coverage import Coverage
from pipeline.geography import estimated_road_km
from pipeline.screen import screen

FIXTURES = ROOT / "data/fixtures"
DAY = date(2026, 11, 29)
FETCHED = datetime(2026, 11, 29, 15, 30, 38, tzinfo=timezone.utc)
TEST_TMP = ROOT / "pipeline/.tmp"


def setUpModule():
    TEST_TMP.mkdir(exist_ok=True)
    # Every network path, including accidental DNS or direct socket use, fails offline.
    for attribute in ("socket", "create_connection", "getaddrinfo", "gethostbyname",
                      "gethostbyname_ex", "gethostbyaddr", "getnameinfo"):
        guard = patch.object(socket, attribute, side_effect=AssertionError("Network disabled in tests"))
        guard.start()
        unittest.addModuleCleanup(guard.stop)


def fixture(name):
    return FIXTURES / f"{name}.json"


@patch.dict(os.environ, clear=True)
class CollectionTests(unittest.TestCase):
    def page(self, offset=0, total=1, updated="2026-11-29T11:00:42Z", rows=None, **fields):
        if rows is None:
            rows = read_json(fixture("punjab-markets"))["records"][:1]
        return {"status": "ok", "offset": offset, "total": total, "count": len(rows),
                "updated_date": updated, "limit": "1000", "records": rows, **fields}

    def test_scripted_empty_partial_and_drift(self):
        for name, status, reason, expected, received in (
            ("empty-capture", "empty", "no_rows", 0, 0),
            ("empty-page", "partial", "empty_page", 2, 1),
            ("offset-drift", "partial", "offset_drift", 2, 1),
            ("partial-capture", "partial", "fixture_pages_exhausted", 2, 1),
        ):
            with self.subTest(name=name), self.assertRaisesRegex(CaptureError, reason) as error:
                read_capture(fixture(name), DAY)
            self.assertEqual((error.exception.status, error.exception.expected, error.exception.received),
                             (status, expected, received))
            self.assertEqual(error.exception.attempted_at, FETCHED)

    def test_rollover_restarts_and_discards_first_prefix(self):
        first, second, third = read_json(fixture("punjab-markets"))["records"][:3]
        for changed in ({"updated": "2026-11-29T13:00:00Z"}, {"total": 3}):
            with self.subTest(changed=changed):
                calls = []
                pages = iter((
                    self.page(total=2, rows=[first]),
                    self.page(1, **({"total": 2} | changed)),
                    self.page(total=2, rows=[second]),
                    self.page(1, 2, rows=[third]),
                ))

                def fetch(offset):
                    calls.append(offset)
                    return next(pages)

                capture = collect_pages(DAY, fetch, now=lambda: FETCHED)
                self.assertEqual(calls, [0, 1, 0, 1])
                self.assertEqual(capture.records, [second, third])

    def test_repeated_rollover_stays_partial(self):
        pages = iter([self.page(total=2), self.page(1, 3)] * 2)
        with self.assertRaisesRegex(CaptureError, "source_rollover") as error:
            collect_pages(DAY, lambda _: next(pages))
        self.assertEqual(error.exception.status, "partial")

    def test_daily_total_shrink_restarts_and_discards_first_prefix(self):
        first, second, third = read_json(fixture("punjab-markets"))["records"][:3]
        pages = iter((
            self.page(total=4, rows=[first, second]),
            self.page(offset=2, total=1, rows=[]),
            self.page(rows=[third]),
        ))
        calls = []

        def fetch(offset):
            calls.append(offset)
            return next(pages)

        capture = collect_pages(DAY, fetch, now=lambda: FETCHED)
        self.assertEqual(calls, [0, 2, 0])
        self.assertEqual((capture.records, capture.request_count), ([third], 3))

    def test_http_200_body_error_and_mismatched_count(self):
        for body, reason in (
            ({"status": "error", "message": '{"status":400}'}, "api_body_error"),
            (self.page() | {"count": 0}, "page_count_mismatch"),
            (self.page(total=2) | {"limit": "1"}, "page_cap_or_budget"),
            (self.page(total=2, updated=None), "missing_source_version"),
        ):
            with self.subTest(reason=reason), self.assertRaisesRegex(CaptureError, reason):
                collect_pages(DAY, lambda _: body)

    def test_wrong_arrival_date_restarts_then_fails(self):
        rows = read_json(fixture("punjab-markets"))["records"][:1]
        rows[0]["arrival_date"] = "28/11/2026"
        with self.assertRaisesRegex(CaptureError, "arrival_date_drift"):
            collect_pages(DAY, lambda _: self.page(rows=rows))

    @patch("pipeline.collect.time.sleep")
    @patch("pipeline.collect.time.monotonic", return_value=0)
    def test_429_retry_after_and_exact_query(self, _monotonic, sleep):
        key = "synthetic-key-for-retry"
        pages = collect.LivePages(key, DAY)
        headers = Message()
        headers["Retry-After"] = "45"
        response = io.BytesIO(encode(self.page()))
        response.status = 200
        throttled = HTTPError("https://example.invalid", 429, "Rate limit", headers, None)
        with patch.object(pages.opener, "open", side_effect=[throttled, response]) as request:
            capture = collect_pages(DAY, pages, now=lambda: FETCHED)
        query = parse_qs(urlsplit(request.call_args.args[0].full_url).query)
        self.assertEqual(query, {
            "api-key": [key], "format": ["json"], "limit": ["1000"], "offset": ["0"],
            "filters[arrival_date.keyword]": ["29/11/2026"],
        })
        self.assertEqual(capture.request_count, 2)
        self.assertEqual(sleep.call_args.args, (45,))

    @patch("pipeline.collect.time.sleep")
    def test_network_and_server_errors_retry(self, _sleep):
        pages = collect.LivePages("synthetic-key-for-server-test", DAY)
        response = io.BytesIO(encode(self.page()))
        response.status = 200
        unavailable = HTTPError("https://example.invalid", 503, "Unavailable", None, None)
        with patch.object(pages.opener, "open", side_effect=[TimeoutError(), unavailable, response]):
            capture = collect_pages(DAY, pages, now=lambda: FETCHED)
        self.assertEqual(capture.request_count, 3)

    @patch("pipeline.collect.time.sleep")
    @patch("pipeline.collect.time.monotonic", return_value=0)
    def test_408_and_truncated_body_retry_with_backoff(self, _monotonic, sleep):
        pages = collect.LivePages("synthetic-key", DAY)
        complete = encode(self.page())
        truncated = io.BytesIO(complete[:20])
        truncated.status = 200
        truncated.length = len(complete)
        response = io.BytesIO(complete)
        response.status = 200
        timeout = HTTPError("https://example.invalid", 408, "Request timed out", None, None)
        with patch.object(pages.opener, "open", side_effect=[timeout, truncated, response]) as request:
            capture = collect_pages(DAY, pages, now=lambda: FETCHED)
        self.assertEqual(capture.request_count, 3)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [0, 2, 4])
        self.assertEqual(len({call.args[0].full_url for call in request.call_args_list}), 1)

    @patch("pipeline.collect.time.sleep")
    @patch("pipeline.collect.time.monotonic", return_value=0)
    def test_retry_bounds(self, _monotonic, sleep):
        for code, retry_after, attempts, reason, delays in (
            (503, None, 4, "http_server_error", [0, 2, 4, 8]),
            (429, "121", 1, "rate_limited", [0]),
            (403, None, 1, "http_client_error", [0]),
        ):
            with self.subTest(code=code):
                pages = collect.LivePages("synthetic-key", DAY)
                sleep.reset_mock()
                headers = Message()
                if retry_after is not None:
                    headers["Retry-After"] = retry_after
                errors = [HTTPError("https://example.invalid", code, "fixture", headers, None)
                          for _ in range(attempts)]
                with patch.object(pages.opener, "open", side_effect=errors) as request:
                    with self.assertRaisesRegex(CaptureError, f"^{reason}$"):
                        collect_pages(DAY, pages)
                self.assertEqual(request.call_count, attempts)
                self.assertEqual([call.args[0] for call in sleep.call_args_list], delays)

    @patch("pipeline.collect.time.sleep")
    def test_credential_echo_is_rejected_without_exposing_key(self, _sleep):
        key = "synthetic-private-key"
        pages = collect.LivePages(key, DAY)
        response = io.BytesIO(encode(self.page(message=key)))
        response.status = 200
        with patch.object(pages.opener, "open", return_value=response):
            with self.assertRaisesRegex(CaptureError, "^credential_in_response$"):
                collect_pages(DAY, pages)

    def test_key_env_precedes_dotenv(self):
        with tempfile.TemporaryDirectory(dir=TEST_TMP) as directory:
            root = Path(directory)
            (root / ".env").write_text('export DATA_GOV_IN_API_KEY="fixture-local"\n')
            with patch.dict(os.environ, {}, clear=True):
                self.assertEqual(collect.load_key(root), "fixture-local")
            with patch.dict(os.environ, {"DATA_GOV_IN_API_KEY": "fixture-env"}, clear=True):
                self.assertEqual(collect.load_key(root), "fixture-env")
            with patch.dict(os.environ, {"DATA_GOV_IN_API_KEY": ""}, clear=True):
                with self.assertRaisesRegex(CaptureError, "^missing_or_invalid_api_key$"):
                    collect.load_key(root)


class CoverageAndScreeningTests(unittest.TestCase):
    def setUp(self):
        self.config = Coverage(ROOT)

    def test_exact_scope_and_owner_defaults(self):
        self.assertEqual((len(self.config.states), len(self.config.crops), len(self.config.pairs)), (3, 15, 45))
        self.assertEqual(self.config.pair("Punjab", "Raddish"), ("pb", "radish"))
        self.assertIsNone(self.config.pair("Punjab", "Radish"))
        self.assertEqual(self.config.defaults["loadQuintals"], 20)
        self.assertEqual(self.config.defaults["minimumAlertGainInrPerTrip"], 1000)

    def test_crop_report_requires_exact_identity_and_date_but_usable_quote_requires_more(self):
        row = read_json(fixture("punjab-markets"))["records"][0]
        result = screen([
            {**row, "grade": None, "modal_price": "0"},
            {**row, "commodity": "Wheat", "arrival_date": "28/11/2026"},
            {**row, "commodity": "Radish"},
        ], DAY, self.config)
        source = (row["state"], row["district"], row["market"])
        self.assertEqual(result.crop_reports, {(source, row["commodity"])})
        self.assertTrue(all(quote.commodity != row["commodity"] for quote in result.quotes))

    def test_coverage_change_and_dangling_reference(self):
        with tempfile.TemporaryDirectory(dir=TEST_TMP) as directory:
            root = Path(directory)
            config = read_json(ROOT / "config/coverage.json")
            geography = root / config["geographySource"]
            geography.parent.mkdir(parents=True)
            geography.write_bytes((ROOT / config["geographySource"]).read_bytes())
            for source in config["geographyRegistry"].values():
                destination = root / source
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes((ROOT / source).read_bytes())
            path = root / "config/coverage.json"
            next(row for row in config["states"] if row["id"] == "pb")["enabled"] = False
            path.write_bytes(encode(config))
            reduced = Coverage(root)
            self.assertEqual(len(reduced.pairs), 30)
            self.assertTrue(reduced.markets)
            self.assertTrue(all(source[0] != "Punjab" for source in reduced.markets))
            with patch("pipeline.__main__.ROOT", root):
                manifest = run(DAY, fixture("punjab-markets"), root / "archive", root / "site")
            release = root / "site" / manifest["basePath"]
            self.assertEqual(len(list((release / "quotes").rglob("*.json"))), 30)
            self.assertEqual(len(read_json(release / "health.json")["coverage"]), 30)
            self.assertEqual(len(read_json(release / "catalogue.json")["states"]), 2)
            config["crops"][0]["stateIds"] = ["nonexistent"]
            path.write_bytes(encode(config))
            with self.assertRaisesRegex(ValueError, "unknown state"):
                Coverage(root)

    def test_screening_counts_overlap_and_exact_decimal(self):
        raw = read_capture(fixture("screening-adversarial"), DAY).records
        cleaned = screen(raw, DAY, self.config)
        quality = cleaned.quality
        self.assertEqual((quality["raw"], quality["screened"], quality["excluded"]), (11, 3, 8))
        self.assertEqual((quality["exactDuplicates"], quality["quarantined"]), (2, 6))
        self.assertEqual((quality["conflictingKeys"], quality["rowsOnConflictingKeys"]), (1, 3))
        self.assertEqual(quality["excluded"], quality["exactDuplicates"] + quality["quarantined"])
        self.assertEqual(cleaned.quarantine[2]["reasons"],
                         ["negative_price", "impossible_range", "modal_below_100"])
        self.assertEqual(cleaned.quotes[0].prices[1], Decimal("123.123456789012345678901"))
        self.assertIn("potato", cleaned.review["unknownCropLabels"])
        self.assertIn(["Potato", "potato"], cleaned.review["cropSpellingCandidates"])

    def test_patti_precisions_are_never_converted(self):
        capture = read_capture(fixture("patti-low-prices"), DAY)
        result = screen(capture.records, DAY, self.config)
        self.assertEqual(len(capture.records), 9)
        self.assertFalse(result.quotes)
        self.assertEqual(result.quality["reasons"], {"modal_below_100": 9})
        self.assertEqual(sum(row["modal_price"] == Decimal("0.01") for row in capture.records), 4)

    def test_strict_calendar_dates_and_invalid_prices(self):
        sample = read_capture(fixture("punjab-markets"), DAY).records[0]
        rows = [dict(sample, arrival_date=value) for value in ("9/11/2026", "31/11/2026", "2026-11-29", "28/11/2026")]
        rows.extend([dict(sample, grade="X", modal_price=True), dict(sample, grade="X")])
        screened = screen(rows, DAY, self.config)
        self.assertEqual(screened.quality["reasons"], {
            "invalid_arrival_date": 3, "wrong_arrival_date": 1,
            "conflicting_business_key": 2, "invalid_price": 1,
        })
        self.assertEqual(datetime(2026, 11, 28, 18, 30, tzinfo=timezone.utc).astimezone(IST).date(), DAY)


class PublishTests(unittest.TestCase):
    INDORE = ("Madhya Pradesh", "Indore", "Indore APMC")

    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=TEST_TMP)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.archive = self.root / "archive"
        self.site = self.root / "site"
        self.stable = self.site / "data/v1"

    def publish(self, name="punjab-markets", target=DAY):
        return run(target, fixture(name), self.archive, self.site)

    def publish_dated_punjab(self, day):
        capture = read_json(fixture("punjab-markets"))
        capture["metadata"]["fetched_at"] = f"{day}T12:00:00Z"
        for row in capture["records"]:
            row["arrival_date"] = day.strftime("%d/%m/%Y")
        path = self.root / "dated-punjab.json"
        path.write_bytes(encode(capture))
        return run(day, path, self.archive, self.site)

    def write_coverage(self, config):
        for source in [config["geographySource"], *config["geographyRegistry"].values()]:
            destination = self.root / source
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes((ROOT / source).read_bytes())
        (self.root / "config/coverage.json").write_bytes(encode(config))

    def publish_indore(self, day, *crops, fetched_hour=12):
        rows = [
            {**dict(zip(("state", "district", "market"), self.INDORE)),
             "commodity": crop, "variety": crop, "grade": "FAQ",
             "arrival_date": day.strftime("%d/%m/%Y"),
             "min_price": "990", "modal_price": "1000", "max_price": "1010"}
            for crop in crops
        ]
        path = self.root / "indore.json"
        path.write_bytes(encode({
            "metadata": {"fetched_at": f"{day}T{fetched_hour:02d}:00:00Z", "total": len(rows)},
            "records": rows,
        }))
        return self.site / run(day, path, self.archive, self.site)["basePath"]

    def indore_market(self, release):
        return next(row for row in read_json(release / "markets/mp.json")["markets"]
                    if tuple(row["sourceTuple"]) == self.INDORE)

    def test_published_market_fees_distinguish_buyer_payable_from_unknown(self):
        release = self.site / self.publish()["basePath"]
        for state, percentage, as_of in (("mp", 0, "2023-10-06"), ("up", 0, "2020-11-27"), ("pb", None, None)):
            with self.subTest(state=state):
                markets = read_json(release / f"markets/{state}.json")["markets"]
                covered = [market for market in markets if market["channel"] == "wholesale"]
                self.assertTrue(covered)
                for market in covered:
                    self.assertEqual((market["feePct"], market["feeAsOf"]), (percentage, as_of))
                    self.assertIn("producer additional fee" if percentage is None else "payable by buyer",
                                  market["feeSource"].lower())
        unknown = Coverage(ROOT).market(("Madhya Pradesh", "Indore", "Unreviewed synthetic market"), "mp")
        self.assertIsNone(unknown["feePct"])

    def test_market_fee_override_takes_precedence_over_state(self):
        config = read_json(ROOT / "config/coverage.json")
        market = config["markets"][0]
        override = {"feePct": Decimal("0.5"), "feeSource": "Synthetic fixture", "feeAsOf": "2026-11-29"}
        market.update(override)
        self.write_coverage(config)
        with patch("pipeline.__main__.ROOT", self.root):
            release = self.site / self.publish()["basePath"]
        public = next(row for row in read_json(release / "markets/pb.json")["markets"]
                      if row["id"] == market["id"])
        self.assertEqual({field: public[field] for field in override}, override)

    def test_explicit_unknown_indore_fee_does_not_inherit_confirmed_state_zero(self):
        config = read_json(ROOT / "config/coverage.json")
        market = Coverage(ROOT).markets[self.INDORE]
        override = dict.fromkeys(("feePct", "feeSource", "feeAsOf"))
        config["markets"].append({field: market[field] for field in ("id", "sourceTuple", "names")} | override)
        self.write_coverage(config)
        with patch("pipeline.__main__.ROOT", self.root):
            release = self.site / self.publish()["basePath"]
        self.assertEqual({field: self.indore_market(release)[field] for field in override}, override)

    def indore_soybean_report(self, release):
        reports = read_json(release / publish.REPORT_SHARD)["reports"]
        return next(row for row in reports
                    if tuple(row["sourceTuple"]) == self.INDORE and row["sourceCrop"] == "Soyabean")

    def test_market_first_reporting_crop_on_day_two_gains_coverage(self):
        first = self.publish_indore(DAY, "Maize")
        self.assertEqual(self.indore_market(first)["cropIds"], ["maize"])
        day_two = DAY + timedelta(days=1)
        second = self.publish_indore(day_two, "Soyabean", "Soybean")
        market = self.indore_market(second)
        self.assertEqual(market["cropIds"], ["maize", "soybean"])
        self.assertEqual(self.indore_soybean_report(second), {
            "sourceTuple": list(self.INDORE), "sourceCrop": "Soyabean",
            "firstSeen": str(day_two), "lastSeen": str(day_two),
        })
        districts = read_json(second / "catalogue.json")["districts"]
        neighbours = {district["id"] for district in districts if
                      market["displayDistrictId"] in {district["id"], *district["neighbourIds"]}}
        self.assertIn("mp-ujjain", neighbours)
        for path in (second / "routes").glob("*.json"):
            rows = read_json(path)["routes"]
            self.assertEqual(sum(row["marketId"] == market["id"] for row in rows), int(path.stem in neighbours))

        afternoon = self.publish_indore(day_two, "Maize", fetched_hour=15)
        self.assertEqual(read_json(afternoon / "quotes/mp/soybean.json")["quotes"], [])
        self.assertIn("soybean", self.indore_market(afternoon)["cropIds"])
        self.assertEqual(self.indore_soybean_report(afternoon), self.indore_soybean_report(second))

    def test_crop_expires_after_30_days_and_renewal_keeps_first_seen(self):
        first = self.publish_indore(DAY, "Soyabean")
        self.archive = self.root / "fresh-archive"
        last_active = self.publish_indore(DAY + timedelta(days=29), "Maize")
        self.assertIn("soybean", self.indore_market(last_active)["cropIds"])
        self.assertEqual(read_json(last_active / "quotes/mp/soybean.json")["quotes"], [])
        expired = self.publish_indore(DAY + timedelta(days=30), "Maize")
        self.assertNotIn("soybean", self.indore_market(expired)["cropIds"])
        self.assertEqual(self.indore_soybean_report(expired), self.indore_soybean_report(first))
        new_report_day = DAY + timedelta(days=31)
        renewed = self.publish_indore(new_report_day, "Soyabean")
        self.assertIn("soybean", self.indore_market(renewed)["cropIds"])
        self.assertEqual(self.indore_soybean_report(renewed), {
            **self.indore_soybean_report(first), "lastSeen": str(new_report_day),
        })

    def test_expired_corrupt_receipt_cannot_block_publication(self):
        self.publish()
        receipt, = (self.archive / str(DAY) / "captures").glob("*.json")
        receipt.write_text("{")

        day = DAY + timedelta(days=30)
        release = self.publish_dated_punjab(day)
        self.assertEqual(read_json(self.stable / "latest.json"), release)
        health = read_json(self.stable / "health.json")
        self.assertEqual((health["status"], health["lastComplete"]["arrivalDate"]), ("ok", str(day)))
        reports = read_json(self.site / release["basePath"] / publish.REPORT_SHARD)["reports"]
        self.assertIn({"sourceTuple": ["Punjab", "Hoshiarpur", "Tanda Urmur APMC"],
                       "sourceCrop": "Raddish", "firstSeen": str(DAY), "lastSeen": str(day)}, reports)

    def test_retiring_crop_or_state_removes_its_public_reports(self):
        for config_key, entity_id in (("crops", "radish"), ("states", "pb")):
            with self.subTest(retired=entity_id):
                self.archive = self.root / entity_id / "archive"
                self.site = self.root / entity_id / "site"
                self.publish()
                config = read_json(ROOT / "config/coverage.json")
                next(row for row in config[config_key] if row["id"] == entity_id)["enabled"] = False
                self.write_coverage(config)
                with patch("pipeline.__main__.ROOT", self.root):
                    manifest = self.publish_dated_punjab(DAY + timedelta(days=1))
                release = self.site / manifest["basePath"]
                catalogue = read_json(release / "catalogue.json")
                self.assertNotIn(entity_id, {row["id"] for row in catalogue[config_key]})
                self.assertFalse((release / "quotes/pb/radish.json").exists())
                reports = read_json(release / publish.REPORT_SHARD)["reports"]
                self.assertEqual({row["sourceCrop"] for row in reports},
                                 {"Potato"} if entity_id == "radish" else set())

    def test_excluding_both_hoshiarpur_radish_markets_retains_quotes(self):
        config = read_json(ROOT / "config/coverage.json")
        market_ids = {"pb-tanda-urmur", "pb-kalanaur"}
        config["marketCropOverrides"] = {market_id: {"exclude": ["radish"]} for market_id in market_ids}
        self.write_coverage(config)
        with patch("pipeline.__main__.ROOT", self.root):
            manifest = self.publish()
        release = self.site / manifest["basePath"]
        markets = read_json(release / "markets/pb.json")["markets"]
        districts = read_json(release / "catalogue.json")["districts"]
        origin = next(row for row in districts if row["id"] == "pb-hoshiarpur")
        local = {origin["id"], *origin["neighbourIds"]}
        self.assertFalse([row for row in markets if row["displayDistrictId"] in local
                          and row["channel"] == "wholesale" and "radish" in row["cropIds"]])
        quotes = read_json(release / "quotes/pb/radish.json")["quotes"]
        self.assertEqual({row["marketId"] for row in quotes if row["grade"] == "Grade A"}, market_ids)

    def test_config_crop_pin_and_exclude_override_reports(self):
        market_id = Coverage(ROOT).markets[self.INDORE]["id"]
        config = read_json(ROOT / "config/coverage.json")
        config["marketCropOverrides"] = {
            market_id: {"pin": ["wheat", "soybean"], "exclude": ["soybean"]},
        }
        self.write_coverage(config)
        with patch("pipeline.__main__.ROOT", self.root):
            release = self.publish_indore(DAY, "Soyabean")
        self.assertEqual(self.indore_market(release)["cropIds"], ["wheat"])
        self.assertEqual(self.indore_soybean_report(release)["lastSeen"], str(DAY))
        self.assertEqual(len(read_json(release / "quotes/mp/soybean.json")["quotes"]), 1)
        self.assertEqual(read_json(release / "quotes/mp/wheat.json")["quotes"], [])

    def test_carry_forward_restores_exact_observations_and_expires_after_seven_days(self):
        self.publish_indore(DAY, "Soyabean", "Maize")
        # Simulate a fresh runner with only the published bundle and the next capture.
        self.archive = self.root / "restored-without-raw"
        second = self.publish_indore(DAY + timedelta(days=1), "Soyabean")
        fresh = read_json(second / "quotes/mp/soybean.json")["quotes"]
        self.assertEqual(len(fresh), 1)
        self.assertNotIn("carriedForward", fresh[0])
        third = self.publish_indore(DAY + timedelta(days=7), "Wheat")
        old_soybean, = read_json(third / "quotes/mp/soybean.json")["carriedQuotes"]
        old_maize, = read_json(third / "quotes/mp/maize.json")["carriedQuotes"]
        self.assertEqual(old_soybean, {**fresh[0], "carriedForward": True, "arrivalDate": "2026-11-30",
                                       "fetchedAt": "2026-11-30T12:00:00Z"})
        self.assertEqual(old_maize["arrivalDate"], str(DAY))
        self.assertIs(old_maize["carriedForward"], True)
        history = read_json(third / f"history/mp/soybean/{fresh[0]['marketId']}.json")["series"][0]["days"]
        self.assertEqual(history[-1]["modal"], None)
        self.assertEqual(history[-7]["modal"], 1000)
        self.assertNotIn(str(DAY), read_json(third / "health.json")["missingDates"])

        expired = self.publish_indore(DAY + timedelta(days=8), "Wheat")
        expired_maize = read_json(expired / "quotes/mp/maize.json")
        self.assertEqual(expired_maize["quotes"], [])
        self.assertFalse(expired_maize.get("carriedQuotes"))
        local = read_json(expired / "comparison/mp-ujjain/quotes/maize.json")
        self.assertEqual(local["lastQuoteDate"], str(DAY))
        self.assertNotIn("maize", local["availableCropIds"])
        self.assertIn("soybean", local["availableCropIds"])

        self.archive = self.root / "restored-after-history-window"
        older = self.publish_indore(DAY + timedelta(days=31), "Wheat")
        self.assertEqual(read_json(older / "comparison/mp-ujjain/quotes/maize.json")["lastQuoteDate"], str(DAY))

    def test_fresh_prices_win_only_for_their_exact_market_crop_variety_and_grade(self):
        capture = read_json(fixture("punjab-markets"))
        tanda, kalanaur = capture["records"][2:]
        capture["records"] += [{**tanda, "grade": "Grade B"}, {**tanda, "variety": "Other"},
                               {**tanda, "commodity": "Carrot"}]
        capture["metadata"]["total"] = len(capture["records"])
        path = self.root / "lots.json"
        path.write_bytes(encode(capture))
        run(DAY, path, self.archive, self.site)
        tomorrow = DAY + timedelta(days=1)
        updated = {**tanda, "arrival_date": tomorrow.strftime("%d/%m/%Y"), "modal_price": 1300}
        path.write_bytes(encode({"metadata": {"fetched_at": f"{tomorrow}T02:00:00Z", "total": 1},
                                 "records": [updated]}))
        release = self.site / run(tomorrow, path, self.archive, self.site)["basePath"]
        shard = read_json(release / "quotes/pb/radish.json")
        quotes = [*shard["quotes"], *shard["carriedQuotes"]]
        actual = {(q["marketId"], q["variety"], q["grade"]): (q["modal"], q.get("carriedForward")) for q in quotes}
        self.assertEqual(actual, {
            ("pb-tanda-urmur", "Raddish", "Grade A"): (1300, None),
            ("pb-tanda-urmur", "Raddish", "Grade B"): (1200, True),
            ("pb-tanda-urmur", "Other", "Grade A"): (1200, True),
            ("pb-kalanaur", "Raddish", "Grade A"): (kalanaur["modal_price"], True),
        })
        carrot, = read_json(release / "quotes/pb/carrot.json")["carriedQuotes"]
        self.assertIs(carrot["carriedForward"], True)
        health = read_json(release / "health.json")
        radish_health = next(row for row in health["coverage"] if row["cropId"] == "radish" and row["stateId"] == "pb")
        self.assertEqual(radish_health["markets"], 1)

    def test_legacy_v1_quote_shape_only_exposes_current_hoshiarpur_prices(self):
        older = date(2026, 11, 30)
        self.publish_dated_punjab(older)
        current = date(2026, 12, 2)
        tanda = read_json(fixture("punjab-markets"))["records"][2]
        replay = self.root / "december-2.json"
        replay.write_bytes(encode({
            "metadata": {"fetched_at": f"{current}T02:00:00Z", "total": 1},
            "records": [{**tanda, "arrival_date": "02/12/2026"}],
        }))
        manifest = run(current, replay, self.archive, self.site)
        release = self.site / manifest["basePath"]
        for path in ("quotes/pb/radish.json", "comparison/pb-hoshiarpur/quotes/radish.json"):
            with self.subTest(path=path):
                shard = read_json(release / path)
                # The previous shell reads these v1 fields and labels every legacy row with the manifest date.
                self.assertEqual((shard["schemaVersion"], shard["releaseId"], shard["arrivalDate"]),
                                 (1, manifest["releaseId"], str(current)))
                quote, = shard["quotes"]
                self.assertEqual(quote, {
                    "marketId": "pb-tanda-urmur", "variety": tanda["variety"], "grade": tanda["grade"],
                    "min": tanda["min_price"], "modal": tanda["modal_price"], "max": tanda["max_price"], "flags": [],
                })
                carried, = shard["carriedQuotes"]
                self.assertEqual((carried["marketId"], carried["arrivalDate"], carried["carriedForward"]),
                                 ("pb-kalanaur", str(older), True))

    def test_thinner_same_day_attempt_keeps_the_richer_pointer_and_records_attempt(self):
        first = self.publish_indore(DAY, "Soyabean", "Maize", fetched_hour=1)
        second = self.publish_indore(DAY, "Maize", fetched_hour=2)
        self.assertEqual(second, first)
        health = read_json(self.stable / "health.json")
        self.assertEqual((health["status"], health["reason"], health["receivedRows"]),
                         ("ok", "same_day_thinner_capture", 1))
        self.assertEqual(health["quality"]["raw"], 2)
        self.assertEqual(health["lastComplete"]["fetchedAt"], f"{DAY}T01:00:00Z")
        self.assertEqual(len(read_json(first / "quotes/mp/soybean.json")["quotes"]), 1)
        self.archive = self.root / "restored-without-raw"
        self.assertEqual(self.publish_indore(DAY, "Maize", fetched_hour=3), first)
        self.assertEqual(read_json(self.stable / "health.json")["attemptedAt"], f"{DAY}T03:00:00Z")
        recovered = self.publish_indore(DAY, "Soyabean", "Maize", "Wheat", fetched_hour=4)
        self.assertNotEqual(recovered, first)
        self.assertIsNone(read_json(self.stable / "health.json")["reason"])

    def test_retired_radish_is_removed_from_restored_observations_and_older_last_quotes(self):
        original = self.archive
        self.publish()
        self.archive = self.root / "bundle-only"
        recent_day = DAY + timedelta(days=30)
        recent = self.site / self.publish_dated_punjab(recent_day)["basePath"]
        observations = read_json(recent / "quote-observations.json")
        self.assertTrue(any(row[1] == "Raddish" for row in observations["olderLastQuotes"]))
        self.assertTrue(any(row[1] == "Raddish" for row in observations["days"][str(recent_day)]["quotes"]))

        config = read_json(ROOT / "config/coverage.json")
        next(crop for crop in config["crops"] if crop["id"] == "radish")["enabled"] = False
        self.write_coverage(config)
        self.archive = self.root / "bundle-only-retirement"
        with patch("pipeline.__main__.ROOT", self.root):
            release = self.publish_indore(recent_day + timedelta(days=1), "Wheat")
        self.assertNotIn("radish", {row["id"] for row in read_json(release / "catalogue.json")["crops"]})
        self.assertFalse((release / "quotes/pb/radish.json").exists())
        published = read_json(release / "quote-observations.json")
        self.assertTrue(published["olderLastQuotes"])
        self.assertTrue(published["days"][str(recent_day)]["quotes"])
        self.assertTrue(all(row[1] != "Raddish" for row in published["olderLastQuotes"]))
        self.assertTrue(all(row[1] != "Raddish" for day in published["days"].values() for row in day["quotes"]))
        for path in (next(original.rglob("*.json.gz")), next((self.root / "bundle-only").rglob("*.json.gz"))):
            rows = decode(gzip.decompress(path.read_bytes()))
            self.assertIn("Raddish", {row["commodity"] for row in rows})

    def test_restored_thin_capture_can_recover_an_earlier_fuller_same_day_receipt(self):
        thin = self.publish_indore(DAY, "Maize", fetched_hour=2)
        self.archive = self.root / "restored-without-raw"
        fuller = self.publish_indore(DAY, "Soyabean", "Maize", fetched_hour=1)
        self.assertNotEqual(fuller, thin)
        health = read_json(self.stable / "health.json")
        self.assertEqual((health["receivedRows"], health["quality"]["raw"]), (1, 2))
        self.assertEqual(health["reason"], "same_day_thinner_capture")
        self.assertEqual(health["lastComplete"]["fetchedAt"], f"{DAY}T01:00:00Z")
        self.assertEqual(len(read_json(fuller / "quotes/mp/soybean.json")["quotes"]), 1)

    def test_defaults_select_a_rankable_local_crop_when_the_configured_crop_is_empty(self):
        release = self.publish_indore(DAY, "Maize")
        defaults = read_json(release / "catalogue.json")["defaults"]
        self.assertEqual((defaults["districtId"], defaults["cropId"], defaults["rankableMandis"]),
                         ("mp-ujjain", "maize", 1))
        empty = read_json(release / "comparison/mp-ujjain/quotes/soybean.json")
        self.assertEqual(empty["quotes"], [])
        self.assertEqual(empty["availableCropIds"], ["maize"])
        self.assertIsNone(empty["lastQuoteDate"])

    def test_monday_golden_recovers_ujjain_soybean_comparison(self):
        snapshots = ROOT / "data/snapshots"
        monday = date(2026, 11, 30)
        run(DAY, snapshots / f"{DAY}.json", self.archive, self.site, seed=True)
        manifest = run(monday, snapshots / f"{monday}.json", self.archive, self.site)
        after = self.site / manifest["basePath"]
        fixture_site = ROOT / "web/fixtures/published-2026-11-30"
        before = fixture_site / read_json(fixture_site / "data/v1/latest.json")["basePath"]

        def ujjain_soybean(release, include_carry=False):
            markets = {m["id"]: m for m in read_json(release / "markets/mp.json")["markets"]}
            distances = {r["marketId"]: r["oneWayKm"]
                         for r in read_json(release / "routes/mp-ujjain.json")["routes"]}
            candidates = {}
            covered = set()
            shard = read_json(release / "quotes/mp/soybean.json")
            quotes = [*shard["quotes"], *(shard.get("carriedQuotes", []) if include_carry else [])]
            for quote in quotes:
                market_id = quote["marketId"]
                market = markets[market_id]
                distance = distances.get(market_id)
                if ((quote["variety"], quote["grade"]) == ("Soyabeen", "FAQ")
                        and market["channel"] == "wholesale" and distance is not None):
                    name = market["sourceTuple"][2]
                    candidates[name] = (distance, quote["modal"])
                    if "soybean" in market["cropIds"]:
                        covered.add(name)
            return candidates, covered

        before_candidates, before_covered = ujjain_soybean(before)
        after_candidates, after_covered = ujjain_soybean(after)
        self.assertEqual(after_candidates, before_candidates)
        self.assertEqual((len(before_covered), len(after_covered)), (6, 13))
        self.assertEqual(len(ujjain_soybean(after, include_carry=True)[1]), 14)
        self.assertTrue({"Indore APMC", "Badnawar APMC", "Manawar APMC", "Gandhwani APMC"}
                        <= after_covered - before_covered)

    def test_sunday_golden_reproduces_understand(self):
        manifest = run(DAY, ROOT / "data/snapshots/2026-11-29.json", self.archive, self.site)
        inventory = {p.relative_to(self.site).as_posix(): sha256(p.read_bytes()).hexdigest()
                     for p in self.site.rglob("*") if p.is_file()}
        self.assertEqual(len(inventory), 2558)
        self.assertEqual(digest(inventory), "879376c4fc203f302c81dccaaa46b8b27048991501e34351ab0c9e34e0ab166d")
        health = read_json(self.stable / "health.json")
        self.assertEqual((health["quality"]["raw"], health["quality"]["screened"]), (7995, 7967))
        self.assertEqual(health["quality"]["reasons"], {"modal_below_100": 28})
        self.assertEqual(sum(row["matchedQuotes"] for row in health["coverage"]), 415)
        self.assertEqual(sum(row["groups"] for row in health["coverage"]), 53)
        self.assertEqual([
            sum(row["positiveLocalPairs"] for row in health["coverage"] if row["stateId"] == state)
            for state in ("mp", "up", "pb")
        ], [450, 197, 3])
        self.assertIsNone(manifest["sourceUpdatedAt"])  # The exploratory archive omitted this envelope field.
        release = self.site / manifest["basePath"]
        catalogue = read_json(self.site / manifest["cataloguePath"])
        self.assertEqual(catalogue["releaseId"], manifest["releaseId"])
        self.assertEqual(read_json(release / "manifest.json"), manifest)
        self.assertTrue(all(read_json(path)["releaseId"] == manifest["releaseId"]
                            for path in release.rglob("*.json")))
        raw = self.archive / DAY.isoformat() / f"{manifest['captureSha256']}.json.gz"
        rows = read_json(ROOT / "data/snapshots/2026-11-29.json")["records"]
        self.assertEqual(decode(gzip.decompress(raw.read_bytes())), rows)
        self.check_sunday_geography(release, catalogue, rows)

    def check_sunday_geography(self, release, catalogue, rows):
        self.assertEqual(catalogue["geographyAttribution"], {
            "text": "© OpenStreetMap contributors",
            "url": "https://www.openstreetmap.org/copyright",
            "licence": "ODbL 1.0",
        })
        districts = {row["id"]: row for row in catalogue["districts"]}
        self.assertEqual(Counter(row["stateId"] for row in districts.values()), {"mp": 50, "up": 66, "pb": 9})
        self.assertTrue(all(district["anchor"] is not None for district in districts.values()))
        markets = {}
        for state in catalogue["states"]:
            shard = read_json(release / "markets" / f"{state['id']}.json")
            crop_ids = {crop["sourceLabel"]: crop["id"] for crop in catalogue["crops"]
                        if state["id"] in crop["stateIds"]}
            observed = {}
            for row in rows:
                if row["state"] == state["sourceLabel"]:
                    serving = observed.setdefault((row["state"], row["district"], row["market"]), set())
                    if row["commodity"] in crop_ids:
                        serving.add(crop_ids[row["commodity"]])
            self.assertEqual({tuple(market["sourceTuple"]) for market in shard["markets"]}, set(observed))
            for market in shard["markets"]:
                self.assertEqual(market["cropIds"], sorted(observed[tuple(market["sourceTuple"])]))
                self.assertEqual(market["gate"] is not None, market["locationMethod"] == "osm_market")
                self.assertIsNone(market["verifiedOn"])
                if market["locationConfidence"] == "needs_review":
                    self.assertEqual(market["locationMethod"], "district_fallback")
                markets[market["id"]] = market
        self.assertTrue(any(market["gate"] is not None for market in markets.values()))
        self.assertFalse(read_json(release / "rules.json")["validatedRoutes"])
        self.assertEqual({path.stem for path in (release / "routes").glob("*.json")}, set(districts))
        route_methods = Counter()
        for district_id, district in districts.items():
            shard = read_json(release / "routes" / f"{district_id}.json")
            self.assertEqual(shard["districtId"], district_id)
            self.assertEqual(shard["anchor"], district["anchor"])
            neighbours = {district_id, *district["neighbourIds"]}
            local = {key for key, market in markets.items() if market["displayDistrictId"] in neighbours}
            self.assertCountEqual([route["marketId"] for route in shard["routes"]], local)
            for route in shard["routes"]:
                route_methods[route["method"]] += 1
                self.assertEqual(route["destinationMethod"], markets[route["marketId"]]["locationMethod"])
                if route["method"] == "unknown":
                    self.assertEqual(route["destinationMethod"], "district_fallback")
                    self.assertIsNone(route["oneWayKm"])
                    self.assertIsNone(route["asOf"])
                    self.assertEqual(route["reason"], "district_fallback_too_close_to_origin")
                    continue
                self.assertEqual(route["method"], "estimated")
                self.assertIsInstance(route["oneWayKm"], int)
                self.assertGreaterEqual(route["oneWayKm"], 0)
                if route["destinationMethod"] == "district_fallback":
                    self.assertGreater(route["oneWayKm"], 0)
                self.assertTrue(date.fromisoformat(route["asOf"]))
                self.assertTrue(route["source"])
        self.assertEqual(route_methods, {"estimated": 1157, "unknown": 139})
        kukshi = next(market for market in markets.values() if market["sourceTuple"] ==
                      ["Madhya Pradesh", "Dhar", "Kukshi APMC"])
        self.assertEqual(kukshi["locationConfidence"], "needs_review")
        dhar_routes = read_json(release / "routes/mp-dhar.json")["routes"]
        self.assertIn({
            "marketId": kukshi["id"], "destinationMethod": "district_fallback", "method": "unknown",
            "oneWayKm": None, "asOf": None, "reason": "district_fallback_too_close_to_origin",
        }, dhar_routes)
        default_district_id = catalogue["defaults"]["districtId"]
        default_crop_id = catalogue["defaults"]["cropId"]
        self.assertEqual((default_district_id, default_crop_id), ("mp-ujjain", "soybean"))
        state_id = districts[default_district_id]["stateId"]
        routes = read_json(release / "routes" / f"{default_district_id}.json")["routes"]
        quotes = read_json(release / "quotes" / state_id / f"{default_crop_id}.json")["quotes"]
        local = {route["marketId"]: route for route in routes if route["oneWayKm"] is not None}
        groups = Counter()
        for quote in quotes:
            market = markets[quote["marketId"]]
            if quote["marketId"] in local and market["channel"] == "wholesale":
                self.assertIn(default_crop_id, market["cropIds"])
                self.assertGreater(local[quote["marketId"]]["oneWayKm"], 0)
                groups[quote["variety"], quote["grade"]] += 1
        self.assertEqual(groups["Soyabeen", "FAQ"], 6)
        self.assertEqual(max(groups.values()), 6)

    def test_ahmedgarh_keeps_raw_identity_and_corrected_display_district(self):
        manifest = self.publish()
        release = self.site / manifest["basePath"]
        market = next(m for m in read_json(release / "markets/pb.json")["markets"] if m["id"] == "pb-ahmedgarh")
        self.assertEqual(market["sourceTuple"], ["Punjab", "Sangrur", "Ahmedgarh APMC"])
        self.assertEqual(market["displayDistrictId"], "pb-malerkotla")
        self.assertIsNone(market["verifiedOn"])
        potato = read_json(release / "quotes/pb/potato.json")["quotes"]
        self.assertCountEqual([q["grade"] for q in potato], ["Medium", "FAQ"])
        health = read_json(self.stable / "health.json")
        stats = next(row for row in health["coverage"] if (row["stateId"], row["cropId"]) == ("pb", "potato"))
        self.assertEqual((stats["groups"], stats["matchedQuotes"], stats["positiveLocalPairs"]), (0, 0, 0))
        radish = read_json(release / "quotes/pb/radish.json")["quotes"]
        self.assertEqual({q["marketId"]: q["modal"] for q in radish}, {"pb-kalanaur": 1700, "pb-tanda-urmur": 1200})
        self.assertEqual(read_json(release / "quotes/mp/radish.json")["quotes"], [])

    def test_surveyed_ahmedgarh_gate_wins_over_generated_town_point(self):
        config = read_json(ROOT / "config/coverage.json")
        self.root.joinpath("config").mkdir()
        gate = [Decimal("75.77"), Decimal("30.48")]
        verified_on = "2026-11-28"
        configured = next(row for row in config["markets"] if row["id"] == "pb-ahmedgarh")
        configured.update(gate=gate, verifiedOn=verified_on)
        sources = [config["geographySource"], *config["geographyRegistry"].values()]
        for source in sources:
            path = self.root / source
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes((ROOT / source).read_bytes())
        (self.root / "config/coverage.json").write_bytes(encode(config))
        registry = read_json(self.root / config["geographyRegistry"]["markets"])
        town = next(row for row in registry["markets"] if row["id"] == "pb-ahmedgarh")
        self.assertEqual(town["method"], "osm_town")

        with patch("pipeline.__main__.ROOT", self.root):
            manifest = self.publish()
        release = self.site / manifest["basePath"]
        market = next(m for m in read_json(release / "markets/pb.json")["markets"] if m["id"] == "pb-ahmedgarh")
        self.assertEqual((market["gate"], market["verifiedOn"]), (gate, verified_on))
        self.assertEqual((market["locationMethod"], market["locationAsOf"]), ("field_verified", verified_on))
        shard = read_json(release / "routes/pb-malerkotla.json")
        route = next(r for r in shard["routes"] if r["marketId"] == "pb-ahmedgarh")
        self.assertEqual(route["destinationMethod"], "field_verified")
        self.assertEqual(route["method"], "estimated")
        self.assertEqual(route["oneWayKm"], estimated_road_km(shard["anchor"], gate))
        self.assertNotEqual(route["oneWayKm"], estimated_road_km(shard["anchor"], town["routePoint"]))

    def test_empty_first_run_has_health_only(self):
        with self.assertRaises(CaptureError):
            self.publish("empty-capture")
        health = read_json(self.stable / "health.json")
        self.assertEqual(health["status"], "empty")
        self.assertIsNone(health["lastComplete"])
        self.assertFalse((self.stable / "latest.json").exists())
        self.assertFalse(list(self.archive.rglob("*.json.gz")))

    def test_partial_capture_keeps_last_good_pointer_and_quality(self):
        complete = self.publish()
        latest = (self.stable / "latest.json").read_bytes()
        for name in ("offset-drift", "partial-capture", "empty-page", "empty-capture"):
            with self.subTest(name=name), self.assertRaises(CaptureError):
                self.publish(name)
            health = read_json(self.stable / "health.json")
            self.assertEqual(health["lastComplete"]["releaseId"], complete["releaseId"])
            self.assertEqual(health["qualityReleaseId"], complete["releaseId"])
            self.assertEqual((self.stable / "latest.json").read_bytes(), latest)
            self.assertEqual(len(list(self.archive.rglob("*.json.gz"))), 1)

    def test_later_failed_day_is_a_gap_in_health(self):
        complete = self.publish()
        with self.assertRaises(CaptureError):
            self.publish("empty-capture", target=date(2026, 11, 30))
        health = read_json(self.stable / "health.json")
        self.assertEqual(health["missingDates"][-1], "2026-11-30")
        self.assertNotIn("2026-11-29", health["missingDates"])
        self.assertEqual(health["lastComplete"]["releaseId"], complete["releaseId"])

    def test_historical_replay_preserves_newer_empty_attempt_and_gap(self):
        self.publish()
        pointer = (self.stable / "latest.json").read_bytes()
        with self.assertRaisesRegex(CaptureError, "no_rows"):
            self.publish("empty-capture", target=date(2026, 11, 30))
        failed = read_json(self.stable / "health.json")
        self.assertEqual((failed["targetDate"], failed["status"]), ("2026-11-30", "empty"))
        self.assertIn("2026-11-30", failed["missingDates"])

        self.publish()

        self.assertEqual((self.stable / "latest.json").read_bytes(), pointer)
        self.assertEqual(read_json(self.stable / "health.json"), failed)

    def test_keyboard_interrupt_before_pointer_commit_preserves_public_health(self):
        previous = self.publish()
        pointer = (self.stable / "latest.json").read_bytes()
        prior_health = read_json(self.stable / "health.json")

        def interrupted(path, value):
            if path == self.stable / "latest.json":
                raise KeyboardInterrupt
            archive.write_json(path, value)

        with patch("pipeline.publish.write_json", side_effect=interrupted):
            with self.assertRaises(KeyboardInterrupt):
                self.publish("screening-adversarial")

        self.assertEqual((self.stable / "latest.json").read_bytes(), pointer)
        health = read_json(self.stable / "health.json")
        self.assertEqual(health["lastComplete"]["releaseId"], previous["releaseId"])
        self.assertEqual(health, prior_health)

    def test_keyboard_interrupt_after_pointer_commit_resolves_active_release_health(self):
        previous = self.publish()

        def interrupted(path, value):
            if path == self.stable / "health.json":
                raise KeyboardInterrupt
            archive.write_json(path, value)

        with patch("pipeline.publish.write_json", side_effect=interrupted):
            with self.assertRaises(KeyboardInterrupt):
                self.publish("screening-adversarial")

        manifest = read_json(self.stable / "latest.json")
        self.assertNotEqual(manifest["releaseId"], previous["releaseId"])
        self.assertEqual(read_json(self.stable / "health.json")["lastComplete"]["releaseId"],
                         previous["releaseId"])
        self.assertEqual(publish.read_health(self.site),
                         read_json(self.site / manifest["basePath"] / "health.json"))

    def test_health_write_failure_restores_previous_pointer(self):
        previous = self.publish()

        def interrupted(path, value):
            if path == self.stable / "health.json" and value["status"] == "ok":
                raise OSError("Synthetic health write failure")
            archive.write_json(path, value)

        with patch("pipeline.publish.write_json", side_effect=interrupted):
            with self.assertRaisesRegex(CaptureError, "archive_or_publish_failed"):
                self.publish("screening-adversarial")

        self.assertEqual(read_json(self.stable / "latest.json"), previous)
        health = publish.read_health(self.site)
        self.assertEqual((health["status"], health["lastComplete"]["releaseId"]),
                         ("failed", previous["releaseId"]))

    def test_historical_correction_refreshes_release_without_hiding_newer_failure(self):
        previous = self.publish()
        with self.assertRaisesRegex(CaptureError, "no_rows"):
            self.publish("empty-capture", target=date(2026, 11, 30))

        corrected = self.publish("screening-adversarial")

        self.assertNotEqual(corrected["releaseId"], previous["releaseId"])
        health = publish.read_health(self.site)
        self.assertEqual((health["targetDate"], health["status"]), ("2026-11-30", "empty"))
        self.assertEqual(health["missingDates"][-1], "2026-11-30")
        self.assertEqual(health["lastComplete"]["releaseId"], corrected["releaseId"])
        self.assertEqual(health["qualityReleaseId"], corrected["releaseId"])

    def test_signed_zero_minimum_round_trips_in_raw_archive(self):
        original = fixture("punjab-markets").read_bytes()
        path = self.root / "signed-zero.json"
        path.write_bytes(original.replace(b'"min_price": 400', b'"min_price": -0e0', 1))
        minimum = read_json(path)["records"][0]["min_price"]
        self.assertIsInstance(minimum, Decimal)
        self.assertTrue(minimum.is_zero() and minimum.is_signed())

        manifest = run(DAY, path, self.archive, self.site)

        raw = self.archive / DAY.isoformat() / f"{manifest['captureSha256']}.json.gz"
        archived = decode(gzip.decompress(raw.read_bytes()))[0]["min_price"]
        self.assertIsInstance(archived, Decimal)
        self.assertEqual(archived.as_tuple(), minimum.as_tuple())
        public = self.site / manifest["basePath"] / "quotes/pb/potato.json"
        quote = next(row for row in read_json(public)["quotes"] if row["marketId"] == "pb-ahmedgarh")
        self.assertEqual(quote["min"], 0)

    def test_cli_reports_regular_file_archive_as_failed_attempt(self):
        previous = self.publish()
        pointer = (self.stable / "latest.json").read_bytes()
        invalid_archive = self.root / "not-a-directory"
        invalid_archive.touch()
        argv = ["pipeline", "run", "--date", DAY.isoformat(), "--offline", str(fixture("punjab-markets")),
                "--archive-dir", str(invalid_archive), "--output-dir", str(self.site)]

        with patch("sys.argv", argv), patch("sys.stderr", new_callable=io.StringIO):
            self.assertEqual(main(), 1)

        self.assertEqual((self.stable / "latest.json").read_bytes(), pointer)
        health = read_json(self.stable / "health.json")
        self.assertEqual((health["status"], health["reason"]), ("failed", "archive_or_publish_failed"))
        self.assertEqual(health["lastComplete"]["releaseId"], previous["releaseId"])

    def test_archive_lock_failure_reports_failed_attempt(self):
        previous = self.publish()
        with patch("pipeline.__main__.fcntl.flock", side_effect=OSError):
            with self.assertRaisesRegex(CaptureError, "archive_or_publish_failed"):
                self.publish()

        self.assertEqual(read_json(self.stable / "latest.json"), previous)
        health = publish.read_health(self.site)
        self.assertEqual(health["status"], "failed")
        self.assertEqual(health["lastComplete"]["releaseId"], previous["releaseId"])

    def test_browser_number_overflow_is_quarantined_but_archived(self):
        capture = read_json(fixture("punjab-markets"))
        row = capture["records"][0]
        row["modal_price"] = row["max_price"] = "1e309"
        path = self.root / "overflow.json"
        path.write_bytes(encode(capture))

        manifest = run(DAY, path, self.archive, self.site)

        raw = self.archive / DAY.isoformat() / f"{manifest['captureSha256']}.json.gz"
        self.assertEqual(decode(gzip.decompress(raw.read_bytes()))[0], row)
        public = self.site / manifest["basePath"] / "quotes/pb/potato.json"
        quotes = read_json(public)["quotes"]
        self.assertTrue(all(math.isfinite(float(quote[field]))
                            for quote in quotes for field in ("min", "modal", "max")))
        self.assertFalse(any(quote["marketId"] == "pb-ahmedgarh" for quote in quotes))
        health = read_json(self.stable / "health.json")
        self.assertEqual(health["quality"]["reasons"], {"invalid_price": 1})

    def test_archive_and_public_prices_preserve_raw_representation(self):
        manifest = self.publish("screening-adversarial")
        raw = self.archive / DAY.isoformat() / f"{manifest['captureSha256']}.json.gz"
        public = self.site / manifest["basePath"] / "quotes/pb/potato.json"
        expected = "123.123456789012345678901"
        original = read_json(fixture("screening-adversarial"))["records"]
        self.assertEqual(decode(gzip.decompress(raw.read_bytes())), original)
        self.assertEqual(original[0]["modal_price"], expected)
        quotes = read_json(public)["quotes"]
        precise = next(row for row in quotes if row["variety"] == "Test lot")
        self.assertEqual(precise["modal"], Decimal(expected))
        self.assertIn(f'"modal":{expected}', public.read_text())

    def test_interrupted_pointer_keeps_prior_bundle_and_reports_failure(self):
        previous = self.publish()
        pointer = (self.stable / "latest.json").read_bytes()

        def interrupted(path, value):
            if path.name == "latest.json":
                raise OSError("Synthetic pointer write failure")
            archive.write_json(path, value)

        with patch("pipeline.publish.write_json", side_effect=interrupted):
            with self.assertRaisesRegex(CaptureError, "archive_or_publish_failed"):
                self.publish("screening-adversarial")
        self.assertEqual((self.stable / "latest.json").read_bytes(), pointer)
        self.assertEqual(read_json(self.site / previous["cataloguePath"])["releaseId"], previous["releaseId"])
        health = read_json(self.stable / "health.json")
        self.assertEqual((health["status"], health["lastComplete"]["releaseId"]), ("failed", previous["releaseId"]))

    def test_correction_replaces_one_date_and_older_replay_cannot_revert_it(self):
        previous = self.publish()
        day_30 = date(2026, 11, 30)
        original = read_json(fixture("punjab-markets"))
        next_day = deepcopy(original)
        next_day["metadata"]["fetched_at"] = "2026-11-30T02:00:00Z"
        for row in next_day["records"]:
            row["arrival_date"] = "30/11/2026"
        path = self.root / "next.json"
        path.write_bytes(encode(next_day))
        run(day_30, path, self.archive, self.site)
        corrected = deepcopy(original)
        corrected["metadata"]["fetched_at"] = "2026-11-29T16:00:00Z"
        radish = next(row for row in corrected["records"] if row["market"] == "Tanda Urmur APMC")
        radish["modal_price"] = 1300
        path = self.root / "corrected.json"
        path.write_bytes(encode(corrected))
        release = run(DAY, path, self.archive, self.site)
        self.assertEqual(release["arrivalDate"], "2026-11-30")
        history = read_json(self.site / release["basePath"] / "history/pb/radish/pb-tanda-urmur.json")
        days = history["series"][0]["days"]
        self.assertEqual(len(days), 30)
        self.assertEqual([row["modal"] for row in days[:-2]], [None] * 28)
        self.assertEqual([(row["date"], row["modal"]) for row in days[-2:]],
                         [("2026-11-29", 1300), ("2026-11-30", 1200)])
        self.assertEqual(self.publish()["releaseId"], release["releaseId"])
        self.assertTrue((self.site / previous["basePath"]).is_dir())
        self.assertEqual(len(list((self.archive / DAY.isoformat()).glob("*.json.gz"))), 2)

    def test_two_independent_runs_produce_identical_bytes(self):
        trees = []
        for work in (self.root / "one", self.root / "two"):
            run(DAY, fixture("punjab-markets"), work / "archive", work / "site")
            trees.append({path.relative_to(work): path.read_bytes() for path in work.rglob("*") if path.is_file()})
        self.assertEqual(trees[0], trees[1])
        good = self.publish()
        self.assertEqual(self.publish(), good)
        self.assertEqual(len(list(self.archive.rglob("*.json.gz"))), 1)
        for _ in range(2):
            with self.assertRaises(CaptureError):
                self.publish("partial-capture")
            health = (self.stable / "health.json").read_bytes()
            if _ == 0:
                first_failure = health
            else:
                self.assertEqual(health, first_failure)

    def test_cli_offline(self):
        argv = ["pipeline", "run", "--date", DAY.isoformat(), "--offline", str(fixture("punjab-markets")),
                "--archive-dir", str(self.archive), "--output-dir", str(self.site)]
        with patch("sys.argv", argv), patch("sys.stdout", new_callable=io.StringIO) as output:
            self.assertEqual(main(), 0)
        self.assertIn(read_json(self.stable / "latest.json")["releaseId"], output.getvalue())
