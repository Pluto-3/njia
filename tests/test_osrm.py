import httpx
import pytest

from app.core.config import Settings, settings
from app.services import osrm, routing


def body(**changes):
    data = {
        "code": "Ok",
        "waypoints": [{"distance": 10}, {"distance": 20}],
        "routes": [
            {
                "geometry": {"coordinates": [[39.0, -6.0], [39.0, -6.001], [39.0, -6.002], [39.0, -6.003]]},
                "legs": [
                    {
                        "annotation": {"distance": [110.0, 110.0, 110.0], "weight": [5.0, 5.0, 10.0]},
                        "steps": [
                            {"distance": 220, "name": "Morogoro Road", "pronunciation": "Barabara ya Morogoro",
                             "geometry": {"coordinates": [[39.0, -6.0], [39.0, -6.001], [39.0, -6.002]]}},
                            {"distance": 110, "name": "", "ref": "T1", "geometry": {"coordinates": [[39.0, -6.002], [39.0, -6.003]]}},
                            {"distance": 0, "name": "", "geometry": {"coordinates": [[39.0, -6.003], [39.0, -6.003]]}},
                        ],
                    }
                ],
            }
        ],
    }
    data.update(changes)
    return data


def answer(monkeypatch, handler):
    real = httpx.AsyncClient
    monkeypatch.setattr(osrm.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(settings, "ROUTING_ENGINE", "osrm")

    async def slow_engine(db, *points):
        return [{"engine": "pgrouting"}]

    monkeypatch.setattr(routing, "_pgrouting_route", slow_engine)


async def find():
    return (await routing.find_routes(None, 39.0, -6.0, 39.0, -6.003)).routes


@pytest.mark.asyncio
async def test_route_carries_names_quality_and_length(monkeypatch):
    answer(monkeypatch, lambda r: httpx.Response(200, json=body()))
    (edges,) = await find()
    assert [e["name"] for e in edges] == ["Morogoro Road", "Morogoro Road", "T1"]
    assert [e["name_sw"] for e in edges] == ["Barabara ya Morogoro", "Barabara ya Morogoro", None]
    assert [round(e["quality"], 2) for e in edges] == [1.0, 1.0, 0.5]
    assert sum(e["length_m"] for e in edges) == 330


def refuse(request):
    raise httpx.ConnectError("refused")


def too_slow(request):
    raise httpx.ReadTimeout("slow")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "handler",
    [
        refuse,
        too_slow,
        lambda r: httpx.Response(502, text="<html>bad gateway</html>"),
        lambda r: httpx.Response(200, json=[]),
        lambda r: httpx.Response(200, json={"code": "Ok"}),
        lambda r: httpx.Response(200, json=body(routes=[])),
        lambda r: httpx.Response(400, json={"code": "InvalidQuery", "message": "x"}),
    ],
)
async def test_broken_engine_falls_back_to_pgrouting(monkeypatch, handler):
    answer(monkeypatch, handler)
    assert await find() == [[{"engine": "pgrouting"}]]


@pytest.mark.asyncio
async def test_no_route_does_not_fall_back(monkeypatch):
    answer(monkeypatch, lambda r: httpx.Response(400, json={"code": "NoRoute", "message": "x"}))
    assert await find() == []


@pytest.mark.asyncio
async def test_place_far_from_any_road_is_rejected(monkeypatch):
    answer(monkeypatch, lambda r: httpx.Response(200, json=body(waypoints=[{"distance": 10}, {"distance": 90_000}])))
    with pytest.raises(ValueError, match="too far"):
        await find()


@pytest.mark.asyncio
async def test_kigali_snap_distance_is_rejected(monkeypatch):
    monkeypatch.setattr(settings, "MAX_SNAP_KM", Settings.model_fields["MAX_SNAP_KM"].default)
    answer(monkeypatch, lambda r: httpx.Response(200, json=body(waypoints=[{"distance": 10}, {"distance": 36_094}])))
    with pytest.raises(ValueError, match="too far"):
        await find()


@pytest.mark.asyncio
async def test_switch_off_never_calls_osrm(monkeypatch):
    answer(monkeypatch, refuse)
    monkeypatch.setattr(settings, "ROUTING_ENGINE", "pgrouting")

    async def fail(*points):
        raise AssertionError("OSRM was called")

    monkeypatch.setattr(osrm, "routes", fail)
    assert await find() == [[{"engine": "pgrouting"}]]


@pytest.mark.asyncio
@pytest.mark.parametrize("wanted,expected", [(0, 1), (1, 2), (3, 3)])
async def test_alternatives_are_asked_for_and_never_more_than_wanted(monkeypatch, wanted, expected):
    asked = []

    def three(request):
        asked.append(request.url.params["alternatives"])
        return httpx.Response(200, json=body(routes=body()["routes"] * 3))

    answer(monkeypatch, three)
    found = (await routing.find_routes(None, 39.0, -6.0, 39.0, -6.003, wanted)).routes
    assert len(found) == expected and asked == [str(wanted) if wanted else "false"]
