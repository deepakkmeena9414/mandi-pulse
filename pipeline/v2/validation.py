"""Check release-wide references and budgets on the candidate's encoded bytes."""

from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
import gzip
from math import isfinite

from ..geography import NEIGHBOUR_LIMIT_KM, haversine_km
from ..codec import IST, decode, parse_iso_date, parse_timestamp
from .history import ByteTotals, CHECKSUM, ID, LABEL_WHITESPACE
from .state_index import unpack_state_index

KIB = 1024
MIB = KIB * KIB
LATEST = "data/v2/latest.json"
HEALTH = "data/v2/health.json"
MAX_FIRST_COMPARISON = 40 * KIB
REVISION_LIMIT = ByteTotals(12_000, 150 * MIB, 40 * MIB)

# Decoded ceilings also include the phone's streaming reader bounds.
FILE_LIMITS = {
    "latest.json": (24 * KIB, None), "manifest.json": (24 * KIB, None),
    "stable-health": (16 * KIB, 2 * KIB), "health.json": (MIB, None),
    "catalogue.json": (24 * KIB, 6 * KIB), "states": (64 * KIB, 14 * KIB),
    "districts": (512 * KIB, None), "quotes": (2 * MIB, None),
    "gross-index": (64 * KIB, 14 * KIB), "gross-parts": (MIB, 64 * KIB),
    "history-index": (64 * KIB, None), "history-parts": (MIB, 64 * KIB),
    "geography": (64 * KIB, 14 * KIB), "health": (MIB, None),
}


class BundleError(ValueError):
    """The candidate is unsafe to install."""


def gzip_bytes(raw: bytes) -> int:
    return len(gzip.compress(raw, compresslevel=6, mtime=0))


def _family(path: str) -> str:
    if path == LATEST:
        return "latest.json"
    if path == HEALTH:
        return "stable-health"
    relative = path.split("/", 4)[-1]
    family = relative.split("/")[0]
    if family in ("gross", "history"):
        return family + ("-index" if relative.endswith("/index.json") else "-parts")
    return family


@dataclass(frozen=True)
class FirstComparison:
    state_id: str
    district_id: str
    crop_id: str | None
    paths: tuple[str, ...]
    sizes: ByteTotals


@dataclass(frozen=True)
class BundleReport:
    families: dict[str, ByteTotals]
    revision: ByteTotals
    sizes: dict[str, ByteTotals]

    def summary(self) -> str:
        lines = ["family: files / raw bytes / gzip bytes"]
        for family, size in [*sorted(self.families.items()), ("immutable revision", self.revision)]:
            lines.append(f"{family}: {size.files} / {size.raw_bytes} / {size.gzip_bytes}")
        return "\n".join(lines)

    def first_comparison(self, base: str, state: str, district: str, crop: str | None = None) -> FirstComparison:
        paths = (LATEST, HEALTH, base + "catalogue.json", base + f"states/{state}.json",
                 base + f"districts/{district}.json")
        if crop is not None:
            paths += (base + f"quotes/{state}/{crop}.json",)
        size = sum((self.sizes[path] for path in paths), ByteTotals())
        return FirstComparison(state, district, crop, paths, size)


def measure(files: Mapping[str, bytes]) -> BundleReport:
    totals = defaultdict(ByteTotals)
    sizes = {}
    revision = ByteTotals()
    for path, raw in sorted(files.items()):
        size = ByteTotals(1, len(raw), gzip_bytes(raw))
        sizes[path] = size
        totals[_family(path)] += size
        if path not in (LATEST, HEALTH):
            revision += size
    return BundleReport(dict(totals), revision, sizes)


def _check(condition, path: str, message: str):
    if not condition:
        raise BundleError(f"{path}: {message}")


def _bounds(value: object) -> bool:
    return (isinstance(value, (list, tuple)) and len(value) == 2 and
            all(type(point) in (int, float, Decimal) and (not isinstance(point, Decimal) or point.is_finite())
                and -limit <= point <= limit for point, limit in zip(value, (180, 90))))


def gate_issue(coordinates: object, verified_on: object) -> str | None:
    if not _bounds(coordinates):
        return "surveyed_gate_invalid_coordinates"
    if not isinstance(verified_on, str):
        return "surveyed_gate_invalid_date"
    try:
        parse_iso_date(verified_on)
    except ValueError:
        return "surveyed_gate_invalid_date"
    return None


