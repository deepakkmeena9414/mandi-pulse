"""Bounded read-only geography requests and immutable response cache entries."""

import gzip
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

from pipeline.archive import atomic_write, write_json
from pipeline.codec import IST, decode, digest, encode, parse_iso_date, read_json
from scripts.geo.geocode import GeocodeError, NoRedirect, USER_AGENT

WDQS = "https://query.wikidata.org/sparql"
PAUSE_SECONDS = 4
MAX_BATCH_SIZE = 16
BATCH_SIZE = 12
MAX_ATTEMPTS = 3
MAX_BODY_BYTES = 16 * 1024 * 1024
MAX_GET_QUERY_BYTES = 6000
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
    return state_settlement_query(state, [(district, place) for place in places])


def state_settlement_query(state: str, district_places: list[tuple[str, str]]) -> str:
    pairs = sorted(set(district_places))
    if not QID.fullmatch(state) or any(not QID.fullmatch(district) for district, _ in pairs):
        raise ValueError("Invalid Wikidata district or state ID")
    if not 1 <= len(pairs) <= MAX_BATCH_SIZE:
        raise ValueError("Settlement batch size out of bounds")
    literals = " ".join(
        f'(wd:{district} {json.dumps(name, ensure_ascii=False)}@{language})'
        for district, name in pairs for language in ("en", "en-in", "hi")
    )
    # Materialize the small indexed label set before traversing any administrative paths.
    return f"""# geography settlements v4, state {state}
SELECT DISTINCT ?item ?matched ?district ?state ?en ?hi ?point
WITH {{
  SELECT DISTINCT ?item ?matched ?district WHERE {{
    hint:SubQuery hint:optimizer "None" .
    VALUES (?district ?matched) {{ {literals} }}
    VALUES ?nameProperty {{ rdfs:label skos:altLabel }}
    ?item ?nameProperty ?matched .
  }}
}} AS %name_hits
WHERE {{
  hint:Query hint:optimizer "None" .
  INCLUDE %name_hits .
  FILTER EXISTS {{
    ?item wdt:P131+ ?district .
    hint:Prior hint:gearing "forward" .
  }}
  FILTER EXISTS {{
    ?item wdt:P31/wdt:P279* wd:Q486972 .
    hint:Prior hint:gearing "forward" .
  }}
  FILTER NOT EXISTS {{ ?item wdt:P576 ?end }}
  FILTER NOT EXISTS {{
    ?item wdt:P131+ ?otherDistrict .
    hint:Prior hint:gearing "forward" .
    ?otherDistrict wdt:P31 wd:Q1149652 .
    FILTER(?otherDistrict != ?district)
  }}
  ?item wdt:P131+ ?state .
  hint:Prior hint:gearing "forward" .
  VALUES ?stateClass {{ wd:Q467745 wd:Q12443800 }}
  ?state wdt:P31 ?stateClass .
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

    def __init__(self, cooldown: Path, *, budget: int, contact: str = "", resume_blocked: bool = False,
                 pause_seconds: int = PAUSE_SECONDS):
        if pause_seconds < PAUSE_SECONDS:
            raise ValueError(f"Request pause must be at least {PAUSE_SECONDS} seconds")
        self.cooldown = cooldown
        self.budget = budget
        self.contact = contact
        self.resume_blocked = resume_blocked
        self.pause_seconds = pause_seconds
        self.count = 0
        self.opener = build_opener(NoRedirect())

    def fetch(self, url: str, *, accept: str, data: bytes | None = None) -> list | dict:
        for attempt in range(MAX_ATTEMPTS):
            if self.count >= self.budget:
                raise GeocodeError("Network request budget reached. Rerun to continue.")
            previous = read_json(self.cooldown) if self.cooldown.exists() else {}
            if previous.get("blocked") and not self.resume_blocked:
                raise GeocodeError("Service stop recorded. Review it before using --resume-blocked.")
            delay = float(previous.get("until", 0)) - time.time()
            if previous.get("blocked") and delay > self.pause_seconds + 1:
                raise GeocodeError("Server cooldown is active. Resume after the saved deadline.")
            if delay > self.pause_seconds + 66:
                raise GeocodeError("Server cooldown is active. Resume after the saved deadline.")
            if delay > 0:
                time.sleep(delay)

            self.count += 1
            # Reserve through the request timeout and pause if interrupted in flight.
            write_json(self.cooldown, {"until": math.ceil(time.time()) + 65 + self.pause_seconds})
            status, retry_after = None, None
            agent = f"{USER_AGENT} ({self.contact})" if self.contact else USER_AGENT
            try:
                request = Request(url, data=data, headers={"User-Agent": agent, "Accept": accept})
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
            except TimeoutError:
                raise GeocodeError("Geography request timed out. Resume with a smaller settlement batch.") from None
            except (OSError, HTTPException):
                pass
            finally:
                now = time.time()
                write_json(self.cooldown, {"until": math.ceil(max(now + self.pause_seconds,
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
    packed = path.with_suffix(".json.gz")
    if packed.exists() or path.exists():
        entry = decode(gzip.decompress(packed.read_bytes())) if packed.exists() else read_json(path)
        if (entry["endpoint"], entry["query"], entry["schema"]) != (endpoint, query, 1):
            raise ValueError("Wikidata cache key mismatch")
        parse_iso_date(entry["fetchedOn"])
        if entry["entityIds"] != response_ids(entry["response"]):
            raise ValueError("Wikidata cache entity IDs do not match its response")
        return entry
    if requests is None:
        return None
    params = urlencode({"query": query, "format": "json"})
    accept = "application/sparql-results+json"
    if len(params) > MAX_GET_QUERY_BYTES:
        response = requests.fetch(endpoint, accept=accept, data=params.encode("ascii"))
    else:
        response = requests.fetch(endpoint + "?" + params, accept=accept)
    entry = {"schema": 1, "endpoint": endpoint, "query": query, "entityIds": response_ids(response),
             "fetchedOn": datetime.now(IST).date().isoformat(), "response": response}
    atomic_write(packed, gzip.compress(encode(entry), mtime=0))
    return entry


def response_ids(response):
    return sorted({qid for row in bindings(response) for value in row.values()
                   if (qid := entity_id(value))})
