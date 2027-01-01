"""Routing service edge cases. Needs requirements.txt installed (httpx,
sqlalchemy, pydantic-settings, pytest-asyncio); DB access is faked."""
from datetime import date

import pytest

from app.core.config import Settings
from app.schemas.route import RouteOption, RouteRequest, Waypoint
from app.services import borders, routing
from app.services.places import Place
from tests.fakes import FakeDB, FakeResult, row


# --- compute -----------------------------------------------------------------

REQ = RouteRequest(origin="Dar es Salaam", destination="Dodoma", departure_date=date(2027, 7, 1))
EDGE = {"lng": 39.0, "lat": -6.5, "name": "A7", "name_sw": None, "quality": 0.9, "length_m": 1500.0}
DAR = (39.28, -6.79)
DODOMA = (35.74, -6.16)


def _patch(monkeypatch, places, vertices, hier=(EDGE,), full=(EDGE,)):
    """Fake geocode/_nearest_vertex and both pgRouting searches. Returns the
    list of calls made to each search so tests can check the fallback."""
    calls = {"hier": [], "full": []}

    async def fake_resolve(db, query, side, client=None):
        return Place(query, query, *places[query])

    async def fake_nearest(db, lng, lat, tarmac_only=False):
        return vertices[(lng, lat)]

    async def fake_hier(db, *args):
        calls["hier"].append(args)
        return list(hier)

    async def fake_full(db, *args, **kw):
        calls["full"].append(args)
        return list(full)

    monkeypatch.setattr(routing.settings, "ROUTING_ENGINE", "pgrouting")
    monkeypatch.setattr(routing.places, "resolve", fake_resolve)
    monkeypatch.setattr(routing, "today", lambda: date(2027, 1, 1))
    monkeypatch.setattr(routing, "_nearest_vertex", fake_nearest)
    monkeypatch.setattr(routing, "_try_hierarchical_route", fake_hier)
    monkeypatch.setattr(routing, "_run_dijkstra", fake_full)
    return calls


def _km_north(lng, lat, km):
    return lng, lat + km / 111.195  # 1 degree of latitude ~ 111.195 km


def _default_snap_limit(monkeypatch):
    monkeypatch.setattr(
        routing.settings, "MAX_SNAP_KM", Settings.model_fields["MAX_SNAP_KM"].default
    )


@pytest.mark.asyncio
async def test_compute_rejects_kigali(monkeypatch):
    _default_snap_limit(monkeypatch)
    kigali = (30.1140089, -1.9534357)
    _patch(
        monkeypatch,
        {"Dar es Salaam": DAR, "Dodoma": kigali},
        {DAR: (1, *DAR), kigali: (442275, 30.1027488, -1.6290307)},
    )
    with pytest.raises(ValueError, match="Destination is too far from the road network: 36 km.*'Dodoma' was read as Dodoma"):
        await routing.compute(FakeDB(), REQ)


@pytest.mark.asyncio
async def test_compute_rejects_destination_far_from_network(monkeypatch):
    # "Dodoma" is read as Paris; nearest vertex is in East Africa, ~6,100 km off
    _patch(
        monkeypatch,
        {"Dar es Salaam": DAR, "Dodoma": (2.35, 48.86)},
        {DAR: (1, *DAR), (2.35, 48.86): (2, 30.0, -1.0)},
    )
    with pytest.raises(ValueError, match="Destination is too far"):
        await routing.compute(FakeDB(), REQ)


@pytest.mark.asyncio
@pytest.mark.parametrize("km,ok", [(24.0, True), (26.0, False)])
async def test_compute_snap_limit_boundary_on_origin(monkeypatch, km, ok):
    _default_snap_limit(monkeypatch)
    vertex = _km_north(*DAR, km)
    _patch(
        monkeypatch,
        {"Dar es Salaam": DAR, "Dodoma": DODOMA},
        {DAR: (1, *vertex), DODOMA: (2, *DODOMA)},
    )
    if ok:
        primary = (await routing.compute(FakeDB(), REQ)).primary
        assert primary.distance_km == 1.5
    else:
        with pytest.raises(ValueError, match="Origin is too far.*'Dar es Salaam' was read as"):
            await routing.compute(FakeDB(), REQ)


@pytest.mark.asyncio
async def test_compute_same_geocoded_place_is_rejected_before_routing(monkeypatch):
    calls = _patch(
        monkeypatch,
        {"Dar es Salaam": DAR, "Dodoma": (39.2801, -6.7901)},  # ~15 m apart
        {DAR: (1, *DAR), (39.2801, -6.7901): (2, 39.2801, -6.7901)},
    )
    with pytest.raises(ValueError, match="same place"):
        await routing.compute(FakeDB(), REQ)
    assert calls == {"hier": [], "full": []}


