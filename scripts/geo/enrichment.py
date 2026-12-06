"""Bounded read-only geography requests and immutable response cache entries."""

import json
import math
import re
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener

from pipeline.archive import write_json
from pipeline.codec import IST, digest, parse_iso_date, read_json
from scripts.geo.geocode import GeocodeError, NoRedirect, USER_AGENT

WDQS = "https://query.wikidata.org/sparql"
PAUSE_SECONDS = 60
BATCH_SIZE = 16
MAX_ATTEMPTS = 3
MAX_BODY_BYTES = 16 * 1024 * 1024
QID = re.compile(r"Q[1-9][0-9]*")
WIKIDATA_ENTITY = re.compile(r"https?://www\.wikidata\.org/entity/(Q[1-9][0-9]*)")
DISTRICT_QUERY = """# geography districts v1
SELECT DISTINCT ?item ?state ?stateEn ?stateIso ?stateLgd ?en ?hi ?alias ?point
                ?lgd ?census1991 ?census2001 ?census2011 WHERE {
  ?item wdt:P31 wd:Q1149652 .
  FILTER NOT EXISTS { ?item wdt:P576 ?end }
  OPTIONAL {
    ?item wdt:P131+ ?state .
    VALUES ?stateClass { wd:Q467745 wd:Q12443800 }
    ?state wdt:P31 ?stateClass .
    OPTIONAL { ?state rdfs:label ?stateEn FILTER(LANG(?stateEn) = "en") }
    OPTIONAL { ?state wdt:P300 ?stateIso }
    OPTIONAL { ?state wdt:P12747 ?stateLgd }
  }
  OPTIONAL { ?item rdfs:label ?en FILTER(LANG(?en) = "en") }
  OPTIONAL { ?item rdfs:label ?hi FILTER(LANG(?hi) = "hi") }
  OPTIONAL { ?item skos:altLabel ?alias FILTER(LANG(?alias) IN ("en", "en-in")) }
  OPTIONAL { ?item wdt:P625 ?point }
  OPTIONAL { ?item wdt:P12746 ?lgd }
  OPTIONAL { ?item wdt:P6503 ?census1991 }
  OPTIONAL { ?item wdt:P3213 ?census2001 }
  OPTIONAL { ?item wdt:P5578 ?census2011 }
}
"""


def settlement_query(district: str, state: str, places: list[str]) -> str:
    if not QID.fullmatch(district) or not QID.fullmatch(state):
        raise ValueError("Invalid Wikidata district or state ID")
    if not 1 <= len(set(places)) <= BATCH_SIZE:
        raise ValueError("Settlement batch size out of bounds")
    literals = " ".join(f"{json.dumps(name, ensure_ascii=False)}@{language}"
                        for name in sorted(set(places)) for language in ("en", "en-in", "hi"))
    return f"""# geography settlements v1
SELECT DISTINCT ?item ?matched ?district ?state ?en ?hi ?point WHERE {{
  VALUES ?matched {{ {literals} }}
  {{
    ?item (rdfs:label|skos:altLabel) ?matched .
    ?item wdt:P131+ wd:{district} .
  }}
  ?item wdt:P31/wdt:P279* wd:Q486972 .
  FILTER NOT EXISTS {{ ?item wdt:P576 ?end }}
  FILTER NOT EXISTS {{
    ?item wdt:P131+ ?otherDistrict .
    ?otherDistrict wdt:P31 wd:Q1149652 .
    FILTER(?otherDistrict != wd:{district})
  }}
  wd:{district} wdt:P131+ wd:{state} .
  BIND(wd:{district} AS ?district)
  BIND(wd:{state} AS ?state)
  OPTIONAL {{ ?item rdfs:label ?en FILTER(LANG(?en) = "en") }}
  OPTIONAL {{ ?item rdfs:label ?hi FILTER(LANG(?hi) = "hi") }}
  OPTIONAL {{ ?item wdt:P625 ?point }}
}}
"""


def entity_id(value: str | None) -> str | None:
    match = WIKIDATA_ENTITY.fullmatch(value or "")
    return match[1] if match else None


def bindings(response: dict) -> list[dict[str, str]]:
    if not isinstance(response, dict):
        raise ValueError("Expected SPARQL result object")
    rows = response["results"]["bindings"]
    if not isinstance(rows, list):
        raise ValueError("Expected a list of SPARQL bindings")
    decoded = [{key: field["value"] for key, field in row.items()} for row in rows]
    if any(not all(isinstance(value, str) for value in row.values())
           or not entity_id(row.get("item")) for row in decoded):
        raise ValueError("Invalid SPARQL entity ID")
    return decoded


