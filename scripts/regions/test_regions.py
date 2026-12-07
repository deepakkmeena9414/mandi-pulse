"""Offline validation for the shipped regional imagery and synthetic Commons fixtures."""
from __future__ import annotations

import gzip
import hashlib
import json
import shutil
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
import xml.etree.ElementTree as ET

from scripts.regions.fetch_commons import (
    FILE_PAGE, PHOTO_LIMIT, PUBLIC, SITE_LIMIT, Commons, NoRedirect, accepted_licence,
    candidate_metadata, canonical_json, image_size, stage, state_ids, subjects,
)
from scripts.regions import publish_review
from scripts.regions.publish_review import CREDITS, REVIEW, asset_metadata, inventory
from scripts.regions.withdrawals import WITHDRAWAL_LIST, read_withdrawals

SVG_LIMIT = 3 * 1024
SVG_NS = "{http://www.w3.org/2000/svg}"
SVG_ELEMENTS = {"svg", "defs", "linearGradient", "stop", "path", "circle", "g"}
PHOTO_KEYS = {"place", "photo", "width", "height", "title", "credit", "licence", "source"}
SVG_ATTRIBUTES = {
    "viewBox", "preserveAspectRatio", "aria-hidden", "id", "x2", "y2", "offset",
    "stop-color", "fill", "d", "cx", "cy", "r", "stroke", "stroke-width",
    "stroke-linecap", "stroke-linejoin", "transform",
}


def fixture_page(short: str = "CC BY-SA 4.0", description: str = "The lake at dusk") -> dict:
    fields = {
        "Artist": '<a href="https://example.test/creator">Example &amp; Co.</a>',
        "Attribution": "Example Studio",
        "LicenseShortName": short,
        "LicenseUrl": "http://creativecommons.org/licenses/by-sa/4.0/",
        "ImageDescription": description,
    }
    return {
        "title": "File:Example lake.jpg",
        "imageinfo": [{
            "mime": "image/jpeg", "thumbwidth": 1600, "thumbheight": 900,
            "thumburl": "https://upload.wikimedia.org/test/example.jpg",
            "extmetadata": {key: {"value": value} for key, value in fields.items()},
        }],
    }


