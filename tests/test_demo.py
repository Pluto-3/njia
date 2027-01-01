"""The map demo page served at /demo."""
import re
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path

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
    # no key baked into the page
    assert not re.search(r"Bearer [A-Za-z0-9_-]{20,}", r.text)


@pytest.mark.asyncio
async def test_demo_is_not_in_the_api_schema():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        r = await c.get("/openapi.json")
    assert "/demo" not in r.json()["paths"]


ROOT = Path(__file__).resolve().parent.parent

# Leaflet 1.9.4's published integrity values (leafletjs.com install page).
LEAFLET_SRI = {
    "https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.css": "sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=",
    "https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.js": "sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=",
}


class _Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


def _tags():
    p = _Tags()
    p.feed((ROOT / "demo" / "index.html").read_text())
    return p.tags


def test_leaflet_pinned_with_published_integrity():
    found = {a.get("href") or a.get("src"): a for t, a in _tags() if t in ("link", "script")}
    for url, sri in LEAFLET_SRI.items():
        assert found[url]["integrity"] == sri and found[url]["crossorigin"] == "anonymous"


def test_key_field_is_a_password_input_that_is_not_autofilled():
    key = next(a for t, a in _tags() if t == "input" and a.get("id") == "key")
    assert key["type"] == "password" and key["autocomplete"] == "new-password"
    assert "value" not in key


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_page_script_behaviour():
    r = subprocess.run(
        ["node", str(ROOT / "tests" / "js" / "demo_harness.mjs"), str(ROOT / "demo" / "index.html")],
        capture_output=True, text=True, timeout=60,
    )
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.asyncio
async def test_demo_missing_file_is_404(monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, "DEMO_PAGE", ROOT / "demo" / "does-not-exist.html")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        r = await c.get("/demo")
    assert r.status_code == 404
