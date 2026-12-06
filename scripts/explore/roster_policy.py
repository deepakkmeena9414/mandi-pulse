"""Offline commodity-unit review of the four fingerprinted captures."""

import json
from collections import defaultdict
from decimal import Decimal
from statistics import median

from pipeline.coverage import COMPARABLE, PENDING
from pipeline.screen import KEY_FIELDS, PRICE_FIELDS, _price


def within(price, reference, band):
    return reference is not None and reference <= band * price and price <= band * reference


def numeric_price(value):
    try:
        return Decimal(_price(value))
    except (ValueError, ArithmeticError):
        return None


def capture_lots(rows):
    """Same seven-field key and numeric triple as the production screen."""
    lots = defaultdict(dict)
    for row in rows:
        key = tuple(row.get(k) for k in KEY_FIELDS)
        triple = tuple(numeric_price(row.get(k)) for k in PRICE_FIELDS)
        lots[key][triple] = row
    return lots


def accepted(key, triple, variants):
    low, modal, high = triple
    return (None not in triple and len(variants) == 1 and all(isinstance(s, str) and s.strip() for s in key)
            and 0 <= low <= modal <= high and modal >= 100)


def scan_conflicts(lots, samples, band):
    """Index scaled triples across all markets and feeds, preserving each source identity."""
    groups = defaultdict(lambda: defaultdict(list))
    findings = defaultdict(set)
    partners = defaultdict(set)
    for item in lots:
        feed, key, triple, screened = item
        state, district, market, label, variety, grade, day = key
        groups[label, variety, grade, day][triple].append(item)
        sample = samples[label, feed, state]
        if len(sample.markets) >= 5 and sample.center is not None and not within(triple[1], sample.center, 10):
            findings[item].add("over_tenfold_from_state_median")
    for triples in groups.values():
        ceiling = max(t[1] for t in triples)
        for triple, smaller in triples.items():
            if triple[1] <= 0:
                continue
            larger = tuple(p * 10 for p in triple)
            while larger[1] <= ceiling:
                for left in smaller:
                    for right in triples.get(larger, ()):
                        if left[1][:3] != right[1][:3]:
                            findings[left].add("power_of_ten_triple")
                            findings[right].add("power_of_ten_triple")
                            partners[left].add((right[0], *right[1][:3], *map(str, right[2])))
                            partners[right].add((left[0], *left[1][:3], *map(str, left[2])))
                larger = tuple(p * 10 for p in larger)
    result = []
    for (feed, key, triple, screened), flags in sorted(findings.items()):
        state, district, market, label, variety, grade, day = key
        sample = samples[label, feed, state]
        # Round flat quotes at distant markets often have an exact decimal ratio.
        # Check the struck market against independent local market medians.
        peer_centers = [median(p) for place, p in sample.by_market.items() if place != (district, market)]
        corroborated = (len(peer_centers) >= 2 and within(triple[1], median(peer_centers), band)
                        and sum(within(triple[1], p, band) for p in peer_centers) >= 2)
        if not screened:
            action = "row_quarantined"
        elif "over_tenfold_from_state_median" in flags or not corroborated:
            action = "hold_scope"
        else:
            action = "corroborated_locally"
        result.append(dict(state=state, district=district, market=market, label=label, feed=feed,
                           variety=variety, grade=grade, arrival_date=day,
                           **dict(zip(PRICE_FIELDS, triple)), reason="+".join(sorted(flags)),
                           screened=screened, state_median=sample.center, action=action,
                           scaled_partners=json.dumps(sorted(partners[feed, key, triple, screened]),
                                                      ensure_ascii=False, separators=(",", ":"))))
    return result


def breadth(votes, band, center):
    """Largest mutually agreeing group inside the state-balanced reference band."""
    if not votes:
        return []
    ordered = sorted((value, state) for state, value in votes.items() if within(value, center, band))
    groups = [[state for value, state in ordered if low <= value <= low * band] for low, _ in ordered]
    return max(groups, key=len, default=[])


def consistent(row, reference, band):
    prices = (row["lot_median"],)
    if row["lot_markets"] < 2 or row["lot_rows"] < 3:
        prices = (row["lot_minimum"], row["lot_maximum"])
    return reference is not None and all(within(p, reference, band) for p in prices)


def decisions(rows, rules, band=Decimal(3), minimum_states=3):
    """Decide only observed scopes. Each jurisdiction gets at most one breadth vote."""
    by_label = defaultdict(list)
    for row in rows:
        by_label[row["label"]].append(row)
    for label, entries in by_label.items():
        policy_price = rules["policy_prices"].get(label)
        category = rules["categories"][label]
        exclusions = rules["excluded"]
        category_reason = exclusions.get(category) or rules["pending"].get(category)
        if not category_reason and category not in rules["weight_categories"]:
            category_reason = "trade_form_unidentified"
        mixed_states = rules["count_risk_states"].get(label, [])
        eligible = [r for r in entries if not category_reason and r["state"] not in mixed_states and not r["market_hold"]
                    and r["lot_markets"] >= 2]
        candidates = defaultdict(list)
        for r in eligible:
            candidates[r["state"]].append(r)
        votes = {}
        for state, candidates_here in candidates.items():
            centers = [r["lot_median"] for r in candidates_here]
            if within(min(centers), max(centers), band):
                # Prefer the wider independent market sample. Historical wins an exact tie.
                best = max(candidates_here, key=lambda r: (r["lot_markets"], r["lot_rows"], r["feed"]))
                votes[state] = best
        prices = {state: r["lot_median"] for state, r in votes.items()}
        reference_all = median(prices.values()) if prices else None
        supporters = {}
        for state, r in votes.items():
            peers = [value for other, value in prices.items() if other != state]
            reference = median(peers) if peers else None
            if consistent(r, reference, band):
                supporters[state] = prices[state]
        witnesses = breadth(supporters, band, reference_all)
        for r in entries:
            peers = [v for s, v in prices.items() if s != r["state"]]
            reference = median(peers) if peers else policy_price
            opposite = [o for o in entries if o["state"] == r["state"] and o["feed"] != r["feed"]
                        and o["lot_markets"] >= 2 and not o["market_hold"]]
            r["policy_price"] = policy_price
            r["reference"] = reference
            r["breadth_states"] = "|".join(sorted(witnesses))
            evidence = "national_price_policy" if policy_price else "replicated_breadth"
            basis = PENDING
            if category_reason:
                reason = category_reason
                if category in exclusions:
                    basis = "excluded"
                evidence = "category_veto"
            elif r["state"] in mixed_states:
                reason, evidence = "count_or_weight_unresolved", "category_veto"
            elif r["market_hold"]:
                reason = "market_unit_conflict: " + r["market_hold"]
            elif not r["lot_rows"]:
                reason = "no_screened_quotes"
            elif not policy_price and len(witnesses) < minimum_states:
                reason = "insufficient_replicated_breadth"
            elif reference is None:
                reason = "no_independent_reference"
            elif not consistent(r, reference, band) or (policy_price and not consistent(r, policy_price, band)):
                reason = "state_price_divergence"
            elif any(not within(r["lot_median"], o["lot_median"], band) for o in opposite):
                reason = "cross_feed_conflict"
            elif r["lot_markets"] < 2 and r["quarantined_market_signal"]:
                reason = "unresolved_market_replication"
            else:
                basis, reason = COMPARABLE, evidence
            yield r, basis, reason, evidence