def retry_deadline(value: str | None, now: float) -> float:
    if value:
        try:
            delay = int(value)
            return now + max(0, delay)
        except (ValueError, OverflowError):
            try:
                stamp = parsedate_to_datetime(value)
                return max(now, stamp.replace(tzinfo=stamp.tzinfo or UTC).timestamp())
            except (TypeError, ValueError, OverflowError):
                pass
    return now


class Requests:
    """Single-threaded transport. Persist the cooldown even across process restarts."""

    def __init__(self, cooldown: Path, *, budget: int, contact: str = "", resume_blocked: bool = False):
        self.cooldown = cooldown
        self.budget = budget
        self.contact = contact
        self.resume_blocked = resume_blocked
        self.count = 0
        self.opener = build_opener(NoRedirect())

    def fetch(self, url: str, *, accept: str) -> list | dict:
        for attempt in range(MAX_ATTEMPTS):
            if self.count >= self.budget:
                raise GeocodeError("Network request budget reached. Rerun to continue.")
            previous = read_json(self.cooldown) if self.cooldown.exists() else {}
            if previous.get("blocked") and not self.resume_blocked:
                raise GeocodeError("Service stop recorded. Review it before using --resume-blocked.")
            delay = float(previous.get("until", 0)) - time.time()
            if delay > 2 * PAUSE_SECONDS:
                raise GeocodeError("Server cooldown is active. Resume after the saved deadline.")
            if delay > 0:
                time.sleep(delay)

            self.count += 1
            # Reserve through the request timeout and pause if interrupted in flight.
            write_json(self.cooldown, {"until": math.ceil(time.time()) + 65 + PAUSE_SECONDS})
            status, retry_after = None, None
            agent = f"{USER_AGENT} ({self.contact})" if self.contact else USER_AGENT
            try:
                request = Request(url, headers={"User-Agent": agent, "Accept": accept})
                with self.opener.open(request, timeout=65) as response:
                    data = response.read(MAX_BODY_BYTES + 1)
                    if len(data) > MAX_BODY_BYTES:
                        raise GeocodeError("Geography response exceeded the size limit")
                return json.loads(data)
            except HTTPError as error:
                with error:
                    status = error.code
                    retry_after = error.headers.get("Retry-After")
                if status not in {403, 429, 500, 502, 503, 504}:
                    raise GeocodeError(f"Geography service returned HTTP {status}") from None
            except (OSError, HTTPException):
                pass
            finally:
                now = time.time()
                write_json(self.cooldown, {"until": math.ceil(max(now + PAUSE_SECONDS,
                                                                 retry_deadline(retry_after, now))),
                                           "blocked": status in {403, 429},
                                           "status": status, "retryAfter": retry_after})
            if status in {403, 429}:
                raise GeocodeError(f"Geography service returned HTTP {status}. Collection stopped.")
            if attempt == MAX_ATTEMPTS - 1:
                raise GeocodeError("Geography service unavailable after bounded retries")
        raise AssertionError("Unreachable retry state")


def cached_query(cache: Path, query: str, requests: Requests | None, *, endpoint: str = WDQS) -> dict | None:
    key = digest({"endpoint": endpoint, "query": query})
    path = cache / f"{key}.json"
    if path.exists():
        entry = read_json(path)
        if (entry["endpoint"], entry["query"], entry["schema"]) != (endpoint, query, 1):
            raise ValueError("Wikidata cache key mismatch")
        parse_iso_date(entry["fetchedOn"])
        if entry["entityIds"] != response_ids(entry["response"]):
            raise ValueError("Wikidata cache entity IDs do not match its response")
        return entry
    if requests is None:
        return None
    url = endpoint + "?" + urlencode({"query": query, "format": "json"})
    response = requests.fetch(url, accept="application/sparql-results+json")
    entry = {"schema": 1, "endpoint": endpoint, "query": query, "entityIds": response_ids(response),
             "fetchedOn": datetime.now(IST).date().isoformat(), "response": response}
    write_json(path, entry)
    return entry


def response_ids(response):
    return sorted({qid for row in bindings(response) for value in row.values()
                   if (qid := entity_id(value))})
