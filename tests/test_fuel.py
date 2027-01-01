"""Driving time, border waits and fuel."""
import pytest

from app.schemas.route import Checkpoint, RouteOption, Waypoint
from app.services.fuel import estimate


def _route(km, quality):
    return RouteOption(distance_km=km, optimized_for="time",
                       waypoints=[Waypoint(lat=0, lng=0, name="r", road_quality_score=quality)])


def _post(wait, crossed=True):
    return Checkpoint(name="p", lat=0, lng=0, avg_wait_hours=wait, crossed=crossed)


@pytest.mark.asyncio
@pytest.mark.parametrize("quality,hours,litres", [(1.0, 10.0, 304.0), (0.5, 16.0, 364.8), (0.0, 40.0, 425.6)])
async def test_worse_roads_take_longer_and_burn_more(quality, hours, litres):
    e = await estimate("semi", _route(800, quality), [])
    assert (e.transit_hours_min, e.transit_hours_max, e.fuel_litres) == (hours, pytest.approx(hours * 1.3), litres)


@pytest.mark.asyncio
async def test_only_borders_crossed_are_counted_and_unknown_waits_are_said():
    e = await estimate("semi", _route(800, 1.0), [_post(7), _post(None), _post(14, crossed=False), _post(4)])
    assert (e.border_wait_hours, e.border_waits_unknown, e.total_hours_min, e.total_hours_max) == (11, 1, 21, 24)
