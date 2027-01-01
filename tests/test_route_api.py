"""HTTP-level behaviour of POST /v1/route. Needs requirements.txt installed."""
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.auth import verify_api_key
from app.db.session import get_db
from app.main import app
from app.services import routing
from app.services.places import GeocodingUnavailable
from tests.fakes import FakeDB

BODY = {"origin": "Dar es Salaam", "destination": "Dodoma", "departure_date": "2027-07-15"}


@pytest.fixture
def authed():
    async def fake_db():
        yield FakeDB()

    app.dependency_overrides[get_db] = fake_db
    app.dependency_overrides[verify_api_key] = lambda: "free"
    yield
    app.dependency_overrides.clear()


async def _post(body):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        return await c.post("/v1/route", json=body)


@pytest.mark.asyncio
async def test_geocoder_outage_is_503_not_500(authed, monkeypatch):
    async def boom(db, req):
        raise GeocodingUnavailable("nominatim down")
    monkeypatch.setattr(routing, "compute", boom)
    r = await _post(BODY)
    assert r.status_code == 503 and r.headers["retry-after"] == "30"


@pytest.mark.asyncio
async def test_unknown_place_is_422(authed, monkeypatch):
    async def miss(db, req):
        raise ValueError("Could not geocode: 'x'")
    monkeypatch.setattr(routing, "compute", miss)
    r = await _post(BODY)
    assert r.status_code == 422 and "Could not geocode" in r.json()["detail"]


@pytest.mark.asyncio
@pytest.mark.parametrize("over,err_type", [
    ({"origin": "   "}, "string_too_short"),
    ({"origin": "x" * 201}, "string_too_long"),
    ({"destination": "dar es salaam"}, "same_place"),
    ({"departure_date": "not-a-date"}, "date_from_datetime_parsing"),
    ({"alternatives": 9}, "less_than_equal"),
])
async def test_bad_bodies_are_rejected_by_validation(authed, monkeypatch, over, err_type):
    async def must_not_run(db, req):
        pytest.fail("compute() ran: validation let a bad body through")
    monkeypatch.setattr(routing, "compute", must_not_run)
    r = await _post({**BODY, **over})
    assert r.status_code == 422
    assert err_type in [e["type"] for e in r.json()["detail"]]
