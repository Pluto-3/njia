"""Reading a place name: our own town list first, then Nominatim."""
import httpx
import pytest

from app.services import places
from app.services.messages import RouteProblem
from tests.fakes import FakeDB


def _client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def _hit(name, country, kind, importance, lat=-6.0, lng=35.0, category="boundary"):
    return {"lat": str(lat), "lon": str(lng), "name": name, "display_name": name, "category": category, "type": kind,
            "addresstype": kind, "importance": importance, "address": {"country": country.upper(), "country_code": country}}


def _answers(local=(), world=()):
    return lambda req: httpx.Response(200, json=list(local if "countrycodes" in req.url.params else world))


def _never(req):
    pytest.fail(f"asked the lookup service for {req.url}")


async def _resolve(query, handler=_never, side="origin"):
    async with _client(handler) as c:
        return await places.resolve(FakeDB(), query, side, client=c)


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [429, 500, 503])
async def test_lookup_http_error_is_unavailable(status):
    with pytest.raises(places.GeocodingUnavailable):
        await _resolve("Kijiji", lambda req: httpx.Response(status))


@pytest.mark.asyncio
async def test_lookup_timeout_is_unavailable():
    def slow(req):
        raise httpx.ReadTimeout("timed out", request=req)
    with pytest.raises(places.GeocodingUnavailable):
        await _resolve("Kijiji", slow)


@pytest.mark.asyncio
@pytest.mark.parametrize("body", [
    {"text": "<html>rate limited</html>"}, {"json": [{"name": "x"}]}, {"json": ["x"]}, {"json": {"error": "x"}},
])
async def test_lookup_bad_body_is_unavailable(body):
    with pytest.raises(places.GeocodingUnavailable):
        await _resolve("Kijiji", lambda req: httpx.Response(200, **body))


@pytest.mark.asyncio
async def test_nothing_found_is_the_customers_problem_not_an_outage():
    with pytest.raises(RouteProblem, match="Origin: could not find 'Nowhereville'"):
        await _resolve("Nowhereville", _answers())


@pytest.mark.asyncio
@pytest.mark.parametrize("typed", ["Mwanza", "  mwanza ", "MWANZA, Tanzania", "Mwanza City", "Jiji la Mwanza", "Mwanza mjini"])
async def test_a_city_is_found_without_the_lookup_service(typed):
    place = await _resolve(typed)
    assert place.name == "Mwanza, Tanzania" and place.notice is None
    assert abs(place.lng - 32.90) < 0.05 and abs(place.lat + 2.52) < 0.05


def test_every_listed_town_is_found_by_every_name_it_has():
    index, _ = places._towns()
    towns = {id(t): t for matches in index.values() for t in matches}.values()
    assert len(towns) > 700 and {t["country"] for t in towns} == {"TZ", "KE", "UG"}
    for town in towns:
        for name in town["names"]:
            assert town in index[places.normal(name)], name


@pytest.mark.asyncio
async def test_a_country_picks_between_two_towns_with_one_name():
    assert (await _resolve("Busia, Uganda")).name == "Busia, Uganda"
    assert (await _resolve("Busia, Kenya")).name == "Busia, Kenya"


@pytest.mark.asyncio
async def test_small_town_still_found_when_the_lookup_service_is_down():
    assert (await _resolve("Himo", lambda req: httpx.Response(503))).name == "Himo, Tanzania"


@pytest.mark.asyncio
async def test_small_town_gives_way_to_a_capital_abroad():
    world = [_hit("Himo", "zz", "city", 0.6)]
    with pytest.raises(RouteProblem, match="outside the area.*smaller Himo in Tanzania, type 'Himo, Tanzania'"):
        await _resolve("Himo", _answers(world=world))
    assert (await _resolve("Himo, Tanzania")).name == "Himo, Tanzania"


@pytest.mark.asyncio
async def test_small_town_keeps_its_name_against_a_similar_sized_place_abroad():
    world = [_hit("Himo", "tz", "town", 0.38), _hit("Himo", "zz", "town", 0.45)]
    assert (await _resolve("Himo", _answers(world=world))).name == "Himo, Tanzania"


@pytest.mark.asyncio
async def test_a_site_is_read_as_its_town_and_says_so():
    place = await _resolve("Mombasa Port")
    assert place.name == "Mombasa, Kenya" and place.notice == "approximate"


@pytest.mark.asyncio
@pytest.mark.parametrize("typed", ["-6.8,39.28", "-6.8, 39.28", "-6.8 39.28"])
async def test_coordinates_are_latitude_then_longitude(typed):
    place = await _resolve(typed)
    assert (place.lat, place.lng) == (-6.8, 39.28)


@pytest.mark.asyncio
async def test_only_a_district_is_used_with_a_notice():
    place = await _resolve("Kijiji", _answers(local=[_hit("Kijiji", "tz", "state_district", 0.3)]))
    assert place.notice == "approximate_district"


@pytest.mark.parametrize("results,expected", [
    ([("Region", "state", 0.5), ("Town", "city", 0.3)], "Town"),
    ([("Lake", "lake", 0.58), ("Hamlet", "village", 0.15)], "Lake"),
    ([("District", "state_district", 0.28), ("Village", "village", 0.15)], "Village"),
    ([("Village", "village", 0.1), ("Town", "town", 0.2)], "Town"),
])
def test_towns_win_over_regions_unless_only_a_hamlet_shares_the_name(results, expected):
    read = [places._read(_hit(n, "tz", k, i, category="water" if k == "lake" else "boundary")) for n, k, i in results]
    assert places.choose(read)["label"].startswith(expected)


@pytest.mark.parametrize("typed,first", [("Dodma", "Dodoma"), ("Moro", "Morogoro"), ("Nairobbi", "Nairobi"), ("Kampla", "Kampala")])
def test_suggestions(typed, first):
    assert places.suggestions(typed)[0] == first


def test_nonsense_gets_no_suggestion():
    assert places.suggestions("xqzvbn") == ()
