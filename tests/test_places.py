"""Reading a place name: our own town list first, then Nominatim."""
import json

import httpx
import pytest

from app.services import places
from app.services.messages import RouteProblem
from tests.fakes import FakeDB, FakeResult, row


def _client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def _hit(name, country, kind, importance, lat=-6.0, lng=35.0, category="boundary", box=None):
    return {"boundingbox": box, "lat": str(lat), "lon": str(lng), "name": name, "display_name": name, "category": category, "type": kind,
            "addresstype": kind, "importance": importance, "address": {"country": country.upper(), "country_code": country}}


def _answers(local=(), world=()):
    return lambda req: httpx.Response(200, json=list(local if "countrycodes" in req.url.params else world))


def _never(req):
    pytest.fail(f"asked the lookup service for {req.url}")


async def _resolve(query, handler=_never, side="origin", db=None):
    async with _client(handler) as c:
        return await places.resolve(db or FakeDB(), query, side, client=c)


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
    index, towns = places._towns()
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
    place = await _resolve(typed, db=FakeDB([FakeResult([row(one=1)])]))
    assert (place.lat, place.lng) == (-6.8, 39.28)


@pytest.mark.asyncio
async def test_only_a_district_is_used_with_a_notice():
    place = await _resolve("Kijiji", _answers(local=[_hit("Kijiji", "tz", "state_district", 0.3)]))
    assert place.notice == "approximate_district"


@pytest.mark.parametrize("results,expected", [
    ([("Region", "state", 0.5), ("Town", "city", 0.3)], "Town"),
    ([("Lake", "lake", 0.58), ("Hamlet", "village", 0.15)], "Lake"),
    ([("Region", "state", 0.34), ("Hamlet", "village", 0.15)], "Hamlet"),
    ([("Region", "state", 0.9), ("Town", "town", 0.25)], "Town"),
    ([("Bus stop", "bus_stop", 0.3), ("Town", "town", 0.2)], "Town"),
    ([("Region", "state", 0.9), ("Village", "village", 0.2)], "Region"),
    ([("Village", "village", 0.1), ("Town", "town", 0.2)], "Town"),
])
def test_towns_win_over_regions_unless_only_a_hamlet_shares_the_name(results, expected):
    read = [places._read(_hit(n, "tz", k, i, category={"lake": "water", "bus_stop": "highway"}.get(k, "boundary"))) for n, k, i in results]
    assert "bus_stop" not in [r["kind"] for r in read if r["group"] != "site"]
    assert places.choose(read)["label"].startswith(expected)


@pytest.mark.parametrize("typed,first", [("Dodma", "Dodoma"), ("Moro", "Morogoro"), ("Nairobbi", "Nairobi"), ("Kampla", "Kampala")])
def test_suggestions(typed, first):
    assert places.suggestions(typed)[0] == first


def test_nonsense_gets_no_suggestion():
    assert places.suggestions("xqzvbn") == ()


@pytest.mark.parametrize("inside,expected", [(True, "Village"), (False, "District")])
def test_a_village_far_from_the_district_of_its_name_does_not_win(inside, expected):
    box = ["-7", "-5", "34", "36"] if inside else ["-10", "-8", "38", "40"]
    hits = [_hit("District", "tz", "state_district", 0.28, box=box), _hit("Village", "tz", "village", 0.15)]
    assert places.choose([places._read(h) for h in hits])["label"].startswith(expected)


@pytest.mark.asyncio
@pytest.mark.parametrize("importance,name,refused", [
    (0.6, "Himo", True), (0.5, "Himo", True), (0.49, "Himo", False), (0.9, "Himo-Something", False),
])
async def test_a_listed_town_only_gives_way_to_a_famous_place_with_exactly_its_name(importance, name, refused):
    answers = _answers(world=[_hit(name, "zz", "city", importance)])
    if refused:
        with pytest.raises(RouteProblem, match="outside the area"):
            await _resolve("Himo", answers)
    else:
        assert (await _resolve("Himo", answers)).name == "Himo, Tanzania"


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["village", "hamlet", "state_district"])
async def test_a_listed_town_never_gives_way_to_a_village_or_district_abroad(kind):
    assert (await _resolve("Himo", _answers(world=[_hit("Himo", "zz", kind, 0.9)]))).name == "Himo, Tanzania"


