"""The 17 findings of the customer test of 1 January 2027, each replayed through
POST /v1/route. See njia-notes/customer_test_2027-01-01.md."""
import httpx
import pytest

from app.core.auth import verify_api_key
from app.core.config import settings
from app.db.session import get_db
from app.main import app
from app.services import routing
from tests import world


@pytest.fixture
def njia(monkeypatch):
    real = httpx.AsyncClient
    state = {"others": 0}

    async def db():
        yield world.WorldDB()

    def client(**kw):
        return real(**{"transport": world.transport(state["others"]), **kw})

    monkeypatch.setattr(httpx, "AsyncClient", client)
    monkeypatch.setattr(settings, "ROUTING_ENGINE", "osrm")
    monkeypatch.setattr(routing, "today", lambda: world.TODAY, raising=False)
    app.dependency_overrides[get_db] = db
    app.dependency_overrides[verify_api_key] = lambda: "free"

    async def ask(origin, destination, **more):
        state["others"] = more.pop("others", 0)
        body = {"origin": origin, "destination": destination, "departure_date": "2027-01-05", **more}
        async with real(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
            r = await c.post("/v1/route", json=body)
        return r.status_code, r.json()

    yield ask
    app.dependency_overrides.clear()


def _end(body):
    last = body["route"]["waypoints"][-1]
    return last["lng"], last["lat"]


def _near(point, lng, lat, km):
    return world._km(point, (lng, lat)) < km


@pytest.mark.asyncio
@pytest.mark.parametrize("town,lng,lat", [("Morogoro", 37.67, -6.82), ("Lindi", 39.71, -10.0)])
async def test_01_a_town_name_goes_to_the_town_not_the_middle_of_its_region(njia, town, lng, lat):
    status, body = await njia("Dar es Salaam", town)
    assert status == 200 and _near(_end(body), lng, lat, 15)


@pytest.mark.asyncio
async def test_02_rusumo_is_the_one_in_tanzania(njia):
    status, body = await njia("Dar es Salaam", "Rusumo")
    assert status == 200 and _near(_end(body), 30.81, -2.55, 30)
    assert "Tanzania" in body["destination"]["name"]


@pytest.mark.asyncio
async def test_03_only_borders_the_route_crosses_are_listed(njia):
    _, body = await njia("Dar es Salaam", "Hoima")
    assert [(c["name"], c["avg_wait_hours"]) for c in body["checkpoints"]] == [
        ("Tarakea / Loitokitok", None), ("Malaba", 7.0)]


@pytest.mark.asyncio
async def test_03_a_trip_inside_tanzania_lists_no_border(njia):
    _, body = await njia("Himo", "Bagamoyo")
    assert body["checkpoints"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["Kenya", "Lake Victoria"])
async def test_04_a_country_or_a_lake_is_not_a_destination(njia, name):
    status, body = await njia("Dodoma", name)
    assert status == 422 and "not a town" in body["detail"]


@pytest.mark.asyncio
async def test_05_tanga_and_same_are_found_in_tanzania(njia):
    status, body = await njia("Tanga", "Same")
    assert status == 200
    assert (body["origin"]["name"], body["destination"]["name"]) == ("Tanga, Tanzania", "Same, Tanzania")


@pytest.mark.asyncio
async def test_06_a_typo_names_the_bad_field_and_suggests_a_town(njia):
    status, body = await njia("Dodma", "Singida")
    assert status == 422
    assert body["detail"] == "Origin: could not find 'Dodma' in Tanzania, Kenya or Uganda. Did you mean Dodoma?"


@pytest.mark.asyncio
@pytest.mark.parametrize("name,outside", [("Kigali", "Rwanda"), ("Lusaka", "Zambia")])
async def test_06_a_big_city_abroad_is_named_not_swapped_for_a_local_village(njia, name, outside):
    status, body = await njia("Dar es Salaam", name)
    assert status == 422 and outside in body["detail"] and "outside the area" in body["detail"]


@pytest.mark.asyncio
@pytest.mark.parametrize("typed,found", [
    ("Iringa mjini", "Iringa, Tanzania"),
    ("Mpaka wa Tunduma", "Tunduma / Nakonde"),
    ("Dar es Salaam Port, Tanzania", "Dar es Salaam, Tanzania"),
])
async def test_07_kiswahili_and_port_names_are_found(njia, typed, found):
    status, body = await njia(typed, "Dodoma")
    assert status == 200 and body["origin"]["name"] == found


@pytest.mark.asyncio
async def test_08_border_waits_are_added_to_the_total(njia):
    _, body = await njia("Dar es Salaam", "Hoima")
    e = body["estimates"]
    assert e["border_wait_hours"] == 7.0 and e["border_waits_unknown"] == 1
    assert e["total_hours_min"] == pytest.approx(e["transit_hours_min"] + 7, abs=0.11)
    assert e["total_hours_max"] == pytest.approx(e["transit_hours_max"] + 7, abs=0.11)


@pytest.mark.asyncio
async def test_09_the_fastest_time_is_not_faster_than_the_truck(njia):
    _, body = await njia("Dar es Salaam", "Hoima")
    assert body["route"]["distance_km"] / body["estimates"]["transit_hours_min"] <= 80.5


@pytest.mark.asyncio
async def test_10_rain_gives_a_warning_that_no_time_was_added(njia):
    _, wet = await njia("Dodoma", "Singida", departure_date="2027-04-10")
    _, dry = await njia("Dodoma", "Singida", departure_date="2027-07-10")
    assert "does not add time for rain" in wet["season"]["warning"] and dry["season"]["warning"] is None
    assert wet["estimates"] == dry["estimates"]


@pytest.mark.asyncio
async def test_11_kiswahili_answers_are_in_kiswahili(njia):
    _, body = await njia("Dar es Salaam", "Hoima", language="sw", departure_date="2027-04-10")
    assert [c["name"] for c in body["checkpoints"]] == ["Mpaka wa Tarakea", "Mpaka wa Malaba"]
    assert body["season"]["name"].startswith("Masika") and "mvua" in body["season"]["warning"]
    status, body = await njia("Dodma", "Singida", language="sw")
    assert status == 422 and "haipatikani" in body["detail"]


@pytest.mark.asyncio
async def test_12_cargo_type_says_it_is_not_used(njia):
    _, body = await njia("Dodoma", "Singida", cargo_type="fuel")
    assert "cargo_not_used" in [n["code"] for n in body["notices"]]
    _, body = await njia("Dodoma", "Singida")
    assert "cargo_not_used" not in [n["code"] for n in body["notices"]]


@pytest.mark.asyncio
async def test_13_other_routes_are_returned_when_the_engine_has_them(njia):
    _, body = await njia("Dar es Salaam", "Arusha", alternatives=3, others=2)
    assert len(body["alternatives"]) == 2 and body["alternatives"][0]["estimates"]["total_hours_min"] > 0
    assert body["notices"] == []


@pytest.mark.asyncio
async def test_13_no_other_route_is_said_plainly(njia):
    _, body = await njia("Dar es Salaam", "Arusha", alternatives=3)
    assert body["alternatives"] == [] and [n["code"] for n in body["notices"]] == ["no_alternatives"]


@pytest.mark.asyncio
@pytest.mark.parametrize("day,ok", [
    ("2020-01-01", False), ("2026-12-31", False), ("2027-01-01", True), ("2028-01-01", True), ("2028-01-02", False),
    ("2099-04-01", False),
])
async def test_14_departure_must_be_today_or_within_a_year(njia, day, ok):
    status, body = await njia("Dodoma", "Singida", departure_date=day)
    assert status == (200 if ok else 422), body


@pytest.mark.asyncio
async def test_15_a_short_trip_does_not_take_zero_hours(njia):
    status, body = await njia("Kariakoo", "Kariakoo Market")
    assert status == 200 and body["estimates"]["transit_hours_min"] > 0


@pytest.mark.asyncio
async def test_16_a_blank_place_gets_a_plain_message(njia):
    status, body = await njia("   ", "Dodoma")
    assert status == 422 and body["detail"][0]["msg"] == "Type a place name, at least 2 letters."


@pytest.mark.asyncio
async def test_17_an_island_by_name_mentions_the_ferry(njia):
    status, body = await njia("Dar es Salaam", "Ukerewe")
    assert status == 422 and "island" in body["detail"] and "ferry" in body["detail"]


@pytest.mark.asyncio
async def test_17_an_island_town_mentions_the_ferry(njia, monkeypatch):
    real = world._route
    monkeypatch.setattr(world, "_route", lambda r, n: httpx.Response(400, json={"code": "NoRoute", "message": ""}))
    status, body = await njia("Dar es Salaam", "Zanzibar")
    monkeypatch.setattr(world, "_route", real)
    assert status == 422 and "ferry" in body["detail"]


@pytest.mark.asyncio
async def test_01_a_hamlet_far_away_does_not_replace_the_district_of_its_name(njia):
    status, body = await njia("Dodoma", "Kilwa")
    assert status == 200 and "Lindi" in body["destination"]["name"] and "district" in body["destination"]["notice"]


@pytest.mark.asyncio
@pytest.mark.parametrize("town,country", [("Bondo", "Kenya"), ("Sega", "Kenya"), ("Soni", "Tanzania"), ("Mansa", "")])
async def test_05_a_town_on_our_list_is_not_refused_for_a_village_abroad(njia, town, country):
    status, body = await njia("Dodoma", town)
    assert status == 200 and country in body["destination"]["name"]


@pytest.mark.asyncio
async def test_08_a_trip_to_a_named_border_post_has_no_wait_added(njia):
    for post in ("Mpaka wa Namanga", "Mpaka wa Tunduma"):
        _, body = await njia("Dodoma", post)
        assert body["estimates"]["border_wait_hours"] == 0
        assert body["checkpoints"][-1]["crossed"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize("more,word", [({"origin": "  "}, "Andika"), ({"origin": "dodoma"}, "tofauti"), ({"alternatives": 9}, "si sahihi")])
async def test_11_invalid_requests_are_answered_in_kiswahili(njia, more, word):
    fields = {"origin": "Kampala", "language": "sw", **more}
    status, body = await njia(fields.pop("origin"), "Dodoma", **fields)
    assert status == 422 and word in body["detail"][0]["msg"]


@pytest.mark.asyncio
async def test_11_risks_are_named_in_kiswahili():
    from tests.fakes import FakeDB, FakeResult, row
    from app.schemas.route import RouteOption, Waypoint
    route = RouteOption(distance_km=1, optimized_for="time", waypoints=[Waypoint(lat=0, lng=0, name="r", road_quality_score=1)])
    for lang, name in (("sw", "Mizani"), ("en", "Scale")):
        zone = FakeDB([FakeResult([row(name="Scale", name_sw="Mizani", risk_type="weighbridge", severity="low")])])
        assert (await routing.get_risks(zone, route, world.TODAY, lang))[0].segment == name


@pytest.mark.asyncio
async def test_13_each_other_route_has_its_own_borders_times_and_language(njia, monkeypatch):
    real = world._osrm_route
    made = []

    def second_is_the_trip_inside_tanzania(points):
        made.append(points)
        return real(points if len(made) == 1 else [p[:2] for p in world.ROUTES["Himo to Bagamoyo"]])

    monkeypatch.setattr(world, "_route", lambda r, n: httpx.Response(200, json={
        "code": "Ok", "waypoints": [{"distance": 5}] * 2,
        "routes": [second_is_the_trip_inside_tanzania([p[:2] for p in world.ROUTES["Dar es Salaam to Hoima"]]) for _ in "ab"]}))
    _, body = await njia("Dar es Salaam", "Hoima", language="sw")
    (other,) = body["alternatives"]
    assert [c["name"] for c in body["checkpoints"]] == ["Mpaka wa Tarakea", "Mpaka wa Malaba"]
    assert other["checkpoints"] == [] and other["estimates"]["border_wait_hours"] == 0
    assert other["estimates"]["transit_hours_min"] < body["estimates"]["transit_hours_min"]


@pytest.mark.asyncio
async def test_13_and_17_the_backup_engine_does_not_claim_what_it_cannot_know(njia, monkeypatch):
    edge = {"lng": 39.0, "lat": -6.5, "name": "A7", "name_sw": None, "quality": 0.9, "length_m": 1500.0}
    edges = [edge]

    async def backup(db, *points):
        return edges

    monkeypatch.setattr(routing, "_pgrouting_route", backup)
    monkeypatch.setattr(world, "_route", lambda r, n: httpx.Response(502))
    _, body = await njia("Dar es Salaam", "Arusha")
    assert [n["code"] for n in body["notices"]] == ["alternatives_not_checked"]
    edges.clear()
    status, body = await njia("Dar es Salaam", "Arusha")
    assert status == 422 and "backup route engine" in body["detail"] and "ferry" not in body["detail"]


@pytest.mark.asyncio
@pytest.mark.parametrize("side,crossed", [("Tanzania", False), ("Kenya", True)])
async def test_08_the_country_named_with_a_border_post_decides_the_wait_both_ways(njia, side, crossed):
    post = f"Mpaka wa Namanga, {side}"
    _, there = await njia("Dodoma", post)
    _, back = await njia(post, "Dodoma")
    for body in (there, back):
        assert [c["crossed"] for c in body["checkpoints"] if c["name"] == "Namanga Border"] == [crossed]
        assert body["estimates"]["border_wait_hours"] == (8 if crossed else 0)


@pytest.mark.asyncio
async def test_11_borders_on_other_routes_are_named_in_kiswahili(njia, monkeypatch):
    points = [p[:2] for p in world.ROUTES["Dar es Salaam to Hoima"]]
    monkeypatch.setattr(world, "_route", lambda r, n: httpx.Response(200, json={
        "code": "Ok", "waypoints": [{"distance": 5}] * 2, "routes": [world._osrm_route(points) for _ in "ab"]}))
    _, body = await njia("Dar es Salaam", "Hoima", language="sw")
    assert [c["name"] for c in body["alternatives"][0]["checkpoints"]] == ["Mpaka wa Tarakea", "Mpaka wa Malaba"]
