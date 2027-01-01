import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.schemas.route import RouteRequest, RouteResponse
from app.core.auth import verify_api_key
from app.db.session import get_db
from app.services import routing, fuel, checkpoints as cp_service

router = APIRouter(tags=["routing"])
logger = logging.getLogger(__name__)


@router.post("/route", response_model=RouteResponse)
async def calculate_route(
    body: RouteRequest,
    db: AsyncSession = Depends(get_db),
    api_key: str = Depends(verify_api_key),
):
    try:
        primary, alternatives = await routing.compute(db, body)
    except routing.GeocodingUnavailable:
        # upstream (Nominatim) failure — not the caller's fault, and retryable
        logger.warning("Geocoding failed", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Geocoding service is unavailable. Please retry shortly.",
            headers={"Retry-After": "30"},
        )
    except ValueError as e:
        # geocode misses, no nearby vertex, or no route found — all user-input-shaped,
        # not server errors (e.g. the SRS's own example "Dar es Salaam Port, Tanzania"
        # doesn't resolve in Nominatim)
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
    estimates = await fuel.estimate(body.truck_class, primary)
    checkpoints_list = await cp_service.get_for_route(db, primary)
    risks = await routing.get_risks(db, primary, body.departure_date)
    season = await routing.get_season(body.departure_date)

    return RouteResponse(
        route=primary,
        alternatives=alternatives,
        estimates=estimates,
        checkpoints=checkpoints_list,
        risks=risks,
        season=season,
        meta={"data_freshness": "2026-06-01"},
    )