@pytest.mark.asyncio
@pytest.mark.parametrize("local,abroad,refused", [(0.1, 0.35, True), (0.1, 0.25, False), (0.25, 0.9, False)])
async def test_an_unlisted_village_gives_way_only_when_weak_and_much_smaller(local, abroad, refused):
    answers = _answers(local=[_hit("Qwxyz", "tz", "village", local)], world=[_hit("Qwxyz", "zz", "town", abroad)])
    if refused:
        with pytest.raises(RouteProblem, match="outside the area"):
            await _resolve("Qwxyz", answers)
    else:
        assert (await _resolve("Qwxyz", answers)).name == "Qwxyz, TZ"


@pytest.mark.asyncio
async def test_a_country_in_the_name_skips_the_world_check():
    def local_only(req):
        assert req.url.params["countrycodes"] == "tz"
        return httpx.Response(200, json=[_hit("Qwxyz", "tz", "village", 0.1)])
    await _resolve("Qwxyz, Tanzania", local_only)


@pytest.mark.asyncio
async def test_towns_that_share_a_name_are_named_and_can_be_told_apart():
    first = await _resolve("Kayunga, Uganda")
    assert first.notice == "several_towns"
    assert "Kayunga, Wakiso, Uganda" in first.notice_text() and "Kayunga, Kayunga, Uganda" in first.notice_text()
    wakiso, other = await _resolve("Kayunga, Wakiso"), await _resolve("Kayunga, Kayunga, Uganda")
    assert wakiso.notice is other.notice is None and abs(wakiso.lng - other.lng) > 0.2


@pytest.mark.asyncio
async def test_a_city_is_not_questioned_for_a_small_town_of_its_name():
    assert (await _resolve("Masaka")).notice is None


@pytest.mark.asyncio
async def test_a_hamlet_spelled_like_a_town_asks_if_the_town_was_meant():
    place = await _resolve("Kisumo", _answers(local=[_hit("Kisumo", "ke", "village", 0.1)]))
    assert place.notice == "similar_town" and "Did you mean Kisumu, Kenya?" in place.notice_text()


@pytest.mark.asyncio
async def test_a_point_outside_the_three_countries_is_refused():
    with pytest.raises(RouteProblem, match="Destination: the point -2.45, 30.7 is not in Tanzania"):
        await _resolve("-2.45, 30.70", side="destination")


@pytest.mark.asyncio
async def test_a_border_post_answers_in_the_customers_language():
    post = FakeDB([FakeResult([row(name="Namanga Border", name_sw="Mpaka wa Namanga", country_from="TZ", country_to="KE", lng=36.79, lat=-2.55)])])
    place = await _resolve("Mpaka wa Namanga", db=post)
    assert (place.label("en"), place.label("sw"), place.post) == ("Namanga Border", "Mpaka wa Namanga", "Namanga Border")


@pytest.mark.asyncio
@pytest.mark.parametrize("town,pair,other", [
    ("Malaba", ("KE", "UG"), "Malaba, Kenya"), ("Busia", ("KE", "UG"), "Busia, Uganda"),
    ("Namanga", ("TZ", "KE"), "Namanga, Tanzania"), ("Tunduma", ("TZ", "ZM"), None),
])
async def test_a_town_on_both_sides_of_a_border_says_which_side_was_used(town, pair, other):
    db = FakeDB([FakeResult([row(country_from=pair[0], country_to=pair[1])])])
    place = await _resolve(town, _answers(), db=db)
    assert place.notice == ("both_sides" if other else None)
    assert other is None or f"type '{other}'" in place.notice_text()


