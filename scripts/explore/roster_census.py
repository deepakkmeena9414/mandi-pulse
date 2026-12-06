"""Rebuild the MP-39 review sheets offline: python3 -m scripts.explore.roster_census"""

import argparse
import csv
import gzip
import hashlib
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from statistics import median

from pipeline.codec import ROOT, decode, parse_arrival
from pipeline.coverage import COMPARABLE, PENDING, Registry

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

    @property
    def replicated(self):
        return len(self.markets) >= 2


def uncontested_lots(rows):
    # Evaluate each exact lot only once. Conflicting revisions have no known winner.
    lots = defaultdict(list)
    for row in rows:
        key = tuple(row[k] for k in ("state", "district", "market", "commodity", "variety", "grade", "arrival_date"))
        lots[key].append(row)
    for group in lots.values():
        first = group[0]
        if all(r == first for r in group):
            yield first


def observations(*, unique_lots=False):
    samples = defaultdict(lambda: defaultdict(Sample))
    for feed, day, filename, fingerprint in INPUTS:
        raw = (ROOT / filename).read_bytes()
        if hashlib.sha256(raw).hexdigest() != fingerprint:
            raise ValueError(f"Fingerprint mismatch in {filename}")
        data = decode(gzip.decompress(raw) if filename.endswith(".gz") else raw)
        rows = data["records"] if isinstance(data, dict) else data
        normalized = ({k.lower(): v for k, v in row.items()} for row in rows)
        selected = uncontested_lots(normalized) if unique_lots else normalized
        for row in selected:
            if parse_arrival(row["arrival_date"]).isoformat() != day:
                raise ValueError(f"Unexpected arrival day in {filename}")
            code = str(row["commodity_code"]) if feed == "historical" else ""
            sample = samples[row["commodity"], feed, code][row["state"]]
            sample.prices.append(Decimal(row["modal_price"]))
            sample.markets.add((row["district"], row["market"]))
            sample.days[day] += 1
    return samples


def measurements(samples):
    for (label, feed, code), states in sorted(samples.items()):
        centers = {state: median(s.prices) for state, s in states.items()}
        national = median([p for sample in states.values() for p in sample.prices])
        for state, sample in sorted(states.items()):
            peers = [s for s in states if s != state and states[s].replicated]
            other = [p for s in peers for p in states[s].prices]
            center = centers[state]
            yield dict(label=label, feed=feed, code=code, state=state, rows=len(sample.prices),
                       **{day: sample.days[day] for day in DAYS}, markets=len(sample.markets),
                       minimum=min(sample.prices), median=center, maximum=max(sample.prices),
                       national_median=national, peer_rows=len(other), peer_states=len(peers),
                       peer_median=median(other) if other else None,
                       peer_state_median=median(centers[s] for s in peers) if peers else None,
                       agreeing_peers=sum(centers[s] >= 100 and centers[s] <= 3 * center and center <= 3 * centers[s]
                                          and len(sample.prices) + len(states[s].prices) >= 5
                                          for s in peers))


def audit_measurements():
    def key(row):
        return row["label"], row["feed"], row["code"], row["state"]

    clean = {key(r): r for r in measurements(observations(unique_lots=True))}
    for row in measurements(observations()):
        lots = clean.get(key(row), {})
        for field in ("rows", "markets", "median", "peer_median", "peer_state_median", "agreeing_peers"):
            row["lot_" + field] = lots.get(field)
        yield row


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


def evidence_kinds(basis, reason):
    if basis == COMPARABLE:
        return "convention+mass category+corroborating census"
    if basis == "excluded":
        return "category veto (convention and census cannot establish mass)"
    if reason in {"state_price_divergence", "cross_feed_conflict", "no_replicated_agreement", "no_corroborated_peer",
                  "revision_sensitive"}:
        return "convention+category+census conflict"
    if reason.startswith("insufficient_"):
        return "convention+category+insufficient census"
    return "convention+unresolved category/pack+census"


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
                     basis=basis, reason=reason, evidence_kinds=evidence_kinds(basis, reason))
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=REGISTRY / "census")
    output = parser.parse_args().output
    sheets = reports(audit_measurements(), Registry(REGISTRY))
    output.mkdir(parents=True, exist_ok=True)
    for name, rows in sheets.items():
        write_csv(output / name, rows)
    print(dict(Counter(row["status"] for row in sheets["labels.csv"])))


if __name__ == "__main__":
    main()
