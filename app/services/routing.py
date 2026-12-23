from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text, bindparam, BigInteger
from app.core.config import settings
from app.schemas.route import RouteRequest, RouteOption, Waypoint, RiskFlag, SeasonInfo
from app.services import osrm
from datetime import date
import logging
import httpx

logger = logging.getLogger(__name__)


async def geocode(place: str) -> tuple[float, float]:
    """Resolve place name to (lng, lat) using Nominatim."""
    async with httpx.AsyncClient() as client:
        r = await client.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": place, "format": "json", "limit": 1},
            headers={"User-Agent": "Njia-RoutingEngine/1.0"},
            timeout=10,
        )
        r.raise_for_status()
        results = r.json()
        if not results:
            raise ValueError(f"Could not geocode: {place!r}")
        return float(results[0]["lon"]), float(results[0]["lat"])


async def _nearest_vertex(
    db: AsyncSession, lng: float, lat: float, tarmac_only: bool = False
) -> tuple[int, float, float]:
    # tarmac_vertices is precomputed (data/pipeline/06_tarmac_vertices.sql) —
    # only ~13.4% of vertices touch a tarmac edge, so this table lets the
    # hierarchical router snap onto the fast backbone without scanning
    # road_edges_vertices_pgr and filtering per request.
    table = "tarmac_vertices" if tarmac_only else "road_edges_vertices_pgr"
    row = await db.execute(
        text(f"""
            SELECT id, ST_X(the_geom) AS lng, ST_Y(the_geom) AS lat
            FROM {table}
            ORDER BY the_geom <-> ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)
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
                 WHERE cost > 0 {type_filter} AND geom && {envelope}',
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
    end_node, end_lng, end_lat = await _nearest_vertex(db, dest_lng, dest_lat)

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

    month = departure.month
    points_wkt = ", ".join(
        f"ST_SetSRID(ST_MakePoint({w.lng}, {w.lat}), 4326)"
        for w in route.waypoints[:50]
    )
    rows = await db.execute(
        text(f"""
            SELECT DISTINCT rz.name, rz.risk_type, rz.severity
            FROM risk_zones rz
            WHERE :month = ANY(rz.active_months)
              AND ST_DWithin(
                  rz.geom::geography,
                  ST_Union(ARRAY[{points_wkt}])::geography,
                  5000
              )
        """),
        {"month": month},
    )
    return [
        RiskFlag(segment=row.name, type=row.risk_type, severity=row.severity)
        for row in rows.fetchall()
    ]


async def get_season(departure: date) -> SeasonInfo:
    month = departure.month
    if month in (3, 4, 5):
        return SeasonInfo(name="Long Rains (Masika)", risk_level="high")
    elif month in (10, 11, 12):
        return SeasonInfo(name="Short Rains (Vuli)", risk_level="moderate")
    elif month in (6, 7, 8, 9):
        return SeasonInfo(name="Dry Season (Kiangazi)", risk_level="low")
    else:
        return SeasonInfo(name="Dry Season (Kipupwe)", risk_level="low")
