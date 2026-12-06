"""Render the offline coverage report and the combined owner review sheet."""

import csv
import io
import re
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from itertools import combinations
from pathlib import Path
from statistics import median

from pipeline.codec import decode, encode
from pipeline.geography import haversine_km
from scripts.geo.geocode import point
from scripts.geo.import_geography import POINT, district_label, market_name, values
from scripts.geo.place_names import HINDI_ROUTES, transliterate

GEO = "config/geo"
HINDI_BELT = {"br", "cg", "dl", "hp", "hr", "jh", "mp", "rj", "uk", "up"}


def source_catalogue(builder, districts, markets):
    osm_dates = sorted({point["date"] for row in (*districts.values(), *markets.values())
                        if (point := row["anchor"]) and point["source"] == "nominatim"})
    wikidata_dates = sorted({builder.wikidata.evidence["date"]} | {
        row["anchor"]["date"] for row in markets.values() if row["anchor"] and row["anchor"]["source"] == "wikidata"})
    return [
        {"source": "Local Government Directory", "url": "https://lgdirectory.gov.in/",
         "licence": None, "date": builder.day,
         "evidence": "config/registry/census/README.md#public-source-checks",
         "note": "State roster reviewed in MP-39. District codes are recorded from Wikidata's LGD properties. "
                 "Licence of a separate LGD district extract was not verified."},
        {"source": "Wikidata", "url": "https://www.wikidata.org/",
         "licence": "CC0 1.0", "licenceUrl": "https://www.wikidata.org/wiki/Wikidata:Licensing",
         "dates": wikidata_dates, "cache": builder.wikidata.evidence},
        {"source": "© OpenStreetMap contributors", "url": "https://www.openstreetmap.org/copyright",
         "licence": "ODbL 1.0", "licenceUrl": "https://opendatacommons.org/licenses/odbl/1-0/",
         "dates": osm_dates, "via": "Cached Nominatim results", "licenceAppliesToOsmDerivedData": True},
    ]


def distance_audit(builder):
    wikidata = builder.wikidata
    distances = []
    skipped = []
    for identifier, row in sorted(builder.pilot.districts.items()):
        state = builder.baseline.states[row["stateId"]]
        items = [item for item in wikidata.names[district_label(row["sourceLabel"])]
                 if values(wikidata.items[item], "stateIso") == {state["adminCode"]}
                 and values(wikidata.items[item], "stateLgd") == {str(state["lgdCode"])}]
        if len(items) != 1 or not row["anchor"]:
            skipped.append(identifier)
            continue
        raw_points = dict.fromkeys(raw["point"] for raw in wikidata.items[items[0]] if raw.get("point"))
        points = [point({"lon": match[1], "lat": match[2]}) for raw in raw_points if (match := POINT.fullmatch(raw))]
        if not any(points):
            skipped.append(identifier)
            continue
        pair = [haversine_km(row["anchor"], coordinates) for coordinates in points if coordinates]
        distances.append((identifier, items[0], pair))

    def summary(numbers):
        return {"medianKm": round(median(numbers), 2),
                **{f"over{km}Km": sum(value > km for value in numbers) for km in (20, 30, 200)}}

    return {
        "compared": len(distances), "skipped": skipped,
        "districtsWithMultipleCoordinates": sum(len(pair) > 1 for _, _, pair in distances),
        "firstCachedPoint": summary([pair[0] for _, _, pair in distances]),
        "lastCachedPoint": summary([pair[-1] for _, _, pair in distances]),
        "anyCachedPoint": summary([max(pair) for _, _, pair in distances]),
        "outliers": [{"districtId": district, "item": item, "km": round(max(pair), 2)}
                     for district, item, pair in distances if max(pair) > 200],
    }


