"""Check the shipped font with the subset generator's offline dependencies."""

import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fontTools.ttLib import TTFont


class LatinSubsetTest(unittest.TestCase):
    def test_middle_dot_keeps_its_advance_when_shaped(self):
        path = Path(__file__).resolve().parents[1] / "src/fonts/anek-latin.woff2"
        font = TTFont(path)
        glyph = font.getBestCmap()[0x00B7]
        advance = font["hmtx"][glyph][0]
        self.assertGreater(advance, 0)
        with TemporaryDirectory() as directory:
            uncompressed = Path(directory) / "latin.ttf"
            font.flavor = None
            font.save(uncompressed)
            shaped = json.loads(subprocess.check_output(
                ["hb-shape", "--no-glyph-names", "--output-format=json", str(uncompressed), "far · 6 Dec"],
                text=True,
            ))
        self.assertEqual(shaped[4]["g"], font.getGlyphID(glyph))
        self.assertEqual(shaped[4]["ax"], advance)


if __name__ == "__main__":
    unittest.main()
