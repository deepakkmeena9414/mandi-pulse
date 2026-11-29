"""Profile a saved full snapshot, or rebuild and profile the original sample offline."""
import argparse
import csv
import json
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from itertools import combinations
from pathlib import Path
from statistics import median

SAMPLES = Path(__file__).resolve().parents[2] / "data" / "samples"
STATES = ("Punjab", "Haryana", "Rajasthan")
PRICES = ("min_price", "modal_price", "max_price")
MATCH_FIELDS = ("arrival_date", "commodity", "variety", "grade")
KEY_FIELDS = ("state", "district", "market", *MATCH_FIELDS)


def load_sample():
    rows = []
    with (SAMPLES / "requests.csv").open() as f:
        pages = list(csv.DictReader(f))
    for state in STATES:
        subset = [p for p in pages if p["role"] == "sample" and p["http"] == "200"
                  and p["filters"] == f"filters[state.keyword]={state}"]
        offset = 0
        for p in sorted(subset, key=lambda p: int(p["offset"])):
            body = json.loads((SAMPLES / p["file"]).read_bytes())
            records = body["records"]
            assert body["status"] == "ok" and int(body["offset"]) == offset == int(p["offset"])
            assert len(records) == body["count"] and all(r["state"] == state for r in records)
            offset += len(records)
            rows.extend(records)
        assert subset and all(int(p["total"]) == offset for p in subset)
    with (SAMPLES / "combined.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return rows


def market(r):
    return (r["state"], r["district"], r["market"])


def rankings(rows):
    markets = defaultdict(set)
    for r in rows:
        markets[r["commodity"]].add(market(r))
    return sorted(((crop, len(ids)) for crop, ids in markets.items()), key=lambda x: (-x[1], x[0]))


def quality(rows):
    print("JSON value types", {k: sorted({type(r[k]).__name__ for r in rows}) for k in rows[0]})
    print("Empty or missing", {k: sum(r.get(k) is None or str(r[k]).strip() == "" for r in rows)
                               for k in rows[0]})
    for label, fields in [("Exact", list(rows[0])), ("Business key", [k for k in rows[0] if k not in PRICES])]:
        keys = Counter(tuple(r[k] for k in fields) for r in rows)
        print(label, "extra rows", sum(n-1 for n in keys.values()))
    print("Min > modal", sum(r["min_price"] > r["modal_price"] for r in rows))
    print("Modal > max", sum(r["modal_price"] > r["max_price"] for r in rows))
    print("Flat price ranges", sum(r["min_price"] == r["max_price"] for r in rows))
    for r in rows:
        if r["modal_price"] < 100:
            print("Review unit", market(r), r["commodity"], r["modal_price"])
    for field in ["market", "commodity"]:
        labels = sorted({r[field] for r in rows})
        for a, b in combinations(labels, 2):
            x, y = ("".join(c for c in s.casefold() if c.isalnum()) for s in (a, b))
            if x == y or SequenceMatcher(None, x, y).ratio() >= 0.85:
                print("Review spelling", field, a, b)


def spread(rows):
    pairs = [(a, b) for a, b in combinations(sorted(rows, key=lambda r: r["modal_price"]), 2)
             if market(a) != market(b)]
    if not pairs:
        return "n/a"
    low, high = max(pairs, key=lambda p: p[1]["modal_price"] - p[0]["modal_price"])
    a, b = low["modal_price"], high["modal_price"]
    pct = f"{100 * (b - a) / a:.1f}%" if a > 0 else "undefined"
    return f"{a:g}–{b:g} | {b-a:,.2f} | {pct}"


def screened(r):
    return 0 <= r["min_price"] <= r["modal_price"] <= r["max_price"] and r["modal_price"] >= 100


def matched_groups(rows):
    groups = defaultdict(list)
    for r in rows:
        if screened(r):
            key = tuple(r[field] for field in MATCH_FIELDS)
            groups[key].append(r)
    for key, group in sorted(groups.items()):
        if len({market(r) for r in group}) > 1:
            print("Matched", *key, spread(group), sep=" | ")


def sample_profile():
    rows = load_sample()
    quality(rows)
    print("Dates", Counter(r["arrival_date"] for r in rows))
    print("Top 15", rankings(rows)[:15])
    for scope, data in [("Combined", rows)] + [(s, [r for r in rows if r["state"] == s]) for s in STATES]:
        print(scope, len(data), len({market(r) for r in data}),
              len({r["commodity"] for r in data}), len({r["variety"] for r in data}))
        if scope == "Combined":
            continue
        matched_groups(data)
        for crop, count in rankings(data)[:5]:
            daily = defaultdict(list)
            for r in data:
                if r["commodity"] == crop:
                    daily[r["arrival_date"]].append(r)
            for date, group in sorted(daily.items()):
                clean = [r for r in group if screened(r)]
                print(crop, count, date, spread(group), spread(clean), sep=" | ")


def normalized(label):
    return "".join(c for c in label.casefold() if c.isalnum())


def spelling_variants(rows, field, scope=()):
    labels_by_scope = defaultdict(set)
    for row in rows:
        labels_by_scope[tuple(row[key] for key in scope)].add(row[field])
    exact, close = [], []
    for location, labels in sorted(labels_by_scope.items()):
        for left, right in combinations(sorted(labels), 2):
            a, b = normalized(left), normalized(right)
            if a == b:
                exact.append([*location, left, right])
            elif SequenceMatcher(None, a, b).ratio() >= 0.85:
                close.append([*location, left, right])
    return {"normalized_matches": exact, "similar_labels": close}


def full_quality(rows):
    exact = Counter(tuple(sorted(row.items())) for row in rows)
    keys = Counter(tuple(row[field] for field in KEY_FIELDS) for row in rows)
    distinct = Counter(tuple(dict(items)[field] for field in KEY_FIELDS) for items in exact)
    conflicts = {key for key, count in distinct.items() if count > 1}
    clean = [dict(items) for items in exact]
    clean = [r for r in clean if screened(r) and tuple(r[k] for k in KEY_FIELDS) not in conflicts]
    bounds = [r for r in rows if not r["min_price"] <= r["modal_price"] <= r["max_price"]]
    report = {
        "impossible_ranges": len(bounds),
        "min_above_modal": sum(r["min_price"] > r["modal_price"] for r in bounds),
        "modal_above_max": sum(r["modal_price"] > r["max_price"] for r in bounds),
        "negative_price_rows": sum(any(r[p] < 0 for p in PRICES) for r in rows),
        "zero_modal": sum(r["modal_price"] == 0 for r in rows),
        "positive_modal_at_most_10": sum(0 < r["modal_price"] <= 10 for r in rows),
        "possible_per_kg_modal": sum(10 < r["modal_price"] < 100 for r in rows),
        "modal_below_100": sum(r["modal_price"] < 100 for r in rows),
        "flat_ranges": sum(r["min_price"] == r["max_price"] for r in rows),
        "exact_duplicate_extra_rows": sum(count - 1 for count in exact.values()),
        "repeated_key_extra_rows": sum(count - 1 for count in keys.values()),
        "conflicting_keys": len(conflicts),
        "rows_on_conflicting_keys": sum(keys[key] for key in conflicts),
        "blank_fields": {k: sum(r.get(k) is None or not str(r[k]).strip() for r in rows)
                         for k in rows[0]},
        "screened_rows": len(clean),
        "market_spelling": spelling_variants(rows, "market", ("state", "district")),
        "commodity_spelling": spelling_variants(rows, "commodity"),
    }
    return report, clean


def comparable_groups(rows):
    groups = defaultdict(dict)
    for row in rows:
        key = tuple(row[field] for field in MATCH_FIELDS)
        groups[key][market(row)] = row
    return {key: list(markets.values()) for key, markets in groups.items() if len(markets) >= 2}


def percentile_90(values):
    """Inclusive empirical percentile with linear interpolation."""
    values = sorted(values)
    index = 0.9 * (len(values) - 1)
    lower = int(index)
    return values[lower] + (index - lower) * (values[min(lower + 1, len(values) - 1)] - values[lower])


def group_stats(groups):
    rupees, percentages = [], []
    for group in groups:
        quotes = [row["modal_price"] for row in group]
        low, high = min(quotes), max(quotes)
        rupees.append(high - low)
        percentages.append(100 * (high - low) / low)
    return {
        "groups": len(groups),
        "quotes": sum(map(len, groups)),
        "median_rupees": median(rupees) if rupees else None,
        "p90_rupees": percentile_90(rupees) if rupees else None,
        "median_pct": median(percentages) if percentages else None,
        "p90_pct": percentile_90(percentages) if percentages else None,
    }


def district(row, aliases, market_districts):
    raw = market_districts.get(market(row), row["district"])
    return aliases.get((row["state"], raw), raw)


def local_gaps(groups, neighbors, aliases, market_districts):
    gaps = []
    for group in groups.values():
        for low, high in combinations(sorted(group, key=lambda r: (r["modal_price"], market(r))), 2):
            state = low["state"]
            a = district(low, aliases, market_districts)
            b = district(high, aliases, market_districts)
            if a == b or (state, *sorted((a, b))) in neighbors:
                delta = high["modal_price"] - low["modal_price"]
                gaps.append({"low": low, "high": high, "districts": [a, b], "rupees": delta,
                             "pct": 100 * delta / low["modal_price"]})
    return sorted(gaps, key=lambda gap: (-gap["rupees"], market(gap["low"]), market(gap["high"])))


def full_profile(rows, geography):
    by_state = defaultdict(list)
    clean_by_state = defaultdict(list)
    for row in rows:
        by_state[row["state"]].append(row)
    quality_report, clean = full_quality(rows)
    for row in clean:
        clean_by_state[row["state"]].append(row)
    states = [{"state": s, "rows": len(data), "markets": len({market(r) for r in data})}
              for s, data in by_state.items()]
    states.sort(key=lambda item: (-item["markets"], item["state"]))
    focus = dict.fromkeys((*STATES, *(item["state"] for item in states[:3])))
    neighbors = {(s, *sorted((a, b))) for s, a, b in geography.get("neighbors", [])}
    aliases = {(s, label): canonical for s, label, canonical in geography.get("district_aliases", [])}
    overrides = {tuple(m): canonical for m, canonical in geography.get("market_districts", [])}
    result = {
        "rows": len(rows),
        "dates": Counter(row["arrival_date"] for row in rows),
        "states": len(states),
        "markets": len({market(r) for r in rows}),
        "commodities": len({r["commodity"] for r in rows}),
        "top_states_by_markets": states[:15],
        "quality": quality_report,
        "state_comparison_density": {},
        "focus_states": {},
    }
    for item in states:
        state = item["state"]
        groups = comparable_groups(clean_by_state[state])
        by_crop = defaultdict(list)
        for key, group in groups.items():
            by_crop[key[1]].append(group)
        result["state_comparison_density"][state] = {
            **group_stats(list(groups.values())),
            "crops": {crop: group_stats(crop_groups) for crop, crop_groups in sorted(by_crop.items())},
        }
        if state not in focus:
            continue
        top = rankings(by_state[state])[:15]
        top_crops = dict(top)
        selected = {key: group for key, group in groups.items() if key[1] in top_crops}
        gaps = local_gaps(selected, neighbors, aliases, overrides)
        result["focus_states"][state] = {
            **item,
            "top_crops": [{"crop": crop, "reporting_markets": count, **group_stats(by_crop[crop])}
                          for crop, count in top],
            "top_crop_totals": group_stats(list(selected.values())),
            "local_pair_count": len(gaps),
            "positive_local_pair_count": sum(gap["rupees"] > 0 for gap in gaps),
            "largest_local_gaps": gaps[:5],
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", nargs="?", type=Path)
    parser.add_argument("--geography", type=Path, help="District adjacency and market district overrides")
    args = parser.parse_args()
    if args.snapshot is None:
        sample_profile()
        return
    snapshot = json.loads(args.snapshot.read_bytes())
    if len(snapshot["records"]) != snapshot["metadata"]["total"]:
        parser.error("snapshot record count differs from metadata total")
    geography = json.loads(args.geography.read_bytes()) if args.geography else {}
    print(json.dumps(full_profile(snapshot["records"], geography), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
