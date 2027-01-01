"""A small recorded world for tests that go through POST /v1/route: real place
lookups (Nominatim) and two real routes, replayed without a network or database."""
import json
import re
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import httpx

from tests.fakes import FakeResult

FIXTURES = Path(__file__).parent / "fixtures"
LOOKUPS = json.loads((FIXTURES / "nominatim.json").read_text())
ROUTES = json.loads((FIXTURES / "routes.json").read_text())
SEED = (FIXTURES.parents[1] / "data" / "seed" / "checkpoints.sql").read_text()
TODAY = date(2027, 1, 1)


def seeded_posts():
    """The border posts exactly as data/seed/checkpoints.sql lists them."""
    string = r"'((?:[^']|'')*)'"
    pattern = re.compile(
        rf"\({string},\s*{string},\s*'(\w\w)',\s*'(\w\w)',\s*ST_SetSRID\(ST_MakePoint\(([-\d.]+), ([-\d.]+)\), 4326\),"
        rf"\s*([\d.]+|NULL),\s*{string}(?:,\s*{string})?\)"
    )
    return [
        SimpleNamespace(
            name=m[1], name_sw=m[2], country_from=m[3], country_to=m[4], lng=float(m[5]), lat=float(m[6]),
            avg_wait_hours=None if m[7] == "NULL" else float(m[7]), notes=m[8], notes_sw=m[9],
        )
        for m in pattern.finditer(SEED)
    ]


def _km(a, b):
    return (((a[0] - b[0]) * 111.3) ** 2 + ((a[1] - b[1]) * 111.3) ** 2) ** 0.5


class WorldDB:
    """Answers the SQL the services send, from the seed file and recorded routes."""

    async def execute(self, stmt, params=None):
        sql, params = str(stmt), params or {}
        points = [tuple(map(float, p.split())) for p in re.findall(r"[-\d.]+ [-\d.]+", params.get("wkt") or "")]
        if "country_areas" in sql and "wkt" in params:
            assert "ORDER BY p.path" in sql
            known = [p for route in ROUTES.values() for p in route]
            return FakeResult([
                SimpleNamespace(code=min(known, key=lambda k: _km(k, p))[2]) for p in points
            ])
        if "country_areas" in sql:
            return FakeResult([SimpleNamespace(one=1)] if 29.3 < params["lng"] < 42 and -12 < params["lat"] < 5 else [])
        if "FROM checkpoints" in sql and "ST_DWithin" in sql:
            return FakeResult([c for c in seeded_posts() if any(_km((c.lng, c.lat), p) <= 15 for p in points)])
        if "FROM checkpoints" in sql and "query" in params:
            wanted = params["query"].lower()
            return FakeResult([c for c in seeded_posts() if wanted in (c.name.lower(), c.name_sw.lower(), c.name.lower().replace(" border", ""))])
        if "FROM checkpoints" in sql and "town" in params:
            wanted = params["town"].lower()
            return FakeResult([c for c in seeded_posts() if c.name.lower() in (wanted, f"{wanted} border")])
        if "FROM checkpoints" in sql:
            return FakeResult(seeded_posts())
        return FakeResult([])


def _lookup(request):
    q = request.url.params
    key = "|".join((q["q"], q.get("countrycodes", ""), q.get("accept-language", "")))
    return httpx.Response(200, json=LOOKUPS[key][: int(q["limit"])])


def _osrm_route(points):
    metres = [_km(a, b) * 1000 for a, b in zip(points, points[1:])]
    return {
        "geometry": {"coordinates": points},
        "legs": [{"annotation": {"distance": metres, "weight": [m / 22 for m in metres]}, "steps": []}],
    }


def _route(request, others):
    start, end = (tuple(map(float, p.split(","))) for p in request.url.path.rsplit("/", 1)[1].split(";"))
    for recorded in ROUTES.values():
        if _km(recorded[0], start) < 30 and _km(recorded[-1], end) < 30:
            points = [p[:2] for p in recorded]
            break
    else:
        points = [[a + (b - a) * i / 200 for a, b in zip(start, end)] for i in range(201)]
    asked = request.url.params.get("alternatives", "false")
    extra = 0 if asked == "false" else min(int(asked), others)
    return httpx.Response(200, json={
        "code": "Ok", "waypoints": [{"distance": 5}, {"distance": 5}], "routes": [_osrm_route(points)] * (1 + extra),
    })


def transport(others=0):
    def handle(request):
        return _lookup(request) if "nominatim" in request.url.host else _route(request, others)
    return httpx.MockTransport(handle)
