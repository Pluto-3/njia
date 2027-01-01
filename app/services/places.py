"""Turn what a customer typed into one point, and say which place it was."""
import difflib
import json
import logging
import re
import unicodedata
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.messages import COUNTRIES, RouteProblem

logger = logging.getLogger(__name__)

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
PLACES_FILE = Path(__file__).resolve().parents[1] / "data" / "places.json"

COVERED = ("TZ", "KE", "UG")
COUNTRY_WORDS = {"tanzania": "TZ", "tz": "TZ", "kenya": "KE", "ke": "KE", "uganda": "UG", "ug": "UG"}

TOWN_WORDS = re.compile(r"^(?:mji wa|jiji la|manispaa ya|city of)\s+|\s+(?:mjini|town|city|municipality)$")
SITE_WORDS = re.compile(r"^(?:bandari ya|port of|mpaka wa)\s+|\s+(?:port|harbour|harbor|border)$")

SETTLEMENTS = {
    "city", "town", "village", "hamlet", "municipality", "borough", "suburb", "quarter", "neighbourhood",
    "ward", "mtaa", "locality", "isolated_dwelling", "city_district",
}
DISTRICTS = {"state_district", "county", "district", "subdistrict"}
AREAS = {"country", "state", "region", "province", "island", "archipelago", "sea", "ocean"}
AREA_CATEGORIES = {"boundary", "natural", "water", "waterway"}

# Nominatim scores places 0 to 1. A village is about 0.15, a small city 0.3 and a
# capital 0.6. A local match this weak may be a namesake of a well-known place abroad.
WEAK_MATCH = 0.25
MUCH_BIGGER = 0.2

COORDINATES = re.compile(r"^(-?\d{1,2}(?:\.\d+)?)\s*[, ]\s*(-?\d{1,3}(?:\.\d+)?)$")


class GeocodingUnavailable(Exception):
    """The geocoding service failed (network error, timeout, non-2xx or a
    malformed body). Distinct from RouteProblem, which means the place itself
    couldn't be resolved: that's the caller's input, this is ours/upstream."""


@dataclass(frozen=True)
class Place:
    query: str
    name: str
    lng: float
    lat: float
    notice: str | None = None


def normal(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name)
    plain = "".join(c for c in plain if not unicodedata.combining(c)).casefold()
    return " ".join(re.sub(r"[^\w\s]", " ", plain).split())


@lru_cache(maxsize=1)
def _towns() -> tuple[dict[str, list[dict]], dict[str, str]]:
    index: dict[str, list[dict]] = {}
    labels: dict[str, str] = {}
    for town in json.loads(PLACES_FILE.read_text()):
        for name in town["names"]:
            for key in {normal(name), TOWN_WORDS.sub("", normal(name))}:
                if key:
                    index.setdefault(key, []).append(town)
                    labels.setdefault(key, town["names"][0])
    for matches in index.values():
        matches.sort(key=lambda t: (t["kind"] == "city", t["population"]), reverse=True)
    return index, labels


def _split_country(query: str) -> tuple[str, str | None]:
    head, _, tail = query.rpartition(",")
    code = COUNTRY_WORDS.get(normal(tail))
    return (head.strip(), code) if head.strip() and code else (query, None)


def find_town(name: str, country: str | None = None) -> dict | None:
    matches = _towns()[0].get(normal(name), [])
    return next((t for t in matches if country in (None, t["country"])), None)


def suggestions(query: str, limit: int = 3) -> tuple[str, ...]:
    key = normal(_split_country(query)[0])
    index, labels = _towns()
    starts = [k for k in index if k.startswith(key)] if len(key) >= 3 else []
    starts.sort(key=lambda k: index[k][0]["population"], reverse=True)
    close = difflib.get_close_matches(key, index, n=limit, cutoff=0.75)
    return tuple(dict.fromkeys(labels[k] for k in starts + close))[:limit]


def _town_place(query: str, town: dict, notice: str | None = None) -> Place:
    label = f"{town['names'][0]}, {COUNTRIES['en'][town['country']]}"
    return Place(query, label, town["lng"], town["lat"], notice)


async def _search(client: httpx.AsyncClient, query: str, countries: tuple[str, ...] = ()) -> list[dict]:
    params = {"q": query, "format": "jsonv2", "addressdetails": 1, "limit": 10, "accept-language": "en"}
    if countries:
        params["countrycodes"] = ",".join(countries).lower()
    try:
        r = await client.get(
            NOMINATIM_URL, params=params, headers={"User-Agent": "Njia-RoutingEngine/1.0"}, timeout=10
        )
        r.raise_for_status()
        return [_read(x) for x in r.json()]
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as e:
        # httpx.HTTPError covers timeouts, connection errors and 4xx/5xx
        # (raise_for_status); the rest cover a body that isn't what we expect.
        raise GeocodingUnavailable(f"Geocoding service error for {query!r}: {e!r}") from e


