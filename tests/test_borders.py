"""Where a route changes country, and which post that is."""
import pytest

from app.schemas.route import RouteOption, Waypoint
from app.services import borders
from tests.fakes import FakeDB, FakeResult, row

KM = 1 / 111.195


def _line(*stays):
    points, codes, lat = [], [], 0.0
    for code, km in stays:
        for _ in range(km * 2):
            points.append((36.0, lat))
            codes.append(code)
            lat += KM / 2
    return points, codes


@pytest.mark.parametrize("stays,expected", [
    ([("TZ", 50)], []),
    ([("TZ", 50), ("KE", 50)], [("TZ", "KE")]),
    ([("TZ", 50), ("KE", 50), ("UG", 50)], [("TZ", "KE"), ("KE", "UG")]),
    ([("TZ", 50), ("KE", 1), ("TZ", 50)], []),
    ([("TZ", 50), ("KE", 1), ("TZ", 1), ("KE", 50)], [("TZ", "KE")]),
    ([("TZ", 50), ("KE", 2), ("TZ", 50)], []),
    ([("TZ", 50), ("KE", 1), (None, 5), ("TZ", 50)], [("TZ", "KE"), ("KE", "TZ")]),
    ([("TZ", 50), ("KE", 3), ("TZ", 50)], [("TZ", "KE"), ("KE", "TZ")]),
    ([("KE", 1), ("TZ", 50)], [("KE", "TZ")]),
    ([("TZ", 50), ("KE", 10), ("TZ", 50)], [("TZ", "KE"), ("KE", "TZ")]),
    ([("TZ", 50), (None, 20), ("TZ", 50)], []),
    ([("TZ", 50), (None, 1), ("KE", 50)], [("TZ", "KE")]),
    ([("TZ", 50), ("KE", 1)], [("TZ", "KE")]),
    ([(None, 5), ("TZ", 50)], []),
    ([(None, 5)], []),
])
def test_crossings(stays, expected):
    assert [(c.from_, c.to) for c in borders.find_crossings(*_line(*stays))] == expected


def _post(name, lat, a="TZ", b="KE", wait=5.0):
    return row(name=name, name_sw=f"Mpaka wa {name}", country_from=a, country_to=b, lng=36.0, lat=lat,
               avg_wait_hours=wait, notes="n", notes_sw="s")


async def _posts(stays, posts, lang="en", **at):
    points, codes = _line(*stays)
    route = RouteOption(distance_km=1, optimized_for="time",
                        waypoints=[Waypoint(lat=y, lng=x, name="r", road_quality_score=1) for x, y in points])
    db = FakeDB([FakeResult([row(code=c) for c in codes]), FakeResult(posts)])
    return await borders.get_for_route(db, route, lang, **at)


@pytest.mark.asyncio
async def test_nearest_post_between_the_right_countries_is_used():
    found = await _posts([("TZ", 50), ("KE", 50)], [
        _post("Far", 58 * KM), _post("Near", 52 * KM), _post("Other pair", 50 * KM, "KE", "UG")])
    assert [(c.name, c.crossed) for c in found] == [("Near", True)]


@pytest.mark.asyncio
async def test_passing_close_to_a_post_is_not_crossing():
    assert await _posts([("TZ", 100)], [_post("Near", 50 * KM)]) == []


@pytest.mark.asyncio
async def test_a_crossing_we_have_no_post_for_is_still_reported():
    (found,) = await _posts([("TZ", 50), ("KE", 50)], [_post("Far", 80 * KM)])
    assert found.name == "Border crossing not in Njia's list (Tanzania to Kenya)" and found.avg_wait_hours is None


@pytest.mark.asyncio
async def test_a_trip_that_ends_at_a_post_shows_it_as_not_crossed():
    (found,) = await _posts([("TZ", 50)], [_post("End", 51 * KM, "TZ", "ZM", 14)])
    assert (found.name, found.crossed, found.avg_wait_hours) == ("End", False, 14)


@pytest.mark.asyncio
async def test_posts_are_in_travel_order_and_in_kiswahili():
    found = await _posts([("TZ", 50), ("KE", 50), ("UG", 50)],
                         [_post("B", 100 * KM, "KE", "UG"), _post("A", 50 * KM)], "sw")
    assert [(c.name, c.note) for c in found] == [("Mpaka wa A", "s"), ("Mpaka wa B", "s")]


