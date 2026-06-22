from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from app.schemas.route import RouteOption, Checkpoint


async def get_for_route(db: AsyncSession, route: RouteOption) -> list[Checkpoint]:
    if not route.waypoints:
        return []

    # Build a linestring from route waypoints for spatial proximity check
    coords = ", ".join(f"{w.lng} {w.lat}" for w in route.waypoints)
    linestring_wkt = f"LINESTRING({coords})"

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
                15000  -- within 15km of route line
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
