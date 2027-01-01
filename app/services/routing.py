from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text, bindparam, BigInteger
from app.core.config import settings
from app.schemas.route import RouteRequest, RouteOption, Waypoint, RiskFlag, SeasonInfo
from app.services import osrm
from app.services.geo import haversine_km, route_wkt
from app.services.season import season_for
from datetime import date
import logging
import httpx

logger = logging.getLogger(__name__)

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"


class GeocodingUnavailable(Exception):
    """The geocoding service failed (network error, timeout, non-2xx or a
    malformed body). Distinct from ValueError, which means the place itself
    couldn't be resolved — that's the caller's input, this is ours/upstream."""


async def geocode(place: str, client: httpx.AsyncClient | None = None) -> tuple[float, float]:
    """Resolve place name to (lng, lat) using Nominatim."""
    owns_client = client is None
    client = client or httpx.AsyncClient()
    try:
        r = await client.get(
            NOMINATIM_URL,
            params={"q": place, "format": "json", "limit": 1},
            headers={"User-Agent": "Njia-RoutingEngine/1.0"},
            timeout=10,
        )
        r.raise_for_status()
        results = r.json()
    except (httpx.HTTPError, ValueError) as e:
        # httpx.HTTPError covers timeouts, connection errors and 4xx/5xx
        # (raise_for_status); ValueError covers a non-JSON body.
        raise GeocodingUnavailable(f"Geocoding service error for {place!r}: {e}") from e
    finally:
        if owns_client:
            await client.aclose()

    if not results:
        raise ValueError(f"Could not geocode: {place!r}")
    try:
        lng, lat = float(results[0]["lon"]), float(results[0]["lat"])
    except (KeyError, TypeError, ValueError, IndexError) as e:
        raise GeocodingUnavailable(f"Unexpected geocoding response for {place!r}") from e
    return lng, lat


# Two places closer than this are treated as the same place.
SAME_PLACE_KM = 0.1


def _check_snap(label: str, lng: float, lat: float, v_lng: float, v_lat: float) -> None:
    """pgRouting path: reject a point whose nearest road vertex is too far away.
    Without this a place outside the network (outside TZ/KE/UG, or a namesake
    abroad) is silently snapped to whatever vertex is closest, possibly hundreds
    of km off, and the route is returned as if it went there. OSRM does the same
    check with its own snap distances (osrm.route), against the same setting."""
    dist = haversine_km(lng, lat, v_lng, v_lat)
    if dist > settings.MAX_SNAP_KM:
        raise ValueError(
            f"{label} is too far from the road network: {dist:.0f} km to the nearest "
            f"road (limit {settings.MAX_SNAP_KM:g} km). Njia currently covers "
            f"Tanzania, Kenya and Uganda."
        )


async def _nearest_vertex(
    db: AsyncSession, lng: float, lat: float, tarmac_only: bool = False
) -> tuple[int, float, float]:
    # tarmac_vertices is precomputed (data/pipeline/06_tarmac_vertices.sql) —
    # only ~13.4% of vertices touch a tarmac edge, so this table lets the
    # hierarchical router snap onto the fast backbone without scanning
    # road_edges_vertices_pgr and filtering per request.
    table = "tarmac_vertices" if tarmac_only else "road_edges_vertices_pgr"
    # _run_dijkstra skips 'impassable' edges, so a vertex touched only by them
    # is a dead end: snapping to it would strand the route. tarmac_vertices only
    # holds vertices of 'tarmac' edges, so it needs no filter.
    routable = "" if tarmac_only else """
            WHERE EXISTS (SELECT 1 FROM road_edges e WHERE e.source = v.id
                          AND e.road_type IS DISTINCT FROM 'impassable')
               OR EXISTS (SELECT 1 FROM road_edges e WHERE e.target = v.id
                          AND e.road_type IS DISTINCT FROM 'impassable')"""
    row = await db.execute(
        text(f"""
            SELECT v.id, ST_X(v.the_geom) AS lng, ST_Y(v.the_geom) AS lat
            FROM {table} v{routable}
            ORDER BY v.the_geom <-> ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)
            LIMIT 1
        """),
        {"lng": lng, "lat": lat},
    )
    result = row.fetchone()
    if not result:
        raise ValueError("No road network vertices found near coordinates.")
    return result.id, result.lng, result.lat


