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
async def test_17_an_island_mentions_the_ferry(njia, monkeypatch):
    real = world._route
    monkeypatch.setattr(world, "_route", lambda r, n: httpx.Response(400, json={"code": "NoRoute", "message": ""}))
    status, body = await njia("Dar es Salaam", "Zanzibar")
    monkeypatch.setattr(world, "_route", real)
    assert status == 422 and "ferry" in body["detail"]