class PublishedImageryTests(unittest.TestCase):
    def setUp(self):
        self.manifest_path = PUBLIC / "manifest.json"
        self.manifest = json.loads(self.manifest_path.read_text())
        self.review = json.loads(REVIEW.read_text())

    def test_manifest_is_canonical_and_covers_the_registry(self):
        self.assertEqual(set(self.manifest), state_ids())
        self.assertEqual(set(subjects()), state_ids())
        self.assertEqual(self.manifest_path.read_bytes(), canonical_json(self.manifest).encode("utf-8"))

    def test_art_has_distinct_safe_scalable_drawings_within_gzip_limit(self):
        sizes = set()
        for state, entry in self.manifest.items():
            with self.subTest(state=state):
                raw = (PUBLIC.parent / entry["art"]).read_bytes()
                self.assertEqual(entry["art"], f"regions/art/{state}-{hashlib.sha256(raw).hexdigest()[:10]}.svg")
                self.assertNotIn(raw, sizes)
                sizes.add(raw)
                self.assertLessEqual(len(gzip.compress(raw, compresslevel=6, mtime=0)), SVG_LIMIT)
                self.assertNotRegex(raw, rb"<!|<\?")
                root = ET.fromstring(raw)
                self.assertEqual(root.tag, SVG_NS + "svg")
                self.assertEqual(root.get("viewBox"), "0 0 400 180")
                self.assertEqual(root.get("aria-hidden"), "true")
                for element in root.iter():
                    self.assertIn(element.tag.removeprefix(SVG_NS), SVG_ELEMENTS)
                    self.assertTrue(set(element.attrib) <= SVG_ATTRIBUTES)
                    self.assertFalse((element.text or "").strip())
                    self.assertFalse((element.tail or "").strip())
                    self.assertNotRegex(element.get("fill", ""), r"url\((?!#)")

    def test_photos_match_their_review_and_include_complete_credit(self):
        for state, entry in self.manifest.items():
            with self.subTest(state=state):
                if "photo" not in entry:
                    self.assertEqual(set(entry), {"art", "place"})
                    self.assertNotIn(state, self.review)
                    continue
                self.assertTrue(PHOTO_KEYS <= set(entry))
                self.assertTrue(set(entry) <= PHOTO_KEYS | {"art", "attribution"})
                candidate = self.review[state]["candidate"]
                raw = (PUBLIC.parent / entry["photo"]).read_bytes()
                self.assertEqual(entry["photo"], f"regions/photo/{state}-{hashlib.sha256(raw).hexdigest()[:10]}.jpg")
                self.assertLessEqual(len(raw), PHOTO_LIMIT)
                self.assertEqual(asset_metadata(candidate, raw, state), {
                    key: value for key, value in entry.items() if key != "art"
                })
                self.assertEqual(entry["credit"], candidate["metadata"]["Artist"])
                self.assertEqual(entry["place"], candidate["place"])
                for label in entry["place"].values():
                    self.assertNotRegex(label, r"(?i)\.(?:jpe?g|png)$")
                self.assertTrue(entry["title"].strip())
                self.assertTrue(entry["source"].startswith(FILE_PAGE + "File:"))
        self.assertEqual(set(self.review), {state for state, entry in self.manifest.items() if "photo" in entry})
        self.assertEqual(REVIEW.read_bytes(), canonical_json(self.review).encode("utf-8"))
        self.assertEqual(CREDITS.read_text(), inventory(self.manifest, self.review))

    def test_photo_requires_reviewed_names_in_both_languages(self):
        state, approved = next(iter(self.review.items()))
        photo = (PUBLIC.parent / self.manifest[state]["photo"]).read_bytes()
        for place in (None, {"en": "Place"}, {"en": "Place", "hi": " "}):
            with self.subTest(place=place), self.assertRaisesRegex(ValueError, "reviewed place names"):
                asset_metadata({**approved["candidate"], "place": place}, photo, state)

    def test_rights_holder_removal_records_the_hash_and_blocks_republishing(self):
        state = next(iter(self.review), None)
        if state is None:
            self.skipTest("No published photo is available for the offline round trip")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            public = root / "public" / "regions"
            staged = root / "staged"
            staged.mkdir()
            shutil.copytree(PUBLIC, public)
            review = root / "commons-review.json"
            shutil.copyfile(REVIEW, review)
            shutil.copyfile(REVIEW, staged / "review.json")
            photo = public.parent / self.manifest[state]["photo"]
            art = self.manifest[state]["art"]
            photo_hash = hashlib.sha256(photo.read_bytes()).hexdigest()
            shutil.copyfile(photo, staged / f"{state}.jpg")
            withdrawal_file = root / WITHDRAWAL_LIST.name
            prior_hash = "f" * 64
            withdrawal_file.write_text(canonical_json([prior_hash]))
            with patch.multiple(publish_review, PUBLIC=public, REVIEW=review, CREDITS=root / "credits.md"):
                publish_review.publish(None, [], [state])
                edited = json.loads((public / "manifest.json").read_bytes())
                self.assertEqual(edited[state], {"art": art, "place": publish_review.state_names()[state]})
                self.assertFalse(photo.exists())
                self.assertTrue((public.parent / art).exists())
                self.assertEqual(read_withdrawals(withdrawal_file), {prior_hash, photo_hash})
                with self.assertRaisesRegex(ValueError, "cannot publish withdrawn photo"):
                    publish_review.publish(staged, [state], [])
                publish_review.publish(None, [], [state])
            self.assertEqual(read_withdrawals(withdrawal_file), {prior_hash, photo_hash})
            self.assertEqual(json.loads((public / "manifest.json").read_bytes()), edited)
            self.assertNotIn(state, json.loads(review.read_text()))

    def test_publisher_replaces_both_urls_when_the_bytes_change(self):
        if len(self.review) < 2:
            self.skipTest("Two reviewed photos are needed for the offline replacement")
        state, replacement = list(self.review)[:2]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            public = root / "regions"
            staged = root / "staged"
            staged.mkdir()
            shutil.copytree(PUBLIC, public)
            review = root / "commons-review.json"
            shutil.copyfile(REVIEW, review)
            record = self.review[replacement]
            record["candidate"]["entry"]["photo"] = f"regions/photo/{state}.jpg"
            (staged / "review.json").write_text(canonical_json({state: record}))
            photo = (PUBLIC.parent / self.manifest[replacement]["photo"]).read_bytes()
            (staged / f"{state}.jpg").write_bytes(photo)
            old = self.manifest[state]
            art = (root / old["art"]).read_bytes() + b"\n"
            draft = public / "art" / f"{state}.svg"
            draft.write_bytes(art)
            with patch.multiple(publish_review, PUBLIC=public, REVIEW=review, CREDITS=root / "credits.md"):
                publish_review.publish(staged, [state], [])
            updated = json.loads((public / "manifest.json").read_bytes())[state]
            self.assertEqual(read_withdrawals(root / WITHDRAWAL_LIST.name), set())
            self.assertFalse(draft.exists())
            self.assertEqual(updated["place"], record["candidate"]["place"])
            for kind, extension, data in (("art", "svg", art), ("photo", "jpg", photo)):
                self.assertFalse((root / old[kind]).exists())
                self.assertEqual(updated[kind], f"regions/{kind}/{state}-{hashlib.sha256(data).hexdigest()[:10]}.{extension}")
                self.assertEqual((root / updated[kind]).read_bytes(), data)

    def test_tree_contains_only_referenced_assets_and_fits_aggregate_budget(self):
        withdrawn = read_withdrawals(WITHDRAWAL_LIST)
        self.assertTrue(withdrawn.isdisjoint(item["candidate"]["sha256"] for item in self.review.values()))
        paths = [path for path in PUBLIC.rglob("*") if path.is_file()]
        expected = {
            entry[key].removeprefix("regions/")
            for entry in self.manifest.values()
            for key in ("art", "photo") if key in entry
        } | {"manifest.json"}
        self.assertEqual({path.relative_to(PUBLIC).as_posix() for path in paths}, expected)
        self.assertTrue(all(not path.is_symlink() for path in paths))
        self.assertLessEqual(sum(path.stat().st_size for path in paths), SITE_LIMIT)


