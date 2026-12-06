"""A Latin-to-Devanagari display fallback. Every generated name needs review."""

import re
import unicodedata

from scripts.geo.build_names import DEVANAGARI_NAME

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
