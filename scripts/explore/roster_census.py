"""Rebuild the MP-39 review sheets offline: python3 -m scripts.explore.roster_census"""

import argparse
import csv
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from statistics import median

from pipeline.codec import ROOT, decode, parse_arrival
from pipeline.coverage import COMPARABLE, PENDING, Registry
from scripts.explore.roster_policy import accepted, capture_lots, decisions, numeric_price, scan_conflicts

REGISTRY = ROOT / "config/registry"
AUDIT = "pipeline/.tmp/audit/"
INPUTS = (
    ("daily", "2026-11-29", "data/snapshots/2026-11-29.json",
     "841a9039c179677eaa43ebb198da0c258683950b9503dc056de8a683435e1cd0"),
    ("historical", "2026-11-29", AUDIT + "hist-2026-11-29.json",
     "755521bb2c90c772b486ab501e3a1eb8a7f84ce5ade23fd8bbe801cb533fca3d"),
    ("historical", "2026-12-04", AUDIT + "hist-2026-12-04.json",
     "f0d6d06badbe8deba86a580ebc6d48003148e1ccaeb8fbbe9612f33eeb2f202b"),
    ("daily", "2026-12-06", AUDIT + "daily-2026-12-06-1515ist.json.gz",
     "5506611c18ebaa6f88b40614f3a1d858c0623117bd5d24a333d6a53ffe8794cd"),
)
DAYS = sorted({day for _, day, _, _ in INPUTS})


@dataclass
class Sample:
    prices: list[Decimal] = field(default_factory=list)
    markets: set[tuple[str, str]] = field(default_factory=set)
    days: Counter[str] = field(default_factory=Counter)
    by_market: dict[tuple[str, str], list[Decimal]] = field(default_factory=lambda: defaultdict(list))
    screened: list[Decimal] = field(default_factory=list)

    @property
    def center(self):
        return median(self.screened) if self.screened else None


def uncontested_lots(rows):
    for variants in capture_lots(rows).values():
        if len(variants) == 1:
            yield next(iter(variants.values()))


def captures():
    for feed, day, filename, fingerprint in INPUTS:
        raw = (ROOT / filename).read_bytes()
        if hashlib.sha256(raw).hexdigest() != fingerprint:
            raise ValueError(f"Fingerprint mismatch in {filename}")
        data = decode(gzip.decompress(raw) if filename.endswith(".gz") else raw)
        rows = data["records"] if isinstance(data, dict) else data
        normalized = [{k.lower(): v for k, v in row.items()} for row in rows]
        if any(parse_arrival(row["arrival_date"]).isoformat() != day for row in normalized):
            raise ValueError(f"Unexpected arrival day in {filename}")
        yield feed, day, normalized


def observations(*, audit_lots=None):
    samples = defaultdict(lambda: defaultdict(Sample))
    for feed, day, rows in captures():
        for row in rows:
            code = str(row["commodity_code"]) if feed == "historical" else ""
            sample = samples[row["commodity"], feed, code][row["state"]]
            modal = numeric_price(row.get("modal_price"))
            if modal is not None:
                sample.prices.append(modal)
            sample.markets.add((row["district"], row["market"]))
            sample.days[day] += 1
        for key, variants in capture_lots(rows).items():
            for triple, row in variants.items():
                screened = accepted(key, triple, variants)
                if audit_lots is not None and None not in triple:
                    audit_lots.append((feed, key, triple, screened))
                if screened:
                    code = str(row["commodity_code"]) if feed == "historical" else ""
                    sample = samples[row["commodity"], feed, code][row["state"]]
                    sample.by_market[key[1:3]].append(triple[1])
                    sample.screened.append(triple[1])
    return samples


def measurements(samples):
    for (label, feed, code), states in sorted(samples.items()):
        national = [p for s in states.values() for p in s.screened]
        for state, sample in sorted(states.items()):
            peers = [s for k, s in states.items() if k != state and len(s.by_market) >= 2]
            other = [p for s in peers for p in s.screened]
            yield dict(label=label, feed=feed, code=code, state=state, rows=sum(sample.days.values()),
                       **{day: sample.days[day] for day in DAYS}, markets=len(sample.markets),
                       minimum=min(sample.prices, default=None), maximum=max(sample.prices, default=None),
                       lot_rows=len(sample.screened), lot_markets=len(sample.by_market),
                       lot_minimum=min(sample.screened, default=None), lot_median=sample.center,
                       lot_maximum=max(sample.screened, default=None),
                       national_median=median(national) if national else None,
                       peer_rows=len(other), peer_states=len(peers), peer_median=median(other) if other else None,
                       peer_state_median=median(s.center for s in peers) if peers else None)