def _prices(prices) -> bool:
    low, modal, high = prices
    return all(isfinite(price) for price in prices) and 0 <= low <= modal <= high and modal >= 100


def _timestamp(value: str):
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError("Wire timestamp must be UTC")
    return parse_timestamp(value)


def _unique(items: list, key, path: str) -> dict:
    index = {key(item): item for item in items}
    _check(len(index) == len(items), path, "duplicate reference")
    return index


class _References:
    def __init__(self, files: Mapping[str, bytes], report: BundleReport):
        self.files = files
        self.report = report
        self.seen = {LATEST, HEALTH}
        self.pointer = decode(files[LATEST])
        self.release = self.pointer["releaseId"]
        self.base = self.pointer["basePath"]
        self.through = parse_iso_date(self.pointer["arrivalDate"])
        self.fetched = _timestamp(self.pointer["fetchedAt"])
        self.days = _unique(self.pointer["days"], lambda day: parse_iso_date(day["date"]), LATEST)
        self.catalogue = {}
        self.districts = {}
        self.states = {}
        self.rows_by_market = defaultdict(dict)
        self.own_markets = defaultdict(set)
        self.registry_district_owner = {}

    def read(self, path: str, **scope):
        full_path = self.base + path
        _check(full_path in self.files, path, "advertised file missing")
        _check(full_path not in self.seen, path, "file referenced twice")
        self.seen.add(full_path)
        data = decode(self.files[full_path])
        _check(data["schemaVersion"] == 2 and data["releaseId"] == self.release
               and all(data[field] == value for field, value in scope.items()), path, "wrong release or scope")
        return data

    def health(self, health: dict, path: str):
        _check(health["schemaVersion"] == 2 and health["lastComplete"] ==
               {key: self.pointer[key] for key in ("releaseId", "arrivalDate", "fetchedAt")},
               path, "health and pointer disagree")
        _timestamp(health["dueSlot"]["scheduledAt"])
        _check(health["dueSlot"]["status"] in ("pending", "ok", "late", "failed"), path, "invalid slot status")
        _unique(health["feeds"], lambda item: (item["source"], item["targetDate"]), path)
        _check(all(item["source"] in ("daily", "historical") and
                   item["status"] in ("awaiting_final", "ok", "empty", "partial", "failed", "unchanged") and
                   _timestamp(item["checkedAt"]).astimezone(IST).date() >= parse_iso_date(item["targetDate"])
                   for item in health["feeds"]), path, "invalid feed check")
        _check(len(set(health["incidents"])) == len(health["incidents"]) and
               all(ID.fullmatch(item) for item in health["incidents"]), path, "invalid incident list")

    def receipts(self, document: dict, path: str) -> list:
        receipts = document["receipts"]
        _unique(receipts, lambda receipt: receipt["id"], path)
        for receipt in receipts:
            day = parse_iso_date(receipt["date"])
            captured = _timestamp(receipt["fetchedAt"])
            _check(CHECKSUM.fullmatch(receipt["id"]) and day in self.days and
                   captured.astimezone(IST).date() >= day and captured <= self.fetched,
                   path, "receipt outside release days or capture clock")
            _check(receipt["source"] == "daily" or
                   (receipt["source"] == "historical" and self.days[day]["historicalReceiptId"] == receipt["id"]
                    and captured.astimezone(IST).date() > day
                    and captured <= _timestamp(self.days[day]["finalizedAt"])), path, "wrong final receipt")
        return receipts

    def rows(self, document: dict, path: str, markets: set) -> dict:
        receipts = self.receipts(document, path)
        rows = _unique(document["rows"], lambda row: tuple(row[:3]), path)
        result = {}
        _check(rows, path, "empty price shard")
        for lot, row in rows.items():
            market, variety, grade, low, modal, high, reference, flags = row
            _check(market in markets and variety.strip(LABEL_WHITESPACE) and grade.strip(LABEL_WHITESPACE)
                   and _prices((low, modal, high)) and type(reference) is int and 0 <= reference < len(receipts)
                   and isinstance(flags, list) and all(flag.strip(LABEL_WHITESPACE) for flag in flags),
                   path, "invalid price, lot or receipt reference")
            day = parse_iso_date(receipts[reference]["date"])
            _check(0 <= (self.through - day).days <= 7, path, "quote exceeds carry horizon")
            result[lot] = day
        return result

    def history(self, state: str, crop: str, refs: list, market_ids: set):
        directory = f"history/{state}/{crop}"
        by_part = defaultdict(list)
        previous = None
        splits = set()
        for first, end, part, split in refs:
            _check(first in market_ids and end in market_ids and first <= end and ID.fullmatch(part)
                   and part != "index" and (split is None or first == end), directory, "invalid history range")
            _check(previous is None or previous[1] < first or
                   (previous[0] == previous[1] == first and split is not None and previous[3] is not None),
                   directory, "overlapping history ranges")
            if by_part[part]:
                _check(split and by_part[part][-1][0] == first and by_part[part][-1][2],
                       directory, "invalid repeated history part")
            if split:
                key = first, *split
                _check(key not in splits, directory, "duplicate history split lot")
                splits.add(key)
            by_part[part].append((first, end, split))
            previous = first, end, part, split
        seen = set()
        for part, ranges in by_part.items():
            path = f"{directory}/{part}.json"
            data = self.read(path, stateId=state, cropId=crop, partId=part)
            receipts = self.receipts(data, path)
            lots = _unique(data["lots"], lambda item: (item["marketId"], item["variety"], item["grade"]), path)
            packed_markets = {lot[0] for lot in lots}
            _check(lots and not (seen & lots.keys()), path, "empty or duplicated history series")
            _check(all((first, *split) in lots if split else first in packed_markets and end in packed_markets
                       for first, end, split in ranges), path, "history part lacks advertised market or lot")
            for lot, series in lots.items():
                _check(lot[0] in market_ids and any(first <= lot[0] <= end and (not split or lot[1:] == tuple(split))
                                                    for first, end, split in ranges), path, "history lot outside part range")
                previous_offset = -1
                _check(series["points"], path, "empty history series")
                for offset, low, modal, high, receipt in series["points"]:
                    _check(type(offset) is int and previous_offset < offset <= 29 and _prices((low, modal, high))
                           and type(receipt) is int and 0 <= receipt < len(receipts)
                           and receipts[receipt]["date"] == str(self.through + timedelta(days=offset - 29)),
                           path, "invalid history point or receipt reference")
                    previous_offset = offset
            seen.update(lots)

    def gross(self, state: str, source_labels: set, comparison_markets: set):
        index = f"gross/{state}/index.json"
        document = self.read(index, stateId=state)
        crops, roster = document["crops"], document["marketIds"]
        _check(crops and roster and len(set(roster)) == len(roster) and
               all(ID.fullmatch(key) for key in roster), index, "invalid gross index market dictionary")
        used = set()
        for crop, item in _unique(crops, lambda crop: crop["id"], index).items():
            _check(ID.fullmatch(crop) and ID.fullmatch(item["category"]) and item["parts"], index, "invalid gross crop")
            lots = set()
            for part_id, part in _unique(item["parts"], lambda part: part["id"], index).items():
                path = f"gross/{state}/{crop}/{part_id}.json"
                _check(ID.fullmatch(part_id), path, "invalid part ID")
                refs = part["marketRefs"]
                _check(refs and all(type(ref) is int and 0 <= ref < len(roster) for ref in refs)
                       and len(set(refs)) == len(refs), index, "invalid gross index market reference")
                used.update(refs)
                data = self.read(path, stateId=state, cropId=crop, partId=part_id)
                markets = _unique(data["markets"], lambda market: market["id"], path)
                _check(markets and markets.keys() == {roster[ref] for ref in refs}
                       and not (markets.keys() & comparison_markets),
                       path, "gross part market roster mismatch")
                for market in markets.values():
                    district = market["districtId"]
                    _check((district is None or self.registry_district_owner.get(district) == state)
                           and (district is None) == (market["reason"] == "district_unknown")
                           and market["reason"] in ("district_unknown", "channel_unverified", "comparison_unavailable")
                           and market["sourceTuple"][0] in source_labels and
                           market["channel"] in (None, "wholesale", "other"), path, "invalid gross market")
                rows = self.rows(data, path, set(markets))
                _check({lot[0] for lot in rows} == markets.keys() and not lots.intersection(rows),
                       path, "missing market or repeated gross lot")
                lots.update(rows)
        _check(len(used) == len(roster), index, "unreferenced gross index market")

    def state_prices(self, state_id: str, state: dict):
        path = f"states/{state_id}.json"
        roster = set(state["marketIds"])
        crops = _unique(state["crops"], lambda item: item["id"], path)
        _check(len(roster) == len(state["marketIds"]) and
               list(crops.values()) == sorted(crops.values(), key=lambda c: (-c["reportingMarkets"], c["id"])),
               path, "invalid market roster or crop order")
        source_labels = set(self.catalogue[state_id]["sourceLabels"])
        flags = self.catalogue[state_id]
        _check(flags["hasComparison"] == any(crop["hasQuotes"] for crop in crops.values()) and not flags["hasPolygons"],
               path, "catalogue availability mismatch")
        for crop, data in crops.items():
            _check(ID.fullmatch(crop) and ID.fullmatch(data["category"]) and 0 <= data["reportingMarkets"] <= len(roster)
                   and not (data["hasQuotes"] and data["hasHistoryDirectory"]), path, "invalid state crop")
            if data["hasQuotes"]:
                quote_path = f"quotes/{state_id}/{crop}.json"
                quotes = self.read(quote_path, stateId=state_id, cropId=crop)
                by_market = defaultdict(dict)
                for lot, day in self.rows(quotes, quote_path, roster).items():
                    by_market[lot[0]][lot] = day
                self.rows_by_market[state_id][crop] = by_market
                self.history(state_id, crop, quotes["history"], roster)
            if data["hasHistoryDirectory"]:
                directory = f"history/{state_id}/{crop}/index.json"
                refs = self.read(directory, stateId=state_id, cropId=crop)["parts"]
                _check(refs, directory, "empty history directory")
                self.history(state_id, crop, refs, roster)
        health_path = f"health/{state_id}.json"
        health = self.read(health_path, stateId=state_id)
        _unique(health["crops"], lambda item: item["cropId"], health_path)
        _unique(health["exclusions"], lambda item: (item["sourceLabel"], item["reason"]), health_path)
        _check(all(row["cropId"] in crops and 0 <= row["reportingMarkets"] <= min(health["reportingMarkets"], row["rows"])
                   for row in health["crops"]) and all(ID.fullmatch(item["reason"]) and item["rows"] > 0
                                                      for item in health["exclusions"]), health_path, "invalid state health")
        dropped_gates = health.get("droppedGates", 0)
        _check(type(dropped_gates) is int and dropped_gates >= 0, health_path, "invalid dropped gate count")
        if flags["hasGross"]:
            self.gross(state_id, source_labels, roster)
        return health["reportingMarkets"]

    def district(self, state_id: str, state: dict, district_id: str):
        path = f"districts/{district_id}.json"
        district = self.read(path, stateId=state_id, districtId=district_id)
        self.districts[district_id] = district
        if "anchorSource" in district:
            _check(district["anchorSource"] in ("nominatim", "osm") and district["anchor"] is not None,
                   path, "invalid OSM anchor provenance")
        neighbours = set(district["neighbourIds"])
        _check(len(neighbours) == len(district["neighbourIds"]) and district_id not in neighbours
               and all(self.registry_district_owner.get(key) == state_id for key in neighbours)
               and (not neighbours or district["anchor"] is not None), path, "invalid neighbour reference")
        market_ids = set(state["marketIds"])
        source_labels = self.catalogue[state_id]["sourceLabels"]
        crops = {item["id"] for item in state["crops"]}
        markets = _unique(district["markets"], lambda market: market["id"], path)
        routes = _unique(district["routes"], lambda route: route["marketId"], path)
        _check(routes.keys() == markets.keys() and not district["validatedRoutes"], path, "invalid route roster")
        candidates = defaultdict(set)
        for key, market in markets.items():
            dest = market["displayDistrictId"]
            _check(key in market_ids and (dest == district_id or dest in neighbours) and market["channel"] == "wholesale"
                   and market["sourceTuple"][0] in source_labels and set(market["cropIds"]) <= crops
                   and len(set(market["cropIds"])) == len(market["cropIds"])
                   and (market["feePct"] is None or 0 <= market["feePct"] <= 100 and market["feeSource"]
                        and parse_iso_date(market["feeAsOf"])), path, "invalid local market or fee")
            _check((market["gate"] is None and market["verifiedOn"] is None) or
                   gate_issue(market["gate"], market["verifiedOn"]) is None, path, "invalid surveyed gate")
            if dest == district_id:
                self.own_markets[state_id].add(key)
            for crop in market["cropIds"]:
                candidates[crop].add(key)
            route = routes[key]
            distance = route["oneWayKm"]
            _check((route["method"] == "unknown" and distance is None and route["reason"]) or
                   (route["method"] in ("estimated", "road") and distance is not None and distance >= 0
                    and district["anchor"] is not None and route["asOf"] and route["source"]
                    and route["destinationMethod"] in ("osm_market", "osm_town", "district_fallback", "field_verified")
                    and (route["destinationMethod"] != "district_fallback" or distance >= 1 and dest != district_id)),
                   path, "invalid route distance or provenance")
        availability = _unique(district["availability"], lambda item: item["cropId"], path)
        _check(availability.keys() == candidates.keys(), path, "availability must match local crop membership")
        journeys = [self.report.first_comparison(self.base, state_id, district_id)]
        for crop, item in availability.items():
            last = parse_iso_date(item["lastQuoteDate"]) if item["lastQuoteDate"] else None
            by_market = self.rows_by_market[state_id].get(crop, {})
            local = {lot: day for market in candidates[crop] for lot, day in by_market.get(market, {}).items()}
            counts = Counter((lot[1:], day) for lot, day in local.items())
            comparable = {lot for (lot, _), count in counts.items() if count >= 2}
            fresh = sum(day == self.through for day in local.values())
            _check(item["fresh"] == fresh and item["carried"] == len(local) - fresh and
                   item["comparableLots"] == len(comparable) and (last is None or last <= self.through)
                   and (not local or max(local.values()) == last), path, "availability does not match actual quote rows")
            if local:
                journeys.append(self.report.first_comparison(self.base, state_id, district_id, crop))
        return journeys

    def validate(self):
        pointer = self.pointer
        _check(pointer["schemaVersion"] == 2 and CHECKSUM.fullmatch(self.release) and ID.fullmatch(pointer["configRevision"])
               and self.base == f"data/v2/r/{self.release}/" and pointer["cataloguePath"] == self.base + "catalogue.json",
               LATEST, "invalid pointer")
        _check(self.days and list(self.days) == sorted(self.days) and max(self.days) == self.through
               and min(self.days) >= self.through - timedelta(days=29) and self.fetched.astimezone(IST).date() >= self.through,
               LATEST, "invalid arrival horizon")
        for day, item in self.days.items():
            _check((item["dayStatus"] == "so_far" and item["historicalReceiptId"] is None and item["finalizedAt"] is None)
                   or (item["dayStatus"] == "final" and CHECKSUM.fullmatch(item["historicalReceiptId"])
                       and day < _timestamp(item["finalizedAt"]).astimezone(IST).date()
                       and _timestamp(item["finalizedAt"]) <= self.fetched), LATEST, "invalid day status")
        _check(self.read("manifest.json") == pointer, "manifest.json", "manifest and pointer disagree")
        _check(self.files[self.base + "manifest.json"] == self.files[LATEST], "manifest.json", "pointer bytes differ")
        self.health(decode(self.files[HEALTH]), HEALTH)
        release_health = self.read("health.json")
        self.health(release_health, "health.json")
        _check(release_health["days"] == pointer["days"], "health.json", "day summary differs")
        catalogue = self.read("catalogue.json", configRevision=pointer["configRevision"])
        self.catalogue = _unique(catalogue["states"], lambda item: item["id"], "catalogue.json")
        labels = [label for state in self.catalogue.values() for label in state["sourceLabels"]]
        _check(len(self.catalogue) == 36 and len(set(labels)) == len(labels) and
               len({state["lgdCode"] for state in self.catalogue.values()}) == 36 and
               all(ID.fullmatch(state["id"]) and state["lgdCode"].isascii() and state["lgdCode"].isdigit()
                   and 1 <= len(state["lgdCode"]) <= 3 and state["kind"] in ("state", "ut")
                   for state in self.catalogue.values()), "catalogue.json", "invalid national roster")
        for state_id in self.catalogue:
            path = f"states/{state_id}.json"
            state = unpack_state_index(self.read(path, stateId=state_id), roster_limit=FILE_LIMITS["states"][0])
            self.states[state_id] = state
            for district_id in _unique(state["districts"], lambda item: item["id"], path):
                _check(ID.fullmatch(district_id) and district_id not in self.registry_district_owner,
                       path, "duplicate or invalid district owner")
                self.registry_district_owner[district_id] = state_id
        reporting = []
        journeys = []
        for state_id, state in self.states.items():
            reporting.append(self.state_prices(state_id, state))
            for row in state["districts"]:
                journeys.extend(self.district(state_id, state, row["id"]))
            _check(self.own_markets[state_id] == set(state["marketIds"]), f"states/{state_id}.json",
                   "state roster does not match district market identities")
        for district_id, district in self.districts.items():
            _check(all(district_id in self.districts[other]["neighbourIds"] and
                       _bounds(self.districts[other]["anchor"]) and _bounds(district["anchor"]) and
                       haversine_km(district["anchor"], self.districts[other]["anchor"]) <= NEIGHBOUR_LIMIT_KM
                       for other in district["neighbourIds"]), f"districts/{district_id}.json", "invalid neighbour graph")
        _check(sum(reporting) == release_health["reportingMarkets"] and
               sum(bool(count) for count in reporting) == release_health["reportingStates"], "health.json", "totals differ")
        anchor_path = catalogue["anchorsPath"]
        _check(anchor_path == "geography/anchors.json", "catalogue.json", "invalid anchor reference")
        anchors = _unique(self.read(anchor_path)["districts"], lambda item: item["districtId"], anchor_path)
        expected = {key for key, district in self.districts.items() if district["anchor"] is not None}
        _check(anchors.keys() == expected and all(self.registry_district_owner[key] == item["stateId"] and
                   _bounds(item["anchor"]) and item["anchor"] == self.districts[key]["anchor"]
                   for key, item in anchors.items()), anchor_path, "anchor does not match district")
        unadvertised = self.files.keys() - self.seen
        _check(not unadvertised, min(unadvertised, default="release"), "unadvertised file")
        return journeys


