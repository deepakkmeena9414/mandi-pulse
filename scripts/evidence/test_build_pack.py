import csv
import re
import unittest
from pathlib import Path

from scripts.evidence.build_pack import build, clean


class PackTests(unittest.TestCase):
    def test_scrub_before_truncating(self):
        for private in ("~/private/file", "/Users/private/path", "/tmp/private",
                        "private@example.org", "Bearer private", "api_key=private",
                        "ghp_private12345", "https://host/?token=private"):
            self.assertNotIn("private", clean("A | " + private))
        self.assertEqual(clean("a|b\nc"), "a&#124;b c")
        self.assertEqual(len(clean("words " * 80, 160)), 160)

    def test_offline_index(self):
        root = Path(__file__).parents[2]
        pack = build(root)
        self.assertEqual(pack, build(root))
        self.assertLess(len(pack.encode()), 1_500_000)
        self.assertNotRegex(pack, r"/Users/|~/|@")
        with (root / "evidence/ledger.csv").open(newline="", encoding="utf-8") as stream:
            runs = sorted(csv.DictReader(stream), key=lambda r: r["time"])
        rows = re.findall(r"^\| (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) \| ([^|]+) \|", pack, re.M)
        self.assertEqual([stage for _, stage in rows], [r["stage"] for r in runs])
        self.assertEqual(rows, sorted(rows, key=lambda row: row[0]))
        reviews = sorted((root / "evidence/sessions").glob("*review*.md"))
        notes = pack.split("## Review log\n")[1].splitlines()[5:]
        self.assertEqual(len(notes), len(reviews))
        for path, line in zip(reviews, notes):
            body = path.read_text(encoding="utf-8")
            self.assertIn(path.name, line)
            self.assertEqual([int(v) for v in line.split("|")[3:6]],
                             [body.count(tag) for tag in ("[P1]", "[P2]", "[P3]")])
