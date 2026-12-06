"""Build licensed app subsets with FontTools, Brotli and HarfBuzz (hb-shape)."""

import json
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

WEB = Path(__file__).resolve().parents[1]
PACKAGES = WEB / "node_modules" / "@fontsource-variable"
OUTPUT = WEB / "src" / "fonts"
ANEK = "anek-devanagari"
DEVANAGARI = [*range(0x0900, 0x0980), 0x200C, 0x200D, 0x25CC]


def read_font(package, script):
    return TTFont(PACKAGES / package / "files" / f"{package}-{script}-wght-normal.woff2")


def make_subset(font, family, filename, codepoints, weight, glyph_ids=None):
    options = subset.Options()
    options.layout_features = ["*"]
    if "Latin" in family:
        options.layout_features = ["ccmp", "tnum"]
        # Upstream classifies this spacing punctuation as a mark, so HarfBuzz
        # zeroes its advance even though hmtx supplies a width.
        middle_dot = font.getBestCmap()[0x00B7]
        font["GDEF"].table.GlyphClassDef.classDefs[middle_dot] = 1  # Base glyph
    if "Numerals" in family:
        options.layout_features = ["ccmp", "kern", "tnum"]
    if glyph_ids is not None:
        options.layout_scripts = ["dev2", "deva"]
        options.layout_closure = False

    subsetter = subset.Subsetter(options=options)
    subsetter.populate(unicodes=codepoints, gids=glyph_ids or [])
    subsetter.subset(font)
    font = instantiateVariableFont(font, {"wght": weight})
    names = font["name"]
    postscript = family.replace(" ", "") + "-Regular"
    for name_id, value in {1: family, 3: postscript, 4: family, 6: postscript, 16: family}.items():
        names.removeNames(nameID=name_id)
        names.setName(value, name_id, 3, 1, 0x409)
    font.recalcTimestamp = False
    font.save(OUTPUT / filename)


def hindi_heading_glyphs():
    # Keep the font input in sync with the translated JSX rendered in the heading face.
    texts = json.loads(subprocess.check_output(
        ["node", str(WEB / "scripts/hindi-heading-copy.mjs")], text=True,
    )).values()
    words = set(re.findall(r"[\u0900-\u097f\u200c\u200d]+", " ".join(texts)))
    codepoints = {ord(char) for word in words for char in word} | {0x200C, 0x200D, 0x25CC}
    with TemporaryDirectory() as temp:
        font_path = Path(temp) / "anek.ttf"
        word_path = Path(temp) / "words.txt"
        font = read_font(ANEK, "devanagari")
        font.flavor = None
        font.save(font_path)
        word_path.write_text("\n".join(sorted(words)), encoding="utf8")
        shaped = subprocess.check_output(
            ["hb-shape", "--language=hi", "--no-glyph-names", "--trace", f"--text-file={word_path}", str(font_path)],
            stderr=subprocess.STDOUT, text=True,
        )
    # Retain intermediate substitution glyphs as well as each final shaped glyph.
    glyphs = {int(glyph) for glyph in re.findall(r"(?:\[|\|)(\d+)=", shaped)}
    return codepoints, glyphs


OUTPUT.mkdir(parents=True, exist_ok=True)
make_subset(
    read_font(ANEK, "latin"), "Mandi Pulse Anek Latin", "anek-latin.woff2",
    [*range(0x20, 0x7F), 0xA0, 0xB7, 0x2013, 0x2014, 0x2018, 0x2019, 0x2022, 0x2026, 0x2212],
    510,
)
make_subset(
    read_font(ANEK, "latin"), "Mandi Pulse Anek Numerals", "anek-numerals.woff2",
    [*range(0x2B, 0x2F), *range(0x30, 0x3A), 0x2212], 550,
)
make_subset(read_font(ANEK, "latin-ext"), "Mandi Pulse Anek Rupee", "anek-rupee.woff2", [0x20B9], (450, 800))
hindi_codepoints, hindi_glyphs = hindi_heading_glyphs()
make_subset(
    read_font(ANEK, "devanagari"), "Mandi Pulse Anek Hindi", "anek-hindi.woff2",
    hindi_codepoints, 600, glyph_ids=hindi_glyphs,
)
make_subset(
    read_font("noto-sans-devanagari", "devanagari"), "Mandi Pulse Noto Sans Devanagari",
    "noto-devanagari.woff2", DEVANAGARI, 400,
)