@pytest.mark.asyncio
@pytest.mark.parametrize("km,listed", [(8, True), (12, False)])
async def test_how_far_a_post_can_be_from_the_crossing(km, listed):
    (found,) = await _posts([("TZ", 50), ("KE", 50)], [_post("Post", (50 + km) * KM)])
    assert (found.name == "Post") is listed


@pytest.mark.asyncio
@pytest.mark.parametrize("stays,at", [
    ([("TZ", 50), ("KE", 1)], {"ends_at": "Post"}), ([("TZ", 50)], {"ends_at": "Post"}),
    ([("KE", 50), ("TZ", 1)], {"ends_at": "Post"}), ([("KE", 50)], {"ends_at": "Post"}),
])
async def test_a_trip_to_a_named_post_never_counts_as_crossing_it(stays, at):
    (found,) = await _posts(stays, [_post("Post", 50 * KM)], **at)
    assert found.name == "Post" and found.crossed is False


@pytest.mark.asyncio
@pytest.mark.parametrize("stays", [[("KE", 1), ("TZ", 50)], [("TZ", 50)]])
async def test_a_trip_from_a_named_post_never_counts_as_crossing_it(stays):
    (found,) = await _posts(stays, [_post("Post", 0.5 * KM)], starts_at="Post")
    assert found.name == "Post" and found.crossed is False


@pytest.mark.asyncio
async def test_a_trip_to_a_town_just_over_the_border_does_cross():
    (found,) = await _posts([("TZ", 50), ("KE", 1)], [_post("Post", 50 * KM)])
    assert found.crossed is True


@pytest.mark.asyncio
async def test_naming_the_destination_post_does_not_hide_another_crossing():
    found = await _posts([("TZ", 50), ("KE", 50), ("UG", 1)],
                         [_post("First", 50 * KM), _post("Last", 100 * KM, "KE", "UG")], ends_at="Last")
    assert [(c.name, c.crossed) for c in found] == [("First", True), ("Last", False)]


@pytest.mark.asyncio
@pytest.mark.parametrize("stays,at,crossed", [
    ([("TZ", 50), ("KE", 1)], {"ends_in": "TZ"}, False), ([("TZ", 50), ("KE", 1)], {"ends_in": "KE"}, True),
    ([("TZ", 50)], {"ends_in": "KE"}, True), ([("TZ", 50)], {"ends_in": "TZ"}, False),
])
async def test_the_country_named_at_the_end_decides_if_the_truck_crosses(stays, at, crossed):
    (found,) = await _posts(stays, [_post("Post", 50 * KM)], **at)
    assert (found.name, found.crossed) == ("Post", crossed)


@pytest.mark.asyncio
@pytest.mark.parametrize("country,crossed", [("TZ", False), ("KE", True)])
async def test_the_country_named_at_the_start_decides_if_the_truck_crosses(country, crossed):
    (found,) = await _posts([("TZ", 50)], [_post("Post", 0.0)], starts_in=country)
    assert (found.name, found.crossed) == ("Post", crossed)


@pytest.mark.asyncio
async def test_a_short_trip_beside_one_post_lists_it_once():
    found = await _posts([("TZ", 3)], [_post("Post", 1.5 * KM)])
    assert [(c.name, c.crossed) for c in found] == [("Post", False)]


@pytest.mark.asyncio
@pytest.mark.parametrize("post_km,listed", [(15, True), (28, True), (45, False)])
async def test_a_post_in_the_middle_of_a_long_road_segment_is_found(post_km, listed):
    points = [(36.0, km * KM) for km in (0, 2, 28, 30)]
    route = RouteOption(distance_km=30, optimized_for="time",
                        waypoints=[Waypoint(lat=y, lng=x, name="r", road_quality_score=1) for x, y in points])
    db = FakeDB([FakeResult([row(code=c) for c in ("TZ", "TZ", "KE", "KE")]), FakeResult([_post("Post", post_km * KM)])])
    (found,) = await borders.get_for_route(db, route)
    assert (found.name == "Post") is listed
