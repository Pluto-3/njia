import httpx

from app.core.config import settings
from app.services.geo import check_snap

RATE = 22


class OsrmUnavailable(Exception):
    pass


def to_edges(route: dict) -> list[dict]:
    points = route["geometry"]["coordinates"]
    leg = route["legs"][0]
    distances = leg["annotation"]["distance"]
    weights = leg["annotation"]["weight"]
    if not len(points) - 1 == len(distances) == len(weights):
        raise ValueError("route geometry and annotations do not line up")

    names: list[tuple[str | None, str | None]] = []
    for step in leg["steps"]:
        segments = len(step["geometry"]["coordinates"]) - 1
        if step["distance"] > 0:
            names += [(step.get("name") or step.get("ref") or None, step.get("pronunciation") or None)] * segments
    names += [(None, None)] * (len(distances) - len(names))

    edges = []
    quality = 0.5
    for point, metres, weight, (name, name_sw) in zip(points, distances, weights, names):
        if metres >= 1 and weight > 0:
            quality = max(0.0, min(1.0, metres / (RATE * weight)))
        edges.append(
            {
                "lat": point[1],
                "lng": point[0],
                "name": name or "Unnamed Road",
                "name_sw": name_sw,
                "quality": quality,
                "length_m": metres,
            }
        )
    return edges


async def routes(
    origin_lng: float, origin_lat: float, dest_lng: float, dest_lat: float, alternatives: int = 0
) -> list[list[dict]]:
    """The best route first, then up to `alternatives` others the engine finds worth taking."""
    url = f"{settings.OSRM_URL}/route/v1/driving/{origin_lng},{origin_lat};{dest_lng},{dest_lat}"
    params = {"geometries": "geojson", "overview": "full", "steps": "true", "annotations": "distance,weight",
              "alternatives": str(alternatives) if alternatives else "false"}
    try:
        async with httpx.AsyncClient(timeout=settings.OSRM_TIMEOUT_SECONDS) as client:
            r = await client.get(url, params=params)
        body = r.json()
        code = body["code"]
        if code in ("NoRoute", "NoSegment"):
            return []
        if code != "Ok":
            raise OsrmUnavailable(f"{code}: {body.get('message', '')}")
        snaps = [w["distance"] for w in body["waypoints"]]
        found = [to_edges(r) for r in body["routes"]]
        if not found:
            raise ValueError("no routes in an Ok answer")
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as e:
        raise OsrmUnavailable(repr(e)) from e
    for side, metres in zip(("origin", "destination"), snaps):
        check_snap(side, metres / 1000)
    return found[: alternatives + 1]
