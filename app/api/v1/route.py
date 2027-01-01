import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.schemas.route import AlternativeRoute, Notice, RoutePlace, RouteRequest, RouteResponse
from app.core.auth import verify_api_key
from app.db.session import get_db
from app.services import borders, fuel, routing
from app.services.messages import RouteProblem, say
from app.services.places import GeocodingUnavailable, Place

router = APIRouter(tags=["routing"])
logger = logging.getLogger(__name__)


@router.post("/route", response_model=RouteResponse)
async def calculate_route(
    body: RouteRequest,
    db: AsyncSession = Depends(get_db),
    api_key: str = Depends(verify_api_key),
):
    lang = body.language
    try:
        plan = await routing.compute(db, body)
    except GeocodingUnavailable:
        # upstream (Nominatim) failure — not the caller's fault, and retryable
        logger.warning("Geocoding failed", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=say("geocoder_down", lang),
            headers={"Retry-After": "30"},
        )
    except RouteProblem as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=e.text(lang))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))

    ends = {
        "starts_at": plan.origin.post, "ends_at": plan.destination.post,
        "starts_in": plan.origin.side_of_border, "ends_in": plan.destination.side_of_border,
    }
    checkpoints = await borders.get_for_route(db, plan.primary, lang, **ends)
    alternatives = []
    for option in plan.alternatives:
        posts = await borders.get_for_route(db, option, lang, **ends)
        alternatives.append(AlternativeRoute(
            **dict(option), checkpoints=posts, estimates=await fuel.estimate(body.truck_class, option, posts)
        ))

    notices = []
    if "cargo_type" in body.model_fields_set:
        notices.append(Notice(code="cargo_not_used", message=say("cargo_not_used", lang)))
    if body.alternatives and not alternatives:
        code = "no_alternatives" if plan.alternatives_checked else "alternatives_not_checked"
        notices.append(Notice(code=code, message=say(code, lang)))

    return RouteResponse(
        origin=_place(plan.origin, lang),
        destination=_place(plan.destination, lang),
        route=plan.primary,
        alternatives=alternatives,
        estimates=await fuel.estimate(body.truck_class, plan.primary, checkpoints),
        checkpoints=checkpoints,
        risks=await routing.get_risks(db, plan.primary, body.departure_date, lang),
        season=await routing.get_season(body.departure_date, lang),
        notices=notices,
        meta={"data_freshness": "2026-06-01"},
    )


def _place(place: Place, lang: str) -> RoutePlace:
    return RoutePlace(
        query=place.query, name=place.label(lang), lat=place.lat, lng=place.lng, notice=place.notice_text(lang)
    )
