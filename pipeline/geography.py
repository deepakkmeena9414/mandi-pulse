"""Deterministic geography calculations for district-centre estimates."""

import math
from collections.abc import Sequence
from decimal import Decimal

EARTH_RADIUS_KM = 6371.0088
NEIGHBOUR_LIMIT_KM = 90
MARKET_REVIEW_LIMIT_KM = 60
ROAD_DISTANCE_FACTOR = 1.3

Coordinates = Sequence[float | Decimal]


def haversine_km(origin: Coordinates, destination: Coordinates) -> float:
    """Measure great-circle distance between two [longitude, latitude] points."""
    lon1, lat1 = map(math.radians, origin)
    lon2, lat2 = map(math.radians, destination)
    a = math.sin((lat2 - lat1) / 2) ** 2
    a += math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(min(1, a)))


def estimated_road_km(origin: Coordinates, destination: Coordinates) -> int:
    return math.floor(haversine_km(origin, destination) * ROAD_DISTANCE_FACTOR + 0.5)


def district_neighbours(districts: dict[str, dict]) -> dict[str, list[str]]:
    """Return same-state districts within 90 km of each resolved anchor."""
    anchored = {key: district for key, district in districts.items() if district["anchor"] is not None}
    return {
        key: sorted(
            other_id for other_id, other in anchored.items()
            if key in anchored and key != other_id and other["stateId"] == district["stateId"]
            and haversine_km(district["anchor"], other["anchor"]) <= NEIGHBOUR_LIMIT_KM
        )
        for key, district in districts.items()
    }


ROUTE_POINT_LABELS = {
    "osm_market": "OpenStreetMap market",
    "osm_town": "OpenStreetMap town centre",
    "district_fallback": "destination district centre fallback",
}


def district_route(district: dict, market: dict) -> dict:
    """Describe a district-anchor estimate and the precision of its endpoint."""
    origin, destination = district["anchor"], market.get("routePoint")
    if origin is None or destination is None:
        return {"marketId": market["id"], "oneWayKm": None, "method": "unknown",
                "asOf": None, "reason": "coordinates_unavailable"}
    method = market["method"]
    return {
        "marketId": market["id"], "oneWayKm": estimated_road_km(origin, destination),
        "method": "estimated", "asOf": max(district["fetchedOn"], market["routePointFetchedOn"]),
        "source": f"Great-circle distance × {ROAD_DISTANCE_FACTOR} to {ROUTE_POINT_LABELS[method]}",
        "destinationMethod": method,
    }