def audit_measurements(band=Decimal(3)):
    lots = []
    samples = observations(audit_lots=lots)
    conflicts = scan_conflicts(lots, {(label, feed, state): s for (label, feed, _), states in samples.items()
                                      for state, s in states.items()}, band)
    by_scope = defaultdict(list)
    for hit in conflicts:
        by_scope[hit["label"], hit["feed"], hit["state"]].append(hit)
    rows = list(measurements(samples))
    for r in rows:
        hits = by_scope[r["label"], r["feed"], r["state"]]
        held = {h["market"] for h in hits if h["action"] == "hold_scope"}
        for hit in hits:
            if hit["action"] == "hold_scope":
                held.update(market for _, state, _, market, *_ in json.loads(hit["scaled_partners"])
                            if state == hit["state"])
        r["market_hold"] = " | ".join(sorted(held))
        r["quarantined_market_signal"] = any(h["action"] == "row_quarantined" for h in hits)
    return rows, conflicts


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def name_review(entity, label, rows, state_id):
    hindi = entity["locales"]["hi"]
    return dict(rows=rows, task="hindi", id=entity["id"], label=label, en=entity["names"]["en"],
                hi=hindi["name"], review_needed=not hindi["reviewed"], feed="", state=state_id,
                reason=hindi["evidence"])


def reports(measured, registry):
    scopes, labels, review = [], [], []
    by_label = defaultdict(list)
    state_counts = Counter()
    for row in measured:
        feed, label = row["feed"], row["label"]
        decisions = set()
        for day in DAYS:
            if row[day]:
                context = dict(feed=feed, on=date.fromisoformat(day))
                state_id = registry.resolve_state(row["state"], **context).entity_id
                match = registry.resolve_commodity(label, state_id=state_id, code=row["code"] or None, **context)
                if state_id is None or match.review is None:
                    raise ValueError(f"Missing explicit review for {feed}/{day}/{row['state']}/{label}")
                decisions.add((state_id, match.entity_id, match.basis, match.review["reason"]))
        if len(decisions) != 1:
            raise ValueError(f"Expected one disposition for {label} in {feed}/{row['state']}")
        state_id, crop_id, basis, reason = decisions.pop()
        crop = registry.commodities[crop_id]
        state_counts[state_id] += row["rows"]
        scope = dict(**row, state_id=state_id, commodity_id=crop_id, category=crop["category"],
                     basis=basis, reason=reason, evidence_kinds=row["evidence_class"])
        scopes.append(scope)
        by_label[label].append(scope)
        if basis == PENDING:
            review.append(dict(rows=row["rows"], task="unit", id=crop_id, label=label,
                               en=crop["names"]["en"], hi=crop["names"]["hi"], review_needed=True,
                               feed=feed, state=state_id, reason=reason))

    for label, entries in by_label.items():
        counts = Counter()
        reasons = Counter()
        for scope in entries:
            counts[scope["basis"]] += scope["rows"]
            reasons[scope["reason"]] += scope["rows"]
        if counts[COMPARABLE]:
            status = COMPARABLE
        elif counts[PENDING]:
            status = PENDING
        else:
            status = "excluded"
        reason = min(reasons, key=lambda r: (-reasons[r], r))
        crop = registry.commodities[entries[0]["commodity_id"]]
        labels.append(dict(label=label, id=crop["id"], category=crop["category"], rows=sum(counts.values()),
                           status=status, admitted_rows=counts[COMPARABLE], excluded_rows=counts["excluded"],
                           pending_rows=counts[PENDING], most_frequent_reason=reason,
                           evidence_kinds=" | ".join(sorted({e["evidence_kinds"] for e in entries}))))
        review.append(name_review(crop, label, sum(counts.values()), ""))
    for state_id, state in registry.states.items():
        review.append(name_review(state, state["names"]["en"], state_counts[state_id], state_id))
    review.sort(key=lambda r: (-r["rows"], r["label"], r["task"], r["feed"], r["state"]))
    labels.sort(key=lambda r: (-r["rows"], r["label"]))
    return {"scopes.csv": scopes, "labels.csv": labels, "owner-review.csv": review}


