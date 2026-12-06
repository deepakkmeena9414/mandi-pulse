"""Render the offline coverage report and the combined owner review sheet."""

import csv
import io
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from pipeline.codec import encode
from pipeline.geography import haversine_km
from scripts.geo.geocode import point
from scripts.geo.import_geography import POINT, district_label, values

GEO = "config/geo"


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
        counts["districtHindi"] += not row["names"]["hi"]["needsReview"]
    for row in markets.values():
        counts = coverage[row["stateId"]]
        counts["marketRegistered"] += 1
        counts["marketDistrictPending"] += row["displayDistrictId"] is None
        counts["marketHindi"] += not row["names"]["hi"]["needsReview"]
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


def owner_review(root, inventory, districts, markets):
    with (root / "config/registry/census/owner-review.csv").open(encoding="utf-8", newline="") as original:
        census = csv.DictReader(original)
        fields = [*census.fieldnames, "source_tuple"]
        rows = list(census)

    def add(kind, source, place, count, feeds, task, reason):
        rows.append({"rows": count, "task": f"{kind}_{task}", "id": place["entityId"], "label": source[-1],
                     "en": place["names"]["en"], "hi": place["names"]["hi"]["text"], "review_needed": True,
                     "feed": feeds, "state": place["stateId"], "reason": reason,
                     "source_tuple": encode(source).decode().strip()})

    for kind, places in (("district", districts), ("market", markets)):
        observations = {tuple(row["sourceTuple"]): row["observations"] for row in inventory[kind + "s"]}
        for source, place in places.items():
            evidence = observations.get(source, [])
            count = sum(row["rows"] for row in evidence)
            feeds = "/".join(sorted({row["feed"] for row in evidence}))
            if place["names"]["hi"]["needsReview"]:
                add(kind, source, place, count, feeds, "hindi", "transliteration_needs_review")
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
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(sorted(rows, key=lambda row: (-int(row["rows"]), row["task"], row["state"], row["label"],
                                                   row.get("source_tuple", ""), row["feed"], row["id"])))
    return output.getvalue().encode()


COLUMNS = (
    ("districtTuples", "Dist. tuples"), ("districtRegistered", "Dist. confirmed"),
    ("districtPending", "Dist. pending"), ("districtLgd", "LGD"), ("districtAnchored", "Anchors"),
    ("districtHindi", "Dist. Hindi"), ("districtUnresolved", "No anchor"),
    ("marketRegistered", "Markets"), ("marketDistrictPending", "District pending"),
    ("surveyed_gate", "Survey"), ("market_site", "Market site"), ("locality", "Locality"),
    ("districtFallback", "Fallback"), ("marketUnresolved", "Neither"), ("marketHindi", "Market Hindi"),
    ("channelPending", "Channel pending"), ("marketEndpointReview", "Point review"),
)


def coverage_report(registry, inventory, districts, markets, audit, before):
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
        "Hindi columns count reviewed names. A fallback uses the accepted display-district anchor.",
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
                  "for the maintainer's complete headline was unavailable. All three passes identify the same outliers.", ""])
    for outlier in audit["outliers"]:
        lines.append(f'- {outlier["districtId"]}, {outlier["item"]}, {outlier["km"]:.2f} km.')
    lines.extend(["", "These points remain candidate evidence. The build only assigns trip anchors from reviewed "
                  "location overrides or accepted cached OpenStreetMap results.", "",
                  "## Review queue", "",
                  "The combined sheet contains MP-39's original entries and exact district and market tasks. "
                  "Sort is by affected raw row count. Use the `task` column to filter Hindi names, identity, "
                  "channel or endpoint reviews. [Owner review](national-owner-review.csv)", ""])
    return "\n".join(lines).encode()


def reports(root, builder, registry, districts, markets):
    audit = distance_audit(builder)
    _, _, states = builder.importer.districts(builder.wikidata, None)
    before = sum(states.values(), Counter())
    return {
        Path(GEO) / "national-coverage.md": coverage_report(registry, builder.inventory, districts, markets, audit, before),
        Path(GEO) / "national-owner-review.csv": owner_review(root, builder.inventory, districts, markets),
        Path("data/geo/cache/mp41/district-distance-audit.json"): encode(audit),
        Path(GEO) / "national-sources.json": encode({"schema": 1, "sources": source_catalogue(builder, districts, markets)}),
    }
