"""Reviewed Hindi names and unpublished transliteration proposals for places."""

import re
import unicodedata
from collections import defaultdict

from scripts.geo.build_names import DEVANAGARI_NAME, DISTRICT_SUFFIX
from scripts.geo.import_geography import labels_at

VOWELS = {
    "aa": ("आ", "ा"), "ai": ("ऐ", "ै"), "au": ("औ", "ौ"),
    "ee": ("ई", "ी"), "oo": ("ऊ", "ू"), "a": ("अ", ""),
    "e": ("ए", "े"), "i": ("इ", "ि"), "o": ("ओ", "ो"), "u": ("उ", "ु"),
}
CONSONANTS = {
    "bh": "भ", "ch": "च", "dh": "ध", "gh": "घ", "jh": "झ", "kh": "ख",
    "ph": "फ", "sh": "श", "th": "थ", "b": "ब", "c": "क", "d": "द",
    "f": "फ़", "g": "ग", "h": "ह", "j": "ज", "k": "क", "l": "ल",
    "m": "म", "n": "न", "p": "प", "q": "क़", "r": "र", "s": "स",
    "t": "त", "v": "व", "w": "व", "x": "क्स", "y": "य", "z": "ज़",
}
TOKEN = re.compile(r"aa|ai|au|ee|oo|bh|ch|dh|gh|jh|kh|ph|sh|th|[a-z]")
INITIALISMS = {"apmc": "एपीएमसी", "f": "एफ", "v": "वी"}


def word_in_hindi(word: str) -> str:
    if word in INITIALISMS:
        return INITIALISMS[word]
    rendered = []
    previous_consonant = False
    for token in TOKEN.findall(word):
        if token in VOWELS:
            rendered.append(VOWELS[token][previous_consonant])
        else:
            if previous_consonant:
                rendered.append("्")
            rendered.append(CONSONANTS[token])
        previous_consonant = token in CONSONANTS
    return "".join(rendered)


def transliterate(label: str) -> str | None:
    value = "".join(letter for letter in unicodedata.normalize("NFKD", label)
                    if not (unicodedata.combining(letter) and ord(letter) < 0x900))
    value = re.sub(r"[a-z]+", lambda match: word_in_hindi(match[0]), value.casefold())
    value = re.sub(r"[^\u0900-\u097f\u200c\u200d\s(),.&0-9-]", " ", value).strip()
    if DEVANAGARI_NAME.fullmatch(value) and re.search(r"[\u0904-\u0939]", value):
        return unicodedata.normalize("NFC", value)
    return None


TRANSLITERATIONS = "config/geo/name-transliterations.tsv"
PILOT_NAMES = "config/geo/names.json"
OVERRIDES = "config/geo/name-overrides.json"
DESCRIPTORS = {"F&V": "फल व सब्ज़ी", "Grain": "अनाज", "New Mandi": "नई मंडी"}
SUFFIXES = re.compile(r"(?:\s*\([^()]+\))*$")
APMC_SUFFIX = re.compile(r"\s*\bAPMC$", re.IGNORECASE)

HINDI_ROUTES = (
    ("reviewed_override", "Override"), ("nominatim", "OSM"), ("wikidata", "Wikidata"),
    ("curated_spelling", "Table"), ("composed_table", "Table + parts"),
    ("composed_place", "Place + parts"), (None, "Null"),
)


def missing_hindi():
    return {"text": None, "source": None, "date": None, "evidence": None, "needsReview": True}


def hindi_label(text, source, evidence, day, *, reviewed=True):
    return labels_at(None, text, source, evidence, day, hindi_reviewed=reviewed).get("hi", missing_hindi())


def direct_hindi(name, decision, pilot, state_id, prior, pilot_names, hindi, evidence, day, *, district=False):
    accepted = decision.labels.get("hi")
    if prior:
        saved = pilot_names[prior["id"]]
        if prior["id"] in pilot.name_overrides:
            return hindi_label(saved["hi"], "reviewed_override", OVERRIDES, prior["fetchedOn"])
        if saved["source"] == "osm_name_hi":
            entry, key = pilot.cache[prior["query"]]
            return hindi_label(saved["hi"], "nominatim", f"{PILOT_NAMES}; Nominatim cache {key}",
                               entry["fetchedOn"])
        return hindi_label(saved["hi"], "curated_spelling", TRANSLITERATIONS, None, reviewed=False)

    if accepted and (not accepted["needsReview"] or accepted["source"] == "wikidata"):
        return {**accepted, "needsReview": False}
    if hindi:
        label = hindi_label(DISTRICT_SUFFIX.sub("", hindi), "wikidata", evidence, day)
        if label["text"]:
            return label
    if district:
        return hindi_label(pilot.transliterations.get((state_id, name)), "curated_spelling", TRANSLITERATIONS, None)
    return missing_hindi()


def reviewed_places(districts, markets):
    index = defaultdict(dict)
    for row in (*districts.values(), *markets.values()):
        label = row["names"]["hi"]
        if label["text"] and not label["needsReview"]:
            key = row["stateId"], row["names"]["en"]
            index[key].setdefault(label["text"], row["entityId"])
    return index


def compose_market_hindi(english, state_id, spellings, places, day):
    # A reviewed exact table row can include a qualifier that is specific to this market.
    label = APMC_SUFFIX.sub("", english).strip()
    if exact := spellings.get((state_id, label)):
        return hindi_label(exact, "curated_spelling", TRANSLITERATIONS, None)

    suffix = SUFFIXES.search(label)
    descriptors = re.findall(r"\(([^()]+)\)", suffix[0])
    place = APMC_SUFFIX.sub("", label[:suffix.start()].rstrip()).strip()
    if not place or any(char in place for char in "()[]{}") or any(part not in DESCRIPTORS for part in descriptors):
        return missing_hindi()
    key = state_id, place
    if base := spellings.get(key):
        source = "composed_table"
        evidence = f"{TRANSLITERATIONS}; exact place {place}"
    elif len(matches := places.get(key, {})) == 1:
        (base, identifier), = matches.items()
        source = "composed_place"
        evidence = f"reviewed same-state place {identifier}; exact place {place}"
    else:
        return missing_hindi()
    text = " ".join([base, *(f"({DESCRIPTORS[part]})" for part in descriptors)])
    if descriptors:
        evidence += f'; {TRANSLITERATIONS} descriptors {" / ".join(descriptors)}'
    return hindi_label(text, source, evidence, day, reviewed=False)


def distinct_hindi(english, hindi):
    def normalize(text):
        return " ".join(unicodedata.normalize("NFKC", text).casefold().split())

    if hindi["text"] and normalize(english) == normalize(hindi["text"]):
        return missing_hindi()
    return hindi


def locale_fields(english, hindi):
    localized = hindi["text"]
    fields = {"names": {"en": english, "hi": localized}}
    if localized:
        evidence = hindi["evidence"]
        if isinstance(evidence, dict):
            evidence = f'{hindi["source"]}: {evidence["cacheKey"]}; {hindi["date"]}'
        fields["locales"] = {"hi": {"name": localized, "evidence": evidence, "reviewed": not hindi["needsReview"]}}
    return fields