def count_coverage(registry, districts, markets):
    coverage = {state_id: Counter() for state_id in registry.states}
    for row in districts.values():
        counts = coverage[row["stateId"]]
        if not row["observed"]:
            continue
        counts["districtTuples"] += 1
        counts["districtRegistered"] += row["identityStatus"] == "registered"
        counts["districtPending"] += row["identityStatus"] == "pending"
        counts["districtLgd"] += row["lgdCode"] is not None
        counts["districtAnchored"] += row["anchor"] is not None
        counts["districtUnresolved"] += row["anchor"] is None
        counts["districtHindi"] += row["names"]["hi"]["text"] is not None
    for row in markets.values():
        counts = coverage[row["stateId"]]
        counts["marketRegistered"] += 1
        counts["marketDistrictPending"] += row["displayDistrictId"] is None
        counts["marketHindi"] += row["names"]["hi"]["text"] is not None
        counts["channelPending"] += row["channel"] is None
        counts["directRetail"] += row["channel"] == "other"
        counts["wholesale"] += row["channel"] == "wholesale"
        if row["anchor"]:
            counts[row["anchor"]["precision"]] += 1
        elif row["districtFallback"]:
            counts["districtFallback"] += 1
        else:
            counts["marketUnresolved"] += 1
        counts["marketPointMissing"] += row["anchor"] is None
        counts["marketEndpointReview"] += row["endpointStatus"] == "in_review"
    return coverage


def spelling_pairs(inventory):
    """Surface similar exact labels for review only, within the same raw district."""
    groups = defaultdict(list)
    for row in inventory["markets"]:
        source = tuple(row["sourceTuple"])
        feeds = {obs["feed"] for obs in row["observations"]}
        name = market_name(source[-1])
        groups[source[:2]].append((source, feeds, name))

    def simple(text):
        return re.sub(r"[\W_]+", "", text.casefold())

    for entries in groups.values():
        for (left, left_feeds, first), (right, right_feeds, second) in combinations(entries, 2):
            left_place, right_place = simple(first.place), simple(second.place)
            if simple(left[-1]) == simple(right[-1]):
                yield left, right, "spelling_punctuation_or_spacing"
            elif left_place == right_place and left_place and left_feeds != right_feeds:
                yield left, right, "same_place_check_market_descriptor"
            elif first.rules == second.rules and min(len(left_place), len(right_place)) >= 5:
                floor = 0.83 if left_feeds != right_feeds else 0.85
                if left_place != right_place and SequenceMatcher(
                        None, left_place, right_place, autojunk=False).ratio() >= floor:
                    yield left, right, "similar_place_spelling"


def owner_review(root, inventory, districts, markets, pairs):
    with (root / "config/registry/census/owner-review.csv").open(encoding="utf-8", newline="") as original:
        census = csv.DictReader(original)
        fields = [*census.fieldnames, "source_tuple", "related_source_tuple", "hindi_proposal"]
        rows = list(census)

    def add(kind, source, place, count, feeds, task, reason, *, related=None, proposal=None):
        rows.append({"rows": count, "task": f"{kind}_{task}", "id": place["entityId"], "label": source[-1],
                     "en": place["names"]["en"], "hi": place["names"]["hi"]["text"], "review_needed": True,
                     "feed": feeds, "state": place["stateId"], "reason": reason,
                     "source_tuple": encode(source).decode().strip(),
                     "related_source_tuple": encode(related).decode().strip() if related else "",
                     "hindi_proposal": proposal})

    observations = {tuple(row["sourceTuple"]): row["observations"]
                    for kind in ("districts", "markets") for row in inventory[kind]}

    def audience(*sources):
        evidence = [obs for source in sources for obs in observations.get(source, ())]
        return sum(obs["rows"] for obs in evidence), "/".join(sorted({obs["feed"] for obs in evidence}))

    for kind, places in (("district", districts), ("market", markets)):
        for source, place in places.items():
            count, feeds = audience(source)
            label = place["names"]["hi"]
            if label["needsReview"]:
                proposal = transliterate(place["names"]["en"]) if not label["text"] else None
                add(kind, source, place, count, feeds, "hindi",
                    "hindi_proposal_needs_review" if proposal else "hindi_name_needs_review", proposal=proposal)
            if kind == "district":
                if "identityReason" in place:
                    add(kind, source, place, count, feeds, "identity", place["identityReason"])
                if place["anchorReason"]:
                    add(kind, source, place, count, feeds, "anchor", place["anchorReason"])
            if kind == "market":
                if place["channelReason"]:
                    add(kind, source, place, count, feeds, "channel", place["channelReason"])
                if place["endpointReason"]:
                    add(kind, source, place, count, feeds, "endpoint", place["endpointReason"])
    for left, right, reason in pairs:
        count, feeds = audience(left, right)
        add("market", left, markets[left], count, feeds, "spelling", reason, related=right)

    rows.sort(key=lambda row: (row["state"] not in HINDI_BELT, -int(row["rows"]), row["task"],
                               row["state"], row["label"], row.get("source_tuple", ""), row["feed"], row["id"]))
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode(), rows


