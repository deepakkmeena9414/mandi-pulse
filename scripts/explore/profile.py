"""Rebuild the combined CSV and print the profile from the saved HTTP bodies, offline."""
import csv
import json
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from itertools import combinations
from pathlib import Path

SAMPLES = Path(__file__).resolve().parents[2] / "data" / "samples"
STATES = ("Punjab", "Haryana", "Rajasthan")
PRICES = ("min_price", "modal_price", "max_price")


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
    return r["min_price"] <= r["modal_price"] <= r["max_price"] and r["modal_price"] >= 100


def matched_groups(rows):
    groups = defaultdict(list)
    for r in rows:
        if screened(r):
            key = (r["arrival_date"], r["commodity"], r["variety"], r["grade"])
            groups[key].append(r)
    for key, group in sorted(groups.items()):
        if len({market(r) for r in group}) > 1:
            print("Matched", *key, spread(group), sep=" | ")


def main():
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


if __name__ == "__main__":
    main()
