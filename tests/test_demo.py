"""The map demo page served at /demo."""
import re

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.mark.asyncio
async def test_demo_page_is_served_and_calls_the_route_api():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        r = await c.get("/demo")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "fetch('/v1/route'" in r.text
    # pinned Leaflet with subresource integrity, no key baked into the page
    assert 'leaflet@1.9.4/dist/leaflet.js"' in r.text and 'integrity="sha256-' in r.text
    assert not re.search(r"Bearer [A-Za-z0-9_-]{20,}", r.text)
    assert 'id="key" type="password"' in r.text


@pytest.mark.asyncio
async def test_demo_is_not_in_the_api_schema():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        r = await c.get("/openapi.json")
    assert "/demo" not in r.json()["paths"]
