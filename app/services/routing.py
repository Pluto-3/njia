from sqlalchemy.ext.asyncio import AsyncSession
from app.schemas.route import RouteRequest, RouteOption, RiskFlag, SeasonInfo
from datetime import date


async def compute(db: AsyncSession, req: RouteRequest) -> tuple[RouteOption, list[RouteOption]]:
    # TODO: geocode origin/destination, run pgRouting query with quality-weighted edges
    raise NotImplementedError("Routing engine not yet implemented")


async def get_risks(db: AsyncSession, route: RouteOption, departure: date) -> list[RiskFlag]:
    # TODO: cross-reference route waypoints against flood/risk zone table
    return []


async def get_season(departure: date) -> SeasonInfo:
    month = departure.month
    # Tanzania: long rains Mar–May, short rains Oct–Dec, dry Jun–Sep and Jan–Feb
    if month in (3, 4, 5):
        return SeasonInfo(name="Long Rains", risk_level="high")
    elif month in (10, 11, 12):
        return SeasonInfo(name="Short Rains", risk_level="moderate")
    else:
        return SeasonInfo(name="Dry Season", risk_level="low")