async def _run_dijkstra(
    db: AsyncSession,
    start_node: int,
    end_node: int,
    origin_lng: float,
    origin_lat: float,
    dest_lng: float,
    dest_lat: float,
    road_type: str | None = None,
    min_padding: float = 1.0,
) -> list[dict]:
    # pgr_dijkstra's edges_sql loads its ENTIRE result set into memory to build
    # the routing graph — with no bounding box, that's all 19.9M rows on every
    # call (~40s, and enough to get the query OOM-killed under test). Scoping
    # to a padded envelope around origin/destination keeps it to the relevant
    # region. Padding is a heuristic (25% of the leg's span, min_padding floor)
    # to allow for real detours around lakes/parks/missing roads — may need
    # tuning against real corridors. min_padding is lower for short local legs
    # (hierarchical routing) than the long-haul default, since a 1-degree floor
    # would blow up what's meant to be a small last-mile hop.
    padding = max(min_padding, 0.25 * max(abs(dest_lng - origin_lng), abs(dest_lat - origin_lat)))
    min_lng, max_lng = sorted((origin_lng, dest_lng))
    min_lat, max_lat = sorted((origin_lat, dest_lat))
    envelope = (
        f"ST_MakeEnvelope({min_lng - padding}, {min_lat - padding}, "
        f"{max_lng + padding}, {max_lat + padding}, 4326)"
    )
    # road_type is only ever passed as a hardcoded literal from within this
    # module (e.g. "tarmac"), never user input — safe to interpolate directly.
    # Quotes are doubled ('' not ") since this sits inside pgr_dijkstra's own
    # single-quoted edges_sql string argument, not the outer query.
    type_filter = f"AND road_type = ''{road_type}''" if road_type else ""

    # The 'impassable' clause in edges_sql below: 04_classify.sql marks
    # quality-0 segments 'impassable', but 05_topology.sql still gives them a
    # finite cost (length / 0.01), so without it they stay routable, just
    # penalised.
    rows = await db.execute(
        text(f"""
            SELECT
                w.id AS id,
                ST_X(ST_StartPoint(w.geom)) AS lng,
                ST_Y(ST_StartPoint(w.geom)) AS lat,
                COALESCE(w.name, 'Unnamed Road') AS name,
                w.name_sw,
                COALESCE(w.quality, 0.5) AS quality,
                w.length_m
            FROM pgr_dijkstra(
                'SELECT id, source, target, cost, reverse_cost FROM road_edges
                 WHERE cost > 0 AND road_type IS DISTINCT FROM ''impassable''
                   {type_filter} AND geom && {envelope}',
                :start, :end, directed := false
            ) d
            JOIN road_edges w ON w.id = d.edge
            WHERE d.edge > 0
            ORDER BY d.path_seq
        """).bindparams(
            bindparam("start", type_=BigInteger),
            bindparam("end", type_=BigInteger),
        ),
        {"start": start_node, "end": end_node},
    )
    return [dict(row._mapping) for row in rows.fetchall()]


async def _try_hierarchical_route(
    db: AsyncSession,
    start_node: int,
    start_lng: float,
    start_lat: float,
    end_node: int,
    end_lng: float,
    end_lat: float,
) -> list[dict]:
    """Fast path: local leg(s) onto the tarmac backbone + a tarmac-only
    long-haul leg. Returns [] on any failure so compute() can fall back to
    the slower but proven full-graph search."""
    try:
        tarmac_start, ts_lng, ts_lat = await _nearest_vertex(
            db, start_lng, start_lat, tarmac_only=True
        )
        tarmac_end, te_lng, te_lat = await _nearest_vertex(
            db, end_lng, end_lat, tarmac_only=True
        )
    except ValueError:
        return []

    edges: list[dict] = []

    if start_node != tarmac_start:
        leg = await _run_dijkstra(
            db, start_node, tarmac_start, start_lng, start_lat, ts_lng, ts_lat,
            min_padding=0.2,
        )
        if not leg:
            return []
        edges.extend(leg)

    highway = await _run_dijkstra(
        db, tarmac_start, tarmac_end, ts_lng, ts_lat, te_lng, te_lat,
        road_type="tarmac",
    )
    if not highway:
        return []
    edges.extend(highway)

    if end_node != tarmac_end:
        leg = await _run_dijkstra(
            db, tarmac_end, end_node, te_lng, te_lat, end_lng, end_lat,
            min_padding=0.2,
        )
        if not leg:
            return []
        edges.extend(leg)

    return edges