@pytest.mark.asyncio
@pytest.mark.parametrize("typed,en,sw,side", [
    ("Namanga, Tanzania", "Namanga, Tanzania", "Mpaka wa Namanga, Tanzania", "TZ"),
    ("Mpaka wa Namanga, Kenya", "Namanga, Kenya", "Mpaka wa Namanga, Kenya", "KE"),
])
async def test_naming_the_country_picks_the_side_of_the_border(typed, en, sw, side):
    db = FakeDB([FakeResult([row(name="Namanga Border", name_sw="Mpaka wa Namanga", country_from="TZ", country_to="KE", lng=36.79, lat=-2.55)])])
    place = await _resolve(typed, db=db)
    assert (place.label("en"), place.label("sw"), place.side_of_border, place.post) == (en, sw, side, None)


@pytest.mark.asyncio
async def test_a_post_in_another_country_is_not_used():
    db = FakeDB([FakeResult([row(name="Namanga Border", name_sw="Mpaka wa Namanga", country_from="TZ", country_to="KE", lng=36.79, lat=-2.55)])])
    with pytest.raises(RouteProblem, match="could not find"):
        await _resolve("Namanga, Uganda", _answers(), db=db)


def test_the_biggest_town_of_a_name_comes_first_whatever_the_file_order(monkeypatch, tmp_path):
    towns = [{"names": ["Same"], "country": "TZ", "region": r, "kind": k, "population": n, "lng": 37.0, "lat": -4.0}
             for r, k, n in (("A", "town", 10), ("B", "town", 900), ("C", "city", 0))]
    file = tmp_path / "places.json"
    file.write_text(json.dumps(towns))
    monkeypatch.setattr(places, "PLACES_FILE", file)
    places._towns.cache_clear()
    try:
        assert [t["region"] for t in places.find_towns("Same")] == ["C", "B", "A"]
    finally:
        places._towns.cache_clear()


@pytest.fixture
def clock(monkeypatch):
    now, slept = [1000.0], []

    async def sleep(seconds):
        slept.append(round(seconds, 3))

    monkeypatch.setattr(places.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(places.asyncio, "sleep", sleep)
    monkeypatch.setattr(places, "LOOKUP_GAP_S", 1.0)
    return now, slept


def _counted(calls, status=200):
    def handler(req):
        calls.append(req.url.params["q"])
        return httpx.Response(status, json=[_hit("Qwxyz", "tz", "town", 0.3)])
    return handler


@pytest.mark.asyncio
async def test_the_same_place_is_looked_up_once_a_day(clock):
    now, calls = clock[0], []
    for typed in ("Qwxyz", " qwxyz ", "Qwxyz"):
        await _resolve(typed, _counted(calls))
    assert len(calls) == 1
    now[0] += places.LOOKUP_KEEP_S
    await _resolve("Qwxyz", _counted(calls))
    assert len(calls) == 2


@pytest.mark.asyncio
async def test_a_failed_lookup_is_not_remembered(clock):
    calls = []
    with pytest.raises(places.GeocodingUnavailable):
        await _resolve("Qwxyz", _counted(calls, 429))
    assert (await _resolve("Qwxyz", _counted(calls))).name == "Qwxyz, TZ"


@pytest.mark.asyncio
async def test_lookups_are_a_second_apart_and_a_long_queue_is_refused(clock):
    slept, calls = clock[1], []
    for i in range(9):
        await _resolve(f"Qwxyz {i}", _counted(calls))
    assert slept == [float(i) for i in range(9)]
    with pytest.raises(places.GeocodingUnavailable):
        await _resolve("Qwxyz 9", _counted(calls))
    assert len(calls) == 9


@pytest.mark.asyncio
async def test_remembered_lookups_do_not_grow_for_ever(monkeypatch):
    monkeypatch.setattr(places, "LOOKUP_KEEP_MAX", 3)
    for i in range(6):
        await _resolve(f"Qwxyz {i}", _counted([]))
    assert [k[0] for k in places._lookups] == ["qwxyz 3", "qwxyz 4", "qwxyz 5"]