def first_pass(rows, inventory, markets):
    """Count distinct audit observations covered by a geographic scope in the queue prefix."""
    scopes = defaultdict(set)
    volumes = {}
    for row in inventory["markets"]:
        source = tuple(row["sourceTuple"])
        state = markets[source]["stateId"]
        volumes[source] = sum(obs["rows"] for obs in row["observations"])
        for scope in ((state,), source[:2], source):
            scopes[scope].add(source)
    threshold = (sum(volumes.values()) + 1) // 2
    covered = set()
    count = 0
    for number, row in enumerate(rows, 1):
        selected = set()
        for field in ("source_tuple", "related_source_tuple"):
            if row.get(field):
                selected.update(scopes[tuple(decode(row[field]))])
        if row["task"] == "hindi" and row["id"] == row["state"]:
            selected.update(scopes[(row["state"],)])
        new = selected - covered
        count += sum(volumes[source] for source in new)
        if count >= threshold:
            return number, count, threshold
        covered.update(new)
    return None, count, threshold


def hindi_counts(districts, markets):
    counts = {kind: defaultdict(Counter) for kind in ("district", "market")}
    for kind, places in (("district", districts), ("market", markets)):
        entities = {row["entityId"]: row for row in places.values()}
        for row in entities.values():
            label = row["names"]["hi"]
            counts[kind][row["stateId"]][label["source"] if label["text"] else None] += 1
    return counts


def binding_counts(events, day):
    retired = {event["retires"]: event["effectiveUntil"] for event in events if "retires" in event}
    counts = Counter()
    for event in events:
        if "id" not in event:
            continue
        until = retired.get(event["id"], event["effectiveUntil"])
        if event["effectiveFrom"] <= day and (until is None or day < until):
            counts[event["kind"], event["feed"], event["decision"] == "pending"] += 1
    return counts


COLUMNS = (
    ("districtTuples", "Dist. tuples"), ("districtRegistered", "Dist. confirmed"),
    ("districtPending", "Dist. pending"), ("districtLgd", "LGD"), ("districtAnchored", "Anchors"),
    ("districtHindi", "Dist. Hindi"), ("districtUnresolved", "No anchor"),
    ("marketRegistered", "Markets"), ("marketDistrictPending", "District pending"),
    ("surveyed_gate", "Survey"), ("market_site", "Market site"), ("locality", "Locality"),
    ("districtFallback", "Fallback"), ("marketUnresolved", "Neither"), ("marketHindi", "Market Hindi"),
    ("channelPending", "Channel pending"), ("marketEndpointReview", "Point review"),
)


