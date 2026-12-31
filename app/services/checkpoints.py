from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from app.schemas.route import RouteOption, Checkpoint
from app.services.geo import route_wkt


async def get_for_route(db: AsyncSession, route: RouteOption) -> list[Checkpoint]:
    if not route.waypoints:
        return []

    # route_wkt yields a POINT for a one-waypoint route: a one-point
    # LINESTRING is invalid geometry and PostGIS errors on it.
    linestring_wkt = route_wkt((w.lng, w.lat) for w in route.waypoints)

    rows = await db.execute(
        text("""
            SELECT name, name_sw,
                   ST_X(location) AS lng,
                   ST_Y(location) AS lat,
                   avg_wait_hours,
                   notes
            FROM checkpoints
            WHERE ST_DWithin(
                location::geography,
                ST_GeomFromText(:wkt, 4326)::geography,
                15000
            )
            ORDER BY avg_wait_hours DESC
        """),
        {"wkt": linestring_wkt},
    )
    return [
        Checkpoint(
            name=row.name,
            lat=row.lat,
            lng=row.lng,
            avg_wait_hours=float(row.avg_wait_hours),
            note=row.notes,
        )
        for row in rows.fetchall()
    ]