@pytest.mark.asyncio
async def test_compute_same_vertex_gives_clear_error(monkeypatch):
    near = _km_north(*DAR, 0.5)  # 500 m apart, both snap to vertex 7
    _patch(
        monkeypatch,
        {"Dar es Salaam": DAR, "Dodoma": near},
        {DAR: (7, *DAR), near: (7, *DAR)},
    )
    with pytest.raises(ValueError, match="same point on the road network"):
        await routing.compute(FakeDB(), REQ)


@pytest.mark.asyncio
async def test_compute_happy_path_uses_hierarchical_only(monkeypatch):
    calls = _patch(
        monkeypatch,
        {"Dar es Salaam": DAR, "Dodoma": DODOMA},
        {DAR: (1, *DAR), DODOMA: (2, *DODOMA)},
    )
    plan = await routing.compute(FakeDB(), REQ)
    assert plan.primary.distance_km == 1.5 and plan.alternatives == []
    assert calls["hier"] == [(1, *DAR, 2, *DODOMA)] and calls["full"] == []


@pytest.mark.asyncio
async def test_compute_falls_back_to_full_search(monkeypatch):
    calls = _patch(
        monkeypatch,
        {"Dar es Salaam": DAR, "Dodoma": DODOMA},
        {DAR: (1, *DAR), DODOMA: (2, *DODOMA)},
        hier=(),
    )
    primary = (await routing.compute(FakeDB(), REQ)).primary
    assert primary.distance_km == 1.5
    # full search runs start->end node with the geocoded points for its envelope
    assert calls["full"] == [(1, 2, *DAR, *DODOMA)]


@pytest.mark.asyncio
async def test_compute_no_route_when_both_searches_empty(monkeypatch):
    _patch(
        monkeypatch,
        {"Dar es Salaam": DAR, "Dodoma": DODOMA},
        {DAR: (1, *DAR), DODOMA: (2, *DODOMA)},
        hier=(), full=(),
    )
    with pytest.raises(ValueError, match="No route found"):
        await routing.compute(FakeDB(), REQ)


# --- SQL built by the services ----------------------------------------------

def _route(n):
    return RouteOption(
        waypoints=[
            Waypoint(lat=-6.0, lng=30.0 + i * 0.01, name="r", road_quality_score=0.8)
            for i in range(n)
        ],
        distance_km=1.0,
        optimized_for="time",
    )


@pytest.mark.asyncio
async def test_get_risks_checks_the_whole_route_not_first_50_waypoints():
    db = FakeDB([FakeResult(rows=[])])
    await routing.get_risks(db, _route(120), date(2027, 4, 1))
    sql, params = db.calls[0]
    assert params["month"] == 4
    # the 120th waypoint (index 119) must be part of the geometry checked
    assert f"{30.0 + 119 * 0.01!r} -6.0" in params["wkt"]
    assert params["wkt"].count(",") == 119


@pytest.mark.asyncio
async def test_checkpoints_single_waypoint_route_uses_valid_geometry():
    db = FakeDB([FakeResult(rows=[])])
    await borders.get_for_route(db, _route(1))
    _, params = db.calls[0]
    assert params["wkt"] == "POINT(30.0 -6.0)"


@pytest.mark.asyncio
@pytest.mark.parametrize("road_type", [None, "tarmac"])
async def test_dijkstra_excludes_impassable_edges(road_type):
    db = FakeDB([FakeResult(rows=[])])
    await routing._run_dijkstra(db, 1, 2, 39.0, -6.0, 35.0, -6.0, road_type=road_type)
    sql, _ = db.calls[0]
    # the clause must sit inside pgr_dijkstra's quoted edges_sql argument
    edges_sql = sql.split("pgr_dijkstra(", 1)[1].split("',", 1)[0]
    assert "road_type IS DISTINCT FROM ''impassable''" in edges_sql


@pytest.mark.asyncio
async def test_nearest_vertex_only_snaps_to_routable_vertices():
    db = FakeDB([FakeResult(rows=[row(id=5, lng=39.0, lat=-6.0)])])
    assert await routing._nearest_vertex(db, 39.0, -6.0) == (5, 39.0, -6.0)
    sql, params = db.calls[0]
    assert "road_edges_vertices_pgr v" in sql and sql.count("IS DISTINCT FROM 'impassable'") == 2
    assert params == {"lng": 39.0, "lat": -6.0}


@pytest.mark.asyncio
async def test_nearest_vertex_no_rows_is_value_error():
    with pytest.raises(ValueError, match="No road network vertices"):
        await routing._nearest_vertex(FakeDB([FakeResult(rows=[])]), 39.0, -6.0, tarmac_only=True)
