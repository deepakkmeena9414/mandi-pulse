"""Lossless compact wire encoding for the state picker and comparison roster."""

from os.path import commonprefix

from .history import ID


def pack_state_index(districts: list[dict], market_ids: list[str], crops: list[dict]) -> dict:
    roster = []
    previous = ""
    for market_id in market_ids:
        shared = len(commonprefix((previous, market_id)))
        roster.append([shared, market_id[shared:]])
        previous = market_id

    packed_districts = []
    for district in districts:
        en, hi = district["names"]["en"], district["names"]["hi"]
        aliases = district["searchAliases"]
        packed_districts.append([district["id"], en, hi if hi != en else None,
                                 aliases if aliases != [en] else None])

    packed_crops = []
    for crop in crops:
        en, hi = crop["names"]["en"], crop["names"]["hi"]
        source = crop["sourceLabel"]
        availability = 1 if crop["hasQuotes"] else 2 if crop["hasHistoryDirectory"] else 0
        packed_crops.append([crop["id"], en, hi if hi != en else None, source if source != en else None,
                             crop["category"], crop["reportingMarkets"], availability, crop["searchAliases"] or None])
    return {"packing": 1, "districts": packed_districts, "marketIds": roster, "crops": packed_crops}


def unpack_state_index(document: dict, *, roster_limit: int) -> dict:
    if type(document["packing"]) is not int or document["packing"] != 1:
        raise ValueError("Invalid state index packing")
    roster = []
    previous = ""
    expanded_length = 0
    for shared, suffix in document["marketIds"]:
        if type(shared) is not int or not 0 <= shared <= len(previous) or not isinstance(suffix, str) or not suffix:
            raise ValueError("Invalid state market ID prefix")
        market_id = previous[:shared] + suffix
        expanded_length += len(market_id)
        if market_id <= previous or not ID.fullmatch(market_id) or expanded_length > roster_limit:
            raise ValueError("Invalid state market ID roster")
        roster.append(market_id)
        previous = market_id

    districts = [{"id": key, "names": {"en": en, "hi": en if hi is None else hi},
                  "searchAliases": [en] if aliases is None else aliases}
                 for key, en, hi, aliases in document["districts"]]
    crops = []
    for key, en, hi, source, category, count, availability, aliases in document["crops"]:
        if type(availability) is not int or availability not in (0, 1, 2):
            raise ValueError("Invalid packed crop availability")
        crops.append({"id": key, "names": {"en": en, "hi": en if hi is None else hi},
                      "sourceLabel": en if source is None else source, "category": category,
                      "reportingMarkets": count, "hasQuotes": availability == 1,
                      "hasHistoryDirectory": availability == 2, "searchAliases": [] if aliases is None else aliases})
    return {**{key: value for key, value in document.items() if key != "packing"},
            "districts": districts, "marketIds": roster, "crops": crops}
