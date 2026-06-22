from sqlalchemy.ext.asyncio import AsyncSession
from app.schemas.route import RouteOption, Checkpoint


async def get_for_route(db: AsyncSession, route: RouteOption) -> list[Checkpoint]:
    # TODO: query checkpoints table for any border crossings near route waypoints
    return []