class CollectorTests(unittest.TestCase):
    def test_allowlisted_licence_names_and_canonical_urls(self):
        for name, url in (
            ("CC0 1.0", "publicdomain/zero/1.0/"),
            ("Public domain", "publicdomain/mark/1.0/"),
            ("CC BY 2.5", "licenses/by/2.5/"),
            ("CC BY-SA 4.0", "licenses/by-sa/4.0/"),
        ):
            self.assertTrue(accepted_licence(name, "https://creativecommons.org/" + url))
        for name, url in (
            ("CC BY-NC 4.0", "https://creativecommons.org/licenses/by-nc/4.0/"),
            ("CC BY-ND 4.0", "https://creativecommons.org/licenses/by-nd/4.0/"),
            ("CC BY 4.0", "https://creativecommons.org/licenses/by-sa/4.0/"),
            ("CC BY 4.0", "https://creativecommons.org.example.test/licenses/by/4.0/"),
        ):
            self.assertFalse(accepted_licence(name, url))

    def test_credit_is_renderable_text_and_explicit_attribution_is_preserved(self):
        entry, fields = candidate_metadata(fixture_page())
        self.assertEqual(entry["credit"], "Example & Co.")
        self.assertEqual(fields["Attribution"], "Example Studio")
        self.assertEqual(entry["source"], FILE_PAGE + "File:Example_lake.jpg")
        self.assertEqual(entry["licence"]["url"], "https://creativecommons.org/licenses/by-sa/4.0/")

    def test_review_omits_contact_addresses_in_descriptions(self):
        page = fixture_page(description="A lake at dawn. Contact photographer@example.test.")
        _, metadata = candidate_metadata(page)
        self.assertEqual(metadata["ImageDescription"], "A lake at dawn. Contact [contact omitted].")
        page["imageinfo"][0]["extmetadata"]["Artist"]["value"] = "photographer@example.test"
        with self.assertRaisesRegex(ValueError, "contact address"):
            candidate_metadata(page)

    def test_metadata_rejects_portrait_unknown_artist_and_restriction(self):
        with self.assertRaisesRegex(ValueError, "identifiable people"):
            candidate_metadata(fixture_page(description="Portrait of a person"))
        for field, value, detail in (
            ("Artist", "Unknown author", "Missing named author"),
            ("Restrictions", "Personality rights", "Additional restrictions"),
        ):
            page = fixture_page()
            page["imageinfo"][0]["extmetadata"][field] = {"value": value}
            with self.assertRaisesRegex(ValueError, detail):
                candidate_metadata(page)

    def test_skip_disallowed_result_then_stop_on_first_http_error(self):
        client = Mock(spec=Commons)
        client.candidates.return_value = [fixture_page("CC BY-NC 4.0"), fixture_page(), fixture_page()]
        failure = HTTPError("https://upload.wikimedia.org/test/example.jpg", 429, "", {}, None)
        self.addCleanup(failure.close)
        client.get.side_effect = failure
        record = {"skipped": []}
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            with self.assertRaises(HTTPError):
                stage(client, "mp", "Example lake", None, set(), output, record)
            self.assertEqual(list(output.iterdir()), [])
        client.get.assert_called_once()
        self.assertEqual(len(record["skipped"]), 1)
        self.assertNotIn("candidate", record)

    def test_request_host_and_redirect_limits(self):
        client = Commons()
        with patch.object(client.opener, "open") as request:
            with self.assertRaisesRegex(ValueError, "Unexpected request host"):
                client.get("https://upload.wikimedia.org@example.test/photo.jpg", "upload.wikimedia.org")
            request.assert_not_called()
        self.assertIsNone(NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.test/"))

    def test_mismatched_formats_and_staged_hash_are_rejected(self):
        for payload in (b"<svg/>", b"\xff\xd8\xff\xd9", b"\x89PNG\r\n\x1a\n"):
            with self.assertRaises(ValueError):
                image_size(payload)
        with self.assertRaisesRegex(ValueError, "differs from its review record"):
            asset_metadata({"entry": {}, "bytes": 4, "sha256": "0" * 64}, b"fake", "mp")


if __name__ == "__main__":
    unittest.main()