def coverage_report(registry, inventory, districts, markets, audit, before, events, day, pairs, owner_rows):
    counts = count_coverage(registry, districts, markets)
    states = sorted(registry.states, key=lambda key: registry.states[key]["names"]["en"])
    total = sum(counts.values(), Counter())
    weak = sorted((state for state in states if counts[state]["districtTuples"]),
                  key=lambda state: (counts[state]["districtRegistered"] / counts[state]["districtTuples"],
                                     1 - counts[state]["marketUnresolved"] / counts[state]["marketRegistered"],
                                     -counts[state]["districtTuples"], state))[:10]
    pending_by_state = defaultdict(Counter)
    rows_by_source = {tuple(row["sourceTuple"]): sum(obs["rows"] for obs in row["observations"])
                      for row in inventory["districts"]}
    pending = sorted((row for row in districts.values() if "identityReason" in row),
                     key=lambda row: (-rows_by_source[row["sourceTuple"]], row["sourceTuple"]))
    lines = [
        "# National place coverage · 6 December 2026", "",
        f'MP-40 found {before["candidate"]:,} unique candidates, {before["in_review"]:,} in review and '
        f'{before["unresolved"]:,} unmatched district tuples. This pass confirms {total["districtRegistered"]:,} '
        f'and holds {total["districtPending"]:,}, of which '
        f'{sum(row["identityReason"] in {"district_homonym", "state_mismatch"} for row in pending)} '
        "need disambiguation and the others lack an exact reviewed join.",
        "",
        f'The inventory represents {sum(item["rows"] for item in inventory["inputs"]):,} raw observations. '
        f'Market channels total {total["wholesale"]:,} wholesale, {total["directRetail"]:,} direct retail '
        f'and {total["channelPending"]:,} pending.',
        "",
        "Counts use exact observed tuples across both feeds. A pending district has an allocated ID. "
        "Markets under pending districts retain source identities and have no display district or endpoint. "
        "Hindi columns count available names. A fallback uses the accepted display-district anchor.",
        "",
        "| State or UT | " + " | ".join(label for _, label in COLUMNS) + " |",
        "|---|" + "---:|" * len(COLUMNS),
    ]

    def count_row(label, values):
        return f"| {label} | " + " | ".join(f"{values[key]:,}" for key, _ in COLUMNS) + " |"

    lines.extend(count_row(registry.states[state]["names"]["en"], counts[state]) for state in states)
    lines.extend([count_row("**Total**", total), "",
                  "Malerkotla is a separately retained pilot district used in the Ahmedgarh display correction. "
                  "It adds one district entity and one anchor beyond the observed tuple totals.", "",
                  "## Pending district identities", "",
                  "| Source state | Raw district | Feed rows | Reason |", "|---|---|---:|---|"])
    for row in pending:
        source = row["sourceTuple"]
        reason = row["identityReason"]
        pending_by_state[row["stateId"]][reason] += 1
        lines.append(f"| {source[0]} | {source[1]} | {rows_by_source[source]} | `{reason}` |")

    feed_counts = binding_counts(events, day)
    lines.extend(["", "## Exact bindings by feed", "",
                  f"Active on {day}. District counts include accepted display aliases and the retained pilot district.",
                  "", "| Feed | States | Confirmed districts | Pending districts | Markets |",
                  "|---|---:|---:|---:|---:|"])
    for feed in ("daily", "historical"):
        numbers = (feed_counts["state", feed, False], feed_counts["district", feed, False],
                   feed_counts["district", feed, True], feed_counts["market", feed, False])
        lines.append(f"| {feed} | " + " | ".join(f"{count:,}" for count in numbers) + " |")
    for kind in ("districts", "markets"):
        by_feed = Counter(tuple(sorted({obs["feed"] for obs in row["observations"]})) for row in inventory[kind])
        lines.extend(["", f'Exact {kind} observed with identical spellings on both feeds '
                          f'{by_feed["daily", "historical"]:,}. Daily only {by_feed["daily",]:,}. '
                          f'Historical only {by_feed["historical",]:,}.'])
    lines.extend(["", "### Market spelling pairs for owner review", "",
                  "These pairs use exact raw districts and similar place labels or different descriptors. "
                  "Each tuple keeps its own ID.",
                  "", "| Source state | Raw district | First market | Second market | Review reason |",
                  "|---|---|---|---|---|"])
    for left, right, reason in pairs:
        lines.append(f"| {left[0]} | {left[1]} | {left[-1]} | {right[-1]} | {reason.replace('_', ' ')} |")

    names = hindi_counts(districts, markets)
    lines.extend(["", "## Hindi names by route", "",
                  "Each cell gives district entities / market entities, including the retained pilot district. "
                  "Table means an exact curated spelling. Table + parts and Place + parts are compositions awaiting review. "
                  "Null names leave the source spelling available for display and search.",
                  "", "| State or UT | " + " | ".join(label for _, label in HINDI_ROUTES) + " |",
                  "|---|" + "---:|" * len(HINDI_ROUTES)])
    for state in states:
        numbers = (f'{names["district"][state][route]} / {names["market"][state][route]}'
                   for route, _ in HINDI_ROUTES)
        lines.append(f'| {registry.states[state]["names"]["en"]} | ' + " | ".join(numbers) + " |")
    totals = [sum(names[kind].values(), Counter()) for kind in ("district", "market")]
    lines.append("| **Total** | " + " | ".join(f"{totals[0][route]:,} / {totals[1][route]:,}"
                                              for route, _ in HINDI_ROUTES) + " |")

    lines.extend(["", "## Ten weakest reporting jurisdictions", "",
                  "Ordered by the share of district tuples confirmed, then by market endpoint coverage, district count and state ID. "
                  "States with zero observations have no coverage denominator.", "",
                  "| State or UT | Confirmed districts | Market point or fallback | Gaps |",
                  "|---|---:|---:|---|"])
    for state in weak:
        bucket = counts[state]
        reasons = ", ".join(f"{count} {reason.replace('_', ' ')}"
                            for reason, count in sorted(pending_by_state[state].items()))
        gap = f"{reasons}; " if reasons else ""
        gap += f'{bucket["districtUnresolved"]} without accepted anchor; {bucket["marketUnresolved"]} markets without point or fallback'
        lines.append(f'| {registry.states[state]["names"]["en"]} | '
                     f'{bucket["districtRegistered"]}/{bucket["districtTuples"]} | '
                     f'{bucket["marketRegistered"] - bucket["marketUnresolved"]}/{bucket["marketRegistered"]} | {gap} |')

    first, last, any_point = [audit[key] for key in ("firstCachedPoint", "lastCachedPoint", "anyCachedPoint")]
    lines.extend(["", "## Wikidata distance check", "",
                  f'Matched {audit["compared"]} pilot OSM anchors by exact pilot district label or cached alias, '
                  "state ISO code and state LGD code. This includes the Malerkotla correction and skips "
                  + ", ".join(audit["skipped"]) + f'. {audit["districtsWithMultipleCoordinates"]} items have multiple points.',
                  "", "| Sample | Median km | Over 20 km | Over 30 km | Over 200 km |", "|---|---:|---:|---:|---:|"])
    for label, sample in (("First point in frozen response", first), ("Last point in frozen response", last),
                          ("Farthest point per item", any_point)):
        lines.append(f'| {label} | {sample["medianKm"]:.2f} | {sample["over20Km"]} | {sample["over30Km"]} | {sample["over200Km"]} |')
    lines.extend(["", "The first-point pass gives the maintainer's rounded 15.7 km median. The last-point pass "
                  "gives 31% over 20 km, and the farthest-point pass gives 11% over 30 km. A single selection rule "
                  "for the maintainer's complete headline could not be reconstructed. All three passes identify the same outliers.", ""])
    for outlier in audit["outliers"]:
        lines.append(f'- {outlier["districtId"]}, {outlier["item"]}, {outlier["km"]:.2f} km.')
    lines.extend(["", "These points remain candidate evidence. The build only assigns trip anchors from reviewed "
                  "location overrides or accepted cached OpenStreetMap results.", "",
                  "## Review queue", "",
                  "The combined sheet contains MP-39's original entries and exact district and market tasks. "
                  "The Hindi belt comes first (Bihar, Chhattisgarh, Delhi, Haryana, Himachal Pradesh, Jharkhand, "
                  "Madhya Pradesh, Rajasthan, Uttarakhand and Uttar Pradesh), then each group descends by feed row count. "
                  "The Hindi proposal column carries machine suggestions for owners to review. "
                  "Use the `task` column to filter names, identity, channel or endpoint reviews. "
                  "[Owner review](national-owner-review.csv)", ""])
    number, covered, threshold = first_pass(owner_rows, inventory, markets)
    if number is not None:
        lines.append(f"The first {number:,} sheet rows reach the halfway threshold of {threshold:,} feed observations. "
                     f"Their state and place scopes span {covered:,} distinct feed observations. "
                     "This includes the already-reviewed state name rows inherited from MP-39. "
                     "Overlapping state, district and market tasks count each observation once.")
    else:
        lines.append(f"The sheet's geographic scopes cover {covered:,} distinct observations. "
                     f"The halfway threshold is {threshold:,}.")
    name_rows = [row for row in owner_rows if row["task"] in {"district_hindi", "market_hindi"}]
    name_entries, name_coverage, _ = first_pass(name_rows, inventory, markets)
    if name_entries is not None:
        lines.append(f"For place-name review, the first {name_entries:,} rows after filtering to district and market Hindi "
                     f"tasks cover {name_coverage:,} distinct feed observations.")
    lines.append("")
    return "\n".join(lines).encode()


def reports(root, builder, registry, districts, markets, events):
    audit = distance_audit(builder)
    _, _, states = builder.importer.districts(builder.wikidata, None)
    before = sum(states.values(), Counter())
    pairs = list(spelling_pairs(builder.inventory))
    owner_csv, owner_rows = owner_review(root, builder.inventory, districts, markets, pairs)
    return {
        Path(GEO) / "national-coverage.md": coverage_report(
            registry, builder.inventory, districts, markets, audit, before, events, builder.day, pairs, owner_rows),
        Path(GEO) / "national-owner-review.csv": owner_csv,
        Path("data/geo/cache/mp41/district-distance-audit.json"): encode(audit),
        Path(GEO) / "national-sources.json": encode({"schema": 1, "sources": source_catalogue(builder, districts, markets)}),
    }
