"""Pure geometry helpers — no DB or HTTP imports, so they're unit-testable
without a running PostGIS."""
import math
from typing import Iterable

from app.core.config import settings
from app.services.messages import RouteProblem

EARTH_RADIUS_KM = 6371.0088


def haversine_km(lng1: float, lat1: float, lng2: float, lat2: float) -> float:
    """Great-circle distance in km between two (lng, lat) points."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = phi2 - phi1
    dlmb = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def _coord(value: float) -> str:
    v = float(value)
    if not math.isfinite(v):
        raise ValueError(f"Non-finite coordinate: {value!r}")
    return repr(v)


def route_wkt(points: Iterable[tuple[float, float]]) -> str | None:
    """WKT for a route given (lng, lat) points, in route order.

    PostGIS rejects a LINESTRING with fewer than two points, so a single-point
    route becomes a POINT. Returns None when there are no points. Every point is
    kept — callers must not truncate, or annotation silently misses the rest of
    the route.
    """
    coords = [f"{_coord(lng)} {_coord(lat)}" for lng, lat in points]
    if not coords:
        return None
    if len(coords) == 1:
        return f"POINT({coords[0]})"
    return f"LINESTRING({', '.join(coords)})"


def check_snap(side: str, km: float) -> None:
    """Reject a point whose nearest road is too far away. Without this a place
    outside the network is silently moved to whatever road is closest and the
    route is returned as if it went there. Both engines use it."""
    if km > settings.MAX_SNAP_KM:
        raise RouteProblem("too_far", side, km=f"{km:.0f}", limit=f"{settings.MAX_SNAP_KM:g}")