def validate_bundle(files: Mapping[str, bytes], report: BundleReport | None = None) -> None:
    report = report or measure(files)
    errors = []
    for path, size in report.sizes.items():
        family = _family(path)
        raw, zipped = FILE_LIMITS.get(family, (None, None))
        if (raw is not None and size.raw_bytes > raw) or (zipped is not None and size.gzip_bytes > zipped):
            errors.append(f"{path}: {size.raw_bytes} raw / {size.gzip_bytes} gzip bytes "
                          f"exceed {raw} raw / {zipped} gzip limits")
    size = report.revision
    if size.files > REVISION_LIMIT.files or size.raw_bytes > REVISION_LIMIT.raw_bytes or size.gzip_bytes > REVISION_LIMIT.gzip_bytes:
        errors.append(f"immutable revision exceeds {REVISION_LIMIT.files} files / {REVISION_LIMIT.raw_bytes} raw / "
                      f"{REVISION_LIMIT.gzip_bytes} gzip limits")
    try:
        journeys = _References(files, report).validate()
        if journeys:
            largest = max(journeys, key=lambda journey: journey.sizes.gzip_bytes)
            if largest.sizes.files > 6 or largest.sizes.gzip_bytes > MAX_FIRST_COMPARISON:
                errors.append(f"{largest.state_id}/{largest.district_id}/{largest.crop_id}: first comparison "
                              f"{largest.sizes.files} files / {largest.sizes.gzip_bytes} gzip bytes "
                              f"exceeds 6 files / {MAX_FIRST_COMPARISON} gzip bytes")
    except (ValueError, KeyError, IndexError, TypeError, OverflowError, AttributeError) as error:
        errors.append(str(error))
    if errors:
        raise BundleError("\n".join([*errors, report.summary()]))
