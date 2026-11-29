"""Regenerate the app's WOFF2 subsets from the locked Fontsource packages."""

from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

WEB = Path(__file__).resolve().parents[1]
PACKAGES = WEB / "node_modules" / "@fontsource-variable"
OUTPUT = WEB / "src" / "fonts"


def make_subset(package, subset_name, family, filename, codepoints, weight=(400, 600)):
    source = PACKAGES / package / "files" / f"{package}-{subset_name}-wght-normal.woff2"
    font = TTFont(source)
    options = subset.Options()
    if package == "inter":
        options.layout_features = ["ccmp", "kern", "locl", "mark", "mkmk", "tnum"]
    else:
        options.layout_features = ["*"]
    subsetter = subset.Subsetter(options=options)
    subsetter.populate(unicodes=codepoints)
    subsetter.subset(font)
    font = instantiateVariableFont(font, {"wght": weight})

    names = font["name"]
    postscript = family.replace(" ", "") + "-Regular"
    for name_id, value in {1: family, 3: postscript, 4: family, 6: postscript, 16: family}.items():
        names.removeNames(nameID=name_id)
        names.setName(value, name_id, 3, 1, 0x409)
    font.recalcTimestamp = False
    font.save(OUTPUT / filename)


OUTPUT.mkdir(parents=True, exist_ok=True)

make_subset(
    "inter", "latin", "Mandi Pulse Inter", "inter-latin.woff2",
    [*range(0x20, 0x7F), 0x00A0, 0x00B7, 0x00D7, 0x2013, 0x2014, 0x2018, 0x2019, 0x2026, 0x2212],
)
make_subset(
    "inter", "latin", "Mandi Pulse Inter Numerals", "inter-numerals.woff2",
    [*range(0x002B, 0x002F), *range(0x0030, 0x003A), 0x2212],
)
make_subset(
    "inter", "latin-ext", "Mandi Pulse Inter", "inter-rupee.woff2", [0x20B9],
)
make_subset(
    "noto-sans-devanagari", "devanagari", "Mandi Pulse Noto Sans Devanagari", "noto-devanagari.woff2",
    [*range(0x0900, 0x0980), 0x200C, 0x200D, 0x25CC], weight=400,
)
