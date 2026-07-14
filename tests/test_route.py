import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app


@pytest.mark.asyncio
async def test_route_requires_api_key():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.post(
            "/v1/route",
            json={
                "origin": "Dar es Salaam Port, Tanzania",
                "destination": "Kigali, Rwanda",
                "departure_date": "2026-07-15",
            },
        )
    assert r.status_code == 401