def _read(result: dict) -> dict:
    address = result.get("address") or {}
    kind = result.get("addresstype") or result.get("type")
    if result.get("category") == "place" and kind not in AREAS or kind in SETTLEMENTS:
        group = "settlement"
    elif kind in DISTRICTS:
        group = "district"
    elif kind in AREAS or result.get("category") in AREA_CATEGORIES or result.get("type") == "nature_reserve":
        group = "area"
    else:
        group = "site"
    parts = [result.get("name") or result["display_name"].split(",")[0], address.get("state"), address.get("country")]
    return {
        "lng": float(result["lon"]),
        "lat": float(result["lat"]),
        "importance": float(result.get("importance") or 0),
        "group": group,
        "country": (address.get("country_code") or "").upper(),
        "label": ", ".join(dict.fromkeys(p for p in parts if p)),
    }


def choose(results: list[dict]) -> dict | None:
    """The result a customer most likely meant. Nominatim ranks a region above the
    town it is named after, so towns are preferred, unless the town is a hamlet
    that only shares its name with something far better known."""
    best = {}
    for r in results:
        if r["group"] not in best or r["importance"] > best[r["group"]]["importance"]:
            best[r["group"]] = r
    wide = max((best[g] for g in ("area", "district") if g in best), key=lambda r: r["importance"], default=None)
    for group in ("settlement", "site"):
        pick = best.get(group)
        if pick and not (wide and pick["importance"] < WEAK_MATCH
                         and wide["importance"] > pick["importance"] + MUCH_BIGGER):
            return pick
    return wide


async def _border_post(db: AsyncSession, query: str) -> Place | None:
    rows = await db.execute(
        text("""
            SELECT name, ST_X(location) AS lng, ST_Y(location) AS lat
            FROM checkpoints
            WHERE lower(:query) IN (lower(name), lower(name_sw))
            LIMIT 1
        """),
        {"query": query},
    )
    row = rows.fetchone()
    return Place(query, row.name, row.lng, row.lat) if row else None


async def resolve(db: AsyncSession, query: str, side: str, client: httpx.AsyncClient | None = None) -> Place:
    point = COORDINATES.match(query)
    if point:
        lat, lng = float(point[1]), float(point[2])
        return Place(query, f"{lat:g}, {lng:g}", lng, lat)

    name, country = _split_country(query)
    town = find_town(name, country) or find_town(TOWN_WORDS.sub("", normal(name)), country)
    if town and (country or town["kind"] == "city"):
        return _town_place(query, town)
    if town:
        return await _unless_abroad(client, query, town, side)

    post = await _border_post(db, name)
    if post:
        return post

    town = find_town(SITE_WORDS.sub("", normal(name)), country)
    if town:
        return _town_place(query, town, "approximate")

    async with _session(client) as client:
        return await _ask_nominatim(client, query, country, side)


@asynccontextmanager
async def _session(client: httpx.AsyncClient | None):
    if client is not None:
        yield client
        return
    async with httpx.AsyncClient() as own:
        yield own


async def _far_bigger_abroad(client: httpx.AsyncClient, query: str, local: float) -> dict | None:
    """A town or region outside the covered countries with the same name and a
    much higher score than the local match: Lusaka in Zambia, not the Lusakas in
    Kenya and Uganda."""
    found = await _search(client, query)
    local = max([local, *(r["importance"] for r in found if r["country"] in COVERED)])
    abroad = [r for r in found if r["country"] not in COVERED and r["group"] != "site"
              and r["importance"] >= local + MUCH_BIGGER]
    return max(abroad, key=lambda r: r["importance"], default=None)


async def _unless_abroad(client: httpx.AsyncClient | None, query: str, town: dict, side: str) -> Place:
    """Small towns on our own list can share a name with a capital abroad. If the
    lookup service is down the town is still a fair answer: the reply names it."""
    try:
        async with _session(client) as client:
            abroad = await _far_bigger_abroad(client, query, 0.0)
    except GeocodingUnavailable:
        logger.warning("Could not check %r for a namesake abroad", query, exc_info=True)
        abroad = None
    if abroad:
        raise RouteProblem("outside", side, query=query, name=abroad["label"], country=town["country"])
    return _town_place(query, town)


async def _ask_nominatim(client: httpx.AsyncClient, query: str, country: str | None, side: str) -> Place:
    found = choose(await _search(client, query, (country,) if country else COVERED))

    if country is None and (found is None or found["importance"] < WEAK_MATCH):
        abroad = await _far_bigger_abroad(client, query, found["importance"] if found else WEAK_MATCH)
        if abroad:
            home = found["country"] if found and found["group"] == "settlement" else None
            raise RouteProblem("outside", side, suggestions(query), query=query, name=abroad["label"], country=home)

    if found is None:
        raise RouteProblem("not_found", side, suggestions(query), query=query)
    if found["group"] == "area":
        raise RouteProblem("area", side, query=query, name=found["label"])
    notice = "approximate_district" if found["group"] == "district" else None
    return Place(query, found["label"], found["lng"], found["lat"], notice)