def review_rules(registry):
    rules = json.loads((REGISTRY / "census/unit-rules.json").read_text())
    rules["categories"] = {s["label"]: crop["category"] for crop in registry.commodities.values()
                           for s in crop["sources"]}
    return rules


def apply_review(registry, decisions_by_scope):
    commodities = json.loads((REGISTRY / "commodities.json").read_text())
    for crop in commodities:
        for source in crop["sources"]:
            grouped = defaultdict(list)
            for r, basis, reason, evidence in decisions_by_scope[source["feed"], source["label"]]:
                days = [d for d in DAYS if r[d]]
                if (r["code"] != (source["code"] or "") or min(days) < source["effectiveFrom"]
                        or (source["effectiveUntil"] is not None and max(days) >= source["effectiveUntil"])):
                    raise ValueError("Unreviewed code or date for " + source["label"])
                first_day = min(days)
                state = registry.resolve_state(r["state"], feed=r["feed"], on=date.fromisoformat(first_day))
                if state.entity_id is None:
                    raise ValueError("Unreviewed state " + r["state"])
                grouped[basis, reason, evidence].append(state.entity_id)
            if not grouped:
                raise ValueError("No audit evidence for " + source["label"])
            source["decisions"] = [
                dict(stateIds=sorted(states), marketId=None, basis=basis, reason=reason,
                     evidence=f"config/registry/census/scopes.csv ({source['feed']}, {crop['id']}, {evidence})",
                     reviewDate="2026-12-06")
                for (basis, reason, evidence), states in sorted(grouped.items())]
    (REGISTRY / "commodities.json").write_text(json.dumps(commodities, ensure_ascii=False,
                                                          sort_keys=True, indent=2) + "\n")


def print_sensitivity(rules):
    """Compare complete disposition maps for the requested one-factor alternatives."""
    baseline = {}
    print("band,breadth,admitted_scopes,admitted_rows,changed_scopes,changed_rows")
    for band, breadth in [(Decimal(3), 3), (Decimal("2.5"), 3), (Decimal(4), 3), (Decimal(3), 2), (Decimal(3), 5)]:
        rows, _ = audit_measurements(band)
        current = {}
        admitted_scopes = admitted_rows = changed_scopes = changed_rows = 0
        for row, basis, _, _ in decisions(rows, rules, band, breadth):
            key = row["label"], row["code"], row["feed"], row["state"]
            current[key] = basis
            if basis == COMPARABLE:
                admitted_scopes += 1
                admitted_rows += row["rows"]
            if baseline and basis != baseline[key]:
                changed_scopes += 1
                changed_rows += row["rows"]
        if not baseline:
            baseline = current
        print(band, breadth, admitted_scopes, admitted_rows, changed_scopes, changed_rows, sep=",")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=REGISTRY / "census")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--sensitivity", action="store_true", help="print the offline threshold comparison")
    mode.add_argument("--apply-review", action="store_true", help="write the reviewed commodity decisions")
    args = parser.parse_args()
    registry = Registry(REGISTRY)
    rules = review_rules(registry)
    if args.sensitivity:
        print_sensitivity(rules)
        return
    rows, conflicts = audit_measurements()
    reviewed = defaultdict(list)
    for r, basis, reason, evidence in decisions(rows, rules):
        reviewed[r["feed"], r["label"]].append((r, basis, reason, evidence))
        r["evidence_class"] = evidence
    if args.apply_review:
        apply_review(registry, reviewed)
        registry = Registry(REGISTRY)
    sheets = reports(rows, registry)
    for scope in sheets["scopes.csv"]:
        key = scope["feed"], scope["label"]
        expected = next((b, reason) for r, b, reason, _ in reviewed[key] if r["state"] == scope["state"])
        if expected != (scope["basis"], scope["reason"]):
            raise ValueError(f"Registry differs from reviewed rule for {key}, {scope['state']}")
    sheets["market-conflicts.csv"] = conflicts
    args.output.mkdir(parents=True, exist_ok=True)
    for name, records in sheets.items():
        write_csv(args.output / name, records)
    print(dict(Counter(row["status"] for row in sheets["labels.csv"])))


if __name__ == "__main__":
    main()