async def _pgrouting_route(
    db: AsyncSession, origin_lng: float, origin_lat: float, dest_lng: float, dest_lat: float
) -> list[dict]:
    start_node, start_lng, start_lat = await _nearest_vertex(db, origin_lng, origin_lat)
    _check_snap("Origin", origin_lng, origin_lat, start_lng, start_lat)
    end_node, end_lng, end_lat = await _nearest_vertex(db, dest_lng, dest_lat)
    _check_snap("Destination", dest_lng, dest_lat, end_lng, end_lat)

    if start_node == end_node:
        # pgr_dijkstra returns no rows for start == end, which used to surface
        # as a misleading "No route found".
        raise ValueError(
            "Origin and destination resolve to the same point on the road network."
        )

    edges = await _try_hierarchical_route(
        db, start_node, start_lng, start_lat, end_node, end_lng, end_lat
    )
    if not edges:
        edges = await _run_dijkstra(
            db, start_node, end_node, origin_lng, origin_lat, dest_lng, dest_lat
        )
    return edges


async def find_edges(
    db: AsyncSession, origin_lng: float, origin_lat: float, dest_lng: float, dest_lat: float
) -> list[dict]:
    if settings.ROUTING_ENGINE == "osrm":
        try:
            return await osrm.route(origin_lng, origin_lat, dest_lng, dest_lat)
        except osrm.OsrmUnavailable as e:
            logger.warning("OSRM unavailable, using pgRouting: %s", e)
    return await _pgrouting_route(db, origin_lng, origin_lat, dest_lng, dest_lat)


async def compute(
    db: AsyncSession, req: RouteRequest
) -> tuple[RouteOption, list[RouteOption]]:
    origin_lng, origin_lat = await geocode(req.origin)
    dest_lng, dest_lat = await geocode(req.destination)
    # Engine-independent: two different names can geocode to one spot.
    if haversine_km(origin_lng, origin_lat, dest_lng, dest_lat) < SAME_PLACE_KM:
        raise ValueError("Origin and destination are the same place.")

    edges = await find_edges(db, origin_lng, origin_lat, dest_lng, dest_lat)
    if not edges:
        raise ValueError("No route found between the given points.")

    waypoints = [
        Waypoint(
            lat=e["lat"],
            lng=e["lng"],
            name=e["name"],
            name_sw=e["name_sw"],
            road_quality_score=round(float(e["quality"]), 2),
        )
        for e in edges
    ]
    distance_km = sum(e["length_m"] for e in edges) / 1000

    primary = RouteOption(
        waypoints=waypoints,
        distance_km=round(distance_km, 2),
        optimized_for="time",
    )
    return primary, []


async def get_risks(
    db: AsyncSession, route: RouteOption, departure: date
) -> list[RiskFlag]:
    if not route.waypoints:
        return []

    # The whole route, not a prefix: waypoints are one per edge (segment-level),
    # so the old [:50] cap covered only the first few km of a long-haul route
    # and missed every risk zone after that.
    wkt = route_wkt((w.lng, w.lat) for w in route.waypoints)
    rows = await db.execute(
        text("""
            SELECT DISTINCT rz.name, rz.risk_type, rz.severity
            FROM risk_zones rz
            WHERE :month = ANY(rz.active_months)
              AND ST_DWithin(
                  rz.geom::geography,
                  ST_GeomFromText(:wkt, 4326)::geography,
                  5000
              )
        """),
        {"month": departure.month, "wkt": wkt},
    )
    return [
        RiskFlag(segment=row.name, type=row.risk_type, severity=row.severity)
        for row in rows.fetchall()
    ]


async def get_season(departure: date) -> SeasonInfo:
    return season_for(departure)
