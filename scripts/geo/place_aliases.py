"""Plan exact bindings from the frozen audit while preserving the accepted event log."""

from collections import defaultdict
from pathlib import Path

from pipeline.codec import digest, parse_iso_date

FEEDS = ("daily", "historical")
IDENTITY_CONTRACT = "docs/adr/0011-nationwide-registry-and-bundle.md#register-identity-units-and-coverage-separately"


def binding(kind, entity, feed, source, start, decision, evidence):
    suffix = digest([feed, source, start])[:24]
    return {"id": f"{kind}-{suffix}", "kind": kind, "entityId": entity, "feed": feed,
            "sourceTuple": source, "effectiveFrom": start, "effectiveUntil": None,
            "decision": decision, "evidence": evidence}


class AuditAliases:
    def __init__(self, inventory):
        self.start = min(parse_iso_date(obs["arrivalDate"]).isoformat() for row in inventory["markets"]
                         for obs in row["observations"])
        self.inputs = inventory["inputs"]

    def evidence(self, feed, observations):
        observed = {(obs["feed"], obs["arrivalDate"]) for obs in observations}
        if not observed:
            return "Retained pilot district with no observation in the frozen audit"
        own = {pair for pair in observed if pair[0] == feed}
        sources = [f'{row["feed"]} {row["file"]}' for row in self.inputs
                   if any(row["feed"] == observing_feed and day in Path(row["file"]).name
                          for observing_feed, day in (own or observed))]
        if not sources:
            raise ValueError("Frozen observations have no dated input")
        route = f"Observed on {feed}" if own else f"Exact identity on {feed} from the other feed"
        return f'{route}: {"; ".join(sources)}; {IDENTITY_CONTRACT}'

    def bindings(self, kind, identifier, source, observations, decision, evidence, *, start=None):
        for feed in FEEDS:
            yield binding(kind, identifier, feed, source, start or self.start, decision,
                          f"{evidence}; {self.evidence(feed, observations)}")


def append_bindings(accepted, plans):
    """Fill uncovered initial audit intervals and apply dated pending confirmations."""
    events = list(accepted)
    by_id, by_tuple = {}, defaultdict(list)

    def slot(event):
        return event["kind"], event["feed"], tuple(event["sourceTuple"])

    def index(event):
        if "retires" in event:
            by_id[event["retires"]]["effectiveUntil"] = event["effectiveUntil"]
        else:
            copy = event.copy()
            by_id[event["id"]] = copy
            by_tuple[slot(event)].append(copy)

    def append(event):
        events.append(event)
        index(event)

    for event in accepted:
        index(event)
    for desired, reviewed_on in plans:
        kind, feed, source = slot(desired)
        history = by_tuple[kind, feed, source]
        start = desired["effectiveFrom"]
        identifier = desired["entityId"]
        if not history:
            prior_pending = None
            if reviewed_on and start < reviewed_on:
                other_feed = "historical" if feed == "daily" else "daily"
                other_history = by_tuple.get((kind, other_feed, source), ())
                prior_pending = next((event for event in other_history
                                      if event["decision"] == "pending" and event["effectiveFrom"] < reviewed_on),
                                     None)
            if prior_pending:
                append({**desired, "entityId": prior_pending["entityId"], "decision": "pending",
                        "effectiveUntil": reviewed_on,
                        "evidence": f'{prior_pending["evidence"]}; {desired["evidence"]}'})
                append(binding(kind, identifier, feed, source, reviewed_on, "identity", desired["evidence"]))
            else:
                append(desired)
            continue

        first = min(history, key=lambda event: event["effectiveFrom"])
        if start < first["effectiveFrom"]:
            # Preserve the earliest accepted decision over the newly covered audit dates.
            pending = first["decision"] == "pending"
            append({**desired, "entityId": first["entityId"], "decision": "pending" if pending else "identity",
                    "effectiveUntil": first["effectiveFrom"],
                    "evidence": (f'{first["evidence"]}; {desired["evidence"]}'
                                 if pending else desired["evidence"])})

        active = next((event for event in history if event["effectiveUntil"] is None), None)
        if active and active["decision"] == "pending" and desired["decision"] != "pending":
            if not reviewed_on or reviewed_on <= active["effectiveFrom"]:
                raise ValueError(f"A later effectiveFrom date is required to clear {source}")
            append({"retires": active["id"], "effectiveUntil": reviewed_on, "evidence": desired["evidence"]})
            append(binding(kind, identifier, feed, source, reviewed_on, "identity", desired["evidence"]))
    return events
