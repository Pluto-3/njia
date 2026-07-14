from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text, bindparam, BigInteger
from app.schemas.route import RouteRequest, RouteOption, Waypoint, RiskFlag, SeasonInfo
from datetime import date
import httpx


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


async def _nearest_vertex(db: AsyncSession, lng: float, lat: float) -> int:
    row = await db.execute(
        text("""
            SELECT id FROM road_edges_vertices_pgr
            ORDER BY the_geom <-> ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)
            LIMIT 1
        """),
        {"lng": lng, "lat": lat},
    )
    result = row.fetchone()
    if not result:
        raise ValueError("No road network vertices found near coordinates.")
    return result[0]


async def _run_dijkstra(
    db: AsyncSession, start_node: int, end_node: int
) -> list[dict]:
    rows = await db.execute(
        text("""
            SELECT
                w.id AS id,
                ST_X(ST_StartPoint(w.geom)) AS lng,
                ST_Y(ST_StartPoint(w.geom)) AS lat,
                COALESCE(w.name, 'Unnamed Road') AS name,
                w.name_sw,
                COALESCE(w.quality, 0.5) AS quality,
                w.length_m
            FROM pgr_dijkstra(
                'SELECT id, source, target, cost, reverse_cost FROM road_edges WHERE cost > 0',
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


async def compute(
    db: AsyncSession, req: RouteRequest
) -> tuple[RouteOption, list[RouteOption]]:
    origin_lng, origin_lat = await geocode(req.origin)
    dest_lng, dest_lat = await geocode(req.destination)

    start_node = await _nearest_vertex(db, origin_lng, origin_lat)
    end_node = await _nearest_vertex(db, dest_lng, dest_lat)

    edges = await _run_dijkstra(db, start_node, end_node)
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
