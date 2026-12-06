import gzip
import unittest
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pipeline.archive import Archive, Receipt, read_raw, write_json
from pipeline.codec import ROOT, digest, encode, parse_timestamp, read_json
from pipeline.collect import SOURCES, Capture, Probe
from pipeline.coverage import Coverage

DAY = date(2026, 11, 29)
UPDATE = "2026-11-29T10:00:00+00:00"
FETCH = parse_timestamp("2026-11-29T11:00:00Z")


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        network = patch("urllib.request.OpenerDirector.open", side_effect=AssertionError("HTTP disabled in archive tests"))
        network.start()
        self.addCleanup(network.stop)
        self.root = Path(directory.name)
        self.archive = Archive(self.root)
        self.daily = read_json(ROOT / "data/fixtures/punjab-markets.json")["records"][:2]
        historical_fields = SOURCES["historical"].fields
        self.historical = [{raw: row.get(field) for field, raw in historical_fields} |
                           {"Commodity_Code": code, "Modal_Price": Decimal("764.123456789012345678900")}
                           for code, row in enumerate(reversed(self.daily), 7)]

    def probe(self, source="historical", updated=UPDATE):
        return Probe(source, DAY, 2, updated, "1795946400", "2.0", DAY)

    def store(self, probe=None, rows=None, fetched_at=FETCH, seed=False):
        probe = probe or self.probe()
        if rows is None:
            rows = self.historical if probe.source == "historical" else self.daily
        return self.archive.store_source(
            Capture(DAY, fetched_at, parse_timestamp(probe.updated_date), rows, 2, seed, probe=probe))

    def test_legacy_daily_and_seed_keep_original_bytes_and_hashes(self):
        canonical = encode(self.daily)
        raw_hash = digest(self.daily)
        day = self.root / str(DAY)
        raw = day / (raw_hash + ".json.gz")
        raw.parent.mkdir()
        raw.write_bytes(gzip.compress(canonical, mtime=0))
        metadata = {
            "arrivalDate": str(DAY), "fetchedAt": "2026-11-29T11:00:00Z",
            "sourceUpdatedAt": None, "total": 2, "requestCount": 0, "recordsSha256": raw_hash,
        }
        original = {}
        for value in (metadata, {**metadata, "captureKind": "seed"}):
            path = day / "captures" / (digest(value) + ".json")
            write_json(path, value)
            original[path] = path.read_bytes()
        receipts = self.archive.complete_receipts(DAY)
        self.assertEqual({(r.schema_version, r.source, r.is_seed) for r in receipts},
                         {(1, "daily", False), (1, "daily", True)})
        for receipt in receipts:
            path = day / "captures" / (receipt.receipt_sha256 + ".json")
            self.assertEqual(encode(receipt.metadata), original[path])
            self.assertEqual(path.read_bytes(), original[path])
            self.assertEqual(encode(receipt.read_records()), canonical)
            self.assertEqual(receipt.version_order[0], FETCH)
        self.assertEqual(gzip.decompress(raw.read_bytes()), canonical)

    def test_two_resources_keep_exact_rows_and_screen_in_isolation(self):
        daily = self.store(self.probe("daily"))
        history = self.store()
        self.assertNotEqual(daily.metadata["resourceId"], history.metadata["resourceId"])
        self.assertEqual(encode(history.read_records()), encode(self.historical))
        self.assertEqual(encode(daily.read_records()), encode(self.daily))
        self.assertEqual(history.read_records()[0]["Modal_Price"].as_tuple(),
                         Decimal("764.123456789012345678900").as_tuple())
        coverage = Coverage(ROOT)
        daily.screened(coverage)
        self.assertEqual(history.screened(coverage).quality["raw"], 2)
        caches = list(self.root.glob("*/screened-*/*/*.json"))
        self.assertEqual({p.stem for p in caches}, {daily.receipt_sha256, history.receipt_sha256})
        with patch.object(Coverage, "__init__", return_value=None):
            other_config = Coverage(ROOT)
            other_config.revision = "test-revision"
        with patch("pipeline.archive.screen", return_value=history.screened(coverage)) as screen:
            history.screened(other_config)
            screen.assert_called_once()
        self.assertEqual(self.archive.receipts(30), {})  # v1 reads have their own selection.

    def test_unchanged_check_keeps_capture_clock_and_requires_token(self):
        receipt = self.store()
        attempt = FETCH + timedelta(hours=1)
        self.assertIsNone(self.archive.check_unchanged(replace(self.probe(), updated_date=None), attempt))
        self.assertIsNone(self.archive.check_unchanged(self.probe("daily"), attempt))
        self.assertIsNone(self.archive.check_unchanged(replace(self.probe(), total=3), attempt))
        self.assertIsNone(self.archive.check_unchanged(replace(self.probe(), version="3.0"), attempt))
        check = self.archive.check_unchanged(self.probe(), attempt)
        repeated = self.archive.check_unchanged(self.probe(), attempt + timedelta(minutes=1))
        self.assertEqual((check.receipt, check.attempted_at, check.receipt.fetched_at), (receipt, attempt, FETCH))
        self.assertGreater(repeated.attempted_at, check.attempted_at)
        self.assertEqual(len(list(self.root.glob("*/checks/*.json"))), 2)
        self.assertEqual(self.archive.complete_receipts(DAY), [receipt])
        self.assertEqual(len(list(self.root.glob("*/*.json.gz"))), 1)

    def test_duplicate_delivery_and_content_identical_new_version(self):
        first = self.store()
        self.assertEqual(self.store(fetched_at=FETCH + timedelta(minutes=1)), first)
        later = self.probe(updated="2026-11-29T10:01:00Z")
        self.assertIsNone(self.archive.check_unchanged(later, FETCH))
        second = self.store(later)
        self.assertNotEqual(first.receipt_sha256, second.receipt_sha256)
        self.assertEqual(first.raw_path, second.raw_path)
        rows = [self.historical[0] | {"Modal_Price": 900}, self.historical[1]]
        third = self.store(later, rows=rows, fetched_at=FETCH + timedelta(minutes=1))
        self.assertEqual(third.read_records(), rows)
        self.assertEqual(self.archive.check_unchanged(later, FETCH).receipt, third)
        self.assertEqual(self.archive.complete_receipts(DAY), [third, second, first])
        reverted = self.store(later, fetched_at=FETCH + timedelta(minutes=2))
        self.assertNotEqual(reverted.receipt_sha256, second.receipt_sha256)
        self.assertEqual(reverted.raw_path, second.raw_path)
        self.assertEqual(self.archive.complete_receipts(DAY), [reverted, third, second, first])

    def test_unchanged_check_considers_only_latest_live_receipt(self):
        one_row = replace(self.probe(), total=1)
        self.store(one_row, rows=self.historical[:1])
        latest = self.store(fetched_at=FETCH + timedelta(minutes=1))
        self.store(one_row, rows=self.historical[:1], fetched_at=FETCH + timedelta(minutes=2), seed=True)
        self.store(self.probe("daily"), fetched_at=FETCH + timedelta(minutes=3))
        attempted_at = FETCH + timedelta(minutes=4)
        self.assertIsNone(self.archive.check_unchanged(one_row, attempted_at))
        self.assertEqual(self.archive.check_unchanged(self.probe(), attempted_at).receipt, latest)

    def test_return_to_earlier_row_count_commits_newest_revision(self):
        one_row = replace(self.probe(), total=1)
        first = self.store(one_row, rows=self.historical[:1])
        second = self.store(fetched_at=FETCH + timedelta(minutes=1))
        fetched_at = FETCH + timedelta(minutes=2)
        replacement = self.store(one_row, rows=self.historical[:1], fetched_at=fetched_at)
        self.assertNotEqual(replacement.receipt_sha256, first.receipt_sha256)
        self.assertEqual(replacement.fetched_at, fetched_at)
        self.assertEqual(replacement.raw_path, first.raw_path)
        self.assertEqual(self.archive.complete_receipts(DAY), [replacement, second, first])
        self.assertEqual(replacement.read_records(), self.historical[:1])
        self.assertEqual(len(list(self.root.glob("*/*.json.gz"))), 2)

    def test_historical_duplicates_use_original_rows_before_adapting(self):
        invalid = self.historical[0] | {"Modal_Price": "invalid"}
        distinct = invalid | {"Commodity_Code": 999}
        receipt = self.store(replace(self.probe(), total=3), rows=[invalid, distinct, invalid])
        coverage = Coverage(ROOT)
        old_cache = receipt.directory / "screened-v4" / coverage.revision / f"{receipt.receipt_sha256}.json"
        write_json(old_cache, {"quotes": [], "quarantine": [{"rowIndex": 0, "reasons": ["invalid_price"]}],
                               "quality": {"exactDuplicates": 2, "quarantined": 1},
                               "review": {}, "cropReports": []})
        result = receipt.screened(coverage)
        self.assertEqual(result.quality["exactDuplicates"], 1)
        self.assertEqual(result.quality["quarantined"], 2)
        self.assertEqual(result.quality["reasons"], {"exact_duplicate": 1, "invalid_price": 2})
        self.assertEqual(result.quarantine, [{"rowIndex": index, "reasons": ["invalid_price"]}
                                             for index in (0, 1)])
        self.assertEqual(receipt.screened(coverage).quarantine, result.quarantine)

    def test_complete_receipt_rows_are_verified_once_and_isolated(self):
        shared = [self.historical[0] | {"extra": {"value": 7}}, self.historical[1]]
        older = self.store(rows=shared)
        newer = self.store(self.probe(updated="2026-11-29T10:01:00Z"), rows=shared)
        distinct = self.store(self.probe(updated="2026-11-29T10:02:00Z"))
        with patch("pipeline.archive.read_raw", wraps=read_raw) as verify:
            enumerated = self.archive.iter_complete_receipts(DAY)
            verify.assert_not_called()
            first, records = next(enumerated)
            self.assertEqual((first, records), (distinct, self.historical))
            verify.assert_called_once_with(distinct.raw_path)
            second, records = next(enumerated)
            self.assertEqual((second, records), (newer, shared))
            records[0]["extra"]["value"] = 99
            third, records = next(enumerated)
            self.assertEqual((third, records), (older, shared))
            self.assertEqual(list(enumerated), [])
            self.assertEqual([call.args[0] for call in verify.call_args_list], [distinct.raw_path, newer.raw_path])

    def test_complete_receipt_filter_reads_and_verifies_only_selected_blob(self):
        daily = self.store(self.probe("daily"))
        history = self.store()
        daily.raw_path.unlink()
        with patch("pipeline.archive.read_raw", wraps=read_raw) as verify:
            selected = self.archive.iter_complete_receipts(DAY, receipt_ids={history.receipt_sha256})
            self.assertEqual(list(selected), [(history, self.historical)])
            verify.assert_called_once_with(history.raw_path)
        with self.assertRaises(FileNotFoundError):
            self.archive.complete_receipts(DAY)
        history.raw_path.write_bytes(gzip.compress(encode(list(reversed(self.historical))), mtime=0))
        with self.assertRaisesRegex(ValueError, "checksum"):
            list(self.archive.iter_complete_receipts(DAY, receipt_ids={history.receipt_sha256}))

    def test_same_raw_blob_uses_separate_source_screen_caches(self):
        raw = [row | historical for row, historical in zip(self.daily, self.historical)]
        daily = self.store(self.probe("daily"), rows=raw)
        historical = self.store(rows=raw)
        self.assertEqual(daily.raw_path, historical.raw_path)
        coverage = Coverage(ROOT)
        daily_result = daily.screened(coverage)
        with patch("pipeline.archive.screen", return_value=daily_result) as screen:
            historical.screened(coverage)
            screen.assert_called_once_with(raw, DAY, coverage, adapt=SOURCES["historical"].adapt)
            historical.screened(coverage)
            screen.assert_called_once()

    def test_seed_cannot_satisfy_live_probe(self):
        seed = self.store(seed=True)
        self.assertIsNone(self.archive.check_unchanged(self.probe(), FETCH))
        live = self.store()
        self.assertNotEqual(seed.receipt_sha256, live.receipt_sha256)

    def test_order_uses_update_capture_and_hash_independent_of_enumeration(self):
        older = self.store(fetched_at=FETCH + timedelta(hours=2))
        latest = self.probe(updated="2026-11-29T10:30:00Z")
        first = self.store(latest)
        same_update = self.store(latest, rows=list(reversed(self.historical)))
        later_time = self.store(latest, rows=[self.historical[0] | {"Modal_Price": 900}, self.historical[1]],
                                fetched_at=FETCH + timedelta(hours=1))
        expected = [later_time, *sorted((first, same_update), key=lambda r: r.receipt_sha256, reverse=True), older]
        self.assertEqual(self.archive.complete_receipts(DAY), expected)
        with patch.object(self.archive, "_read_day", return_value=list(reversed(expected))):
            self.assertEqual(self.archive.complete_receipts(DAY), expected)

    def test_corrupt_hash_or_count_fails_closed_even_with_screen_cache(self):
        receipt = self.store()
        coverage = Coverage(ROOT)
        receipt.screened(coverage)
        original = receipt.raw_path.read_bytes()
        receipt.raw_path.write_bytes(gzip.compress(encode(list(reversed(self.historical))), mtime=0))
        with self.assertRaisesRegex(ValueError, "checksum"):
            receipt.screened(coverage)
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.archive.check_unchanged(self.probe(), FETCH)
        receipt.raw_path.write_bytes(original)
        metadata = {**receipt.metadata, "expectedTotal": 3, "receivedTotal": 3}
        write_json(receipt.directory / "captures" / (digest(metadata) + ".json"), metadata)
        with self.assertRaisesRegex(ValueError, "count"):
            self.archive.complete_receipts(DAY)

    def test_unknown_receipt_format_or_adapter_fails_closed(self):
        receipt = self.store()
        for changes in ({"schemaVersion": 3}, {"adapterVersion": 2}, {"requestUrl": "synthetic"}):
            with self.subTest(changes=changes):
                metadata = receipt.metadata | changes
                path = receipt.directory / "captures" / (digest(metadata) + ".json")
                write_json(path, metadata)
                with self.assertRaises(ValueError):
                    Receipt.read(receipt.directory, path)

    def test_source_commit_rejects_wrong_version_or_incomplete_capture(self):
        probe = self.probe()
        capture = Capture(DAY, FETCH, parse_timestamp(UPDATE), self.historical, 2)
        for metadata in (replace(probe, total=3), replace(probe, updated_date="2026-11-29T10:01:00Z"),
                         replace(probe, version="https://example.invalid/?credential=synthetic")):
            with self.assertRaises(ValueError):
                self.archive.store_source(replace(capture, probe=metadata))
        with self.assertRaises(ValueError):
            self.archive.store_source(capture)
        self.assertEqual(list(self.root.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
