"""Turn what a customer typed into one point, and say which place it was."""
import asyncio
import difflib
import json
import logging
import re
import time
import unicodedata
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.geo import haversine_km
from app.services.messages import COUNTRIES, RouteProblem, say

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
# A town on our own list only gives way to a place abroad as well known as this,
# and never to a village or district: some Italian hamlets score above 0.5.
FAMOUS = 0.5
TOO_SMALL_ABROAD = {"village", "hamlet", "isolated_dwelling", "suburb", "neighbourhood", "quarter"}
# Two entries with one name this close together are the same town mapped twice.
SAME_TOWN_KM = 5.0
# How alike a listed town's name must be before a hamlet match is questioned.
CLOSE_SPELLING = 0.8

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
    notice_values: dict = field(default_factory=dict)
    name_sw: str | None = None
    post: str | None = None
    side_of_border: str | None = None

    def label(self, lang: str = "en") -> str:
        return self.name_sw if lang == "sw" and self.name_sw else self.name

    def notice_text(self, lang: str = "en") -> str | None:
        if not self.notice:
            return None
        return say(self.notice, lang, **{"query": self.query, "name": self.label(lang), **self.notice_values})


def normal(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name)
    plain = "".join(c for c in plain if not unicodedata.combining(c)).casefold()
    return " ".join(re.sub(r"[^\w\s]", " ", plain).split())


@lru_cache(maxsize=1)
def _towns() -> tuple[dict[str, list[dict]], list[dict]]:
    towns = json.loads(PLACES_FILE.read_text())
    index: dict[str, list[dict]] = {}
    for town in towns:
        for name in town["names"]:
            for key in {normal(name), TOWN_WORDS.sub("", normal(name))}:
                if key and town not in index.setdefault(key, []):
                    index[key].append(town)
    for matches in index.values():
        matches.sort(key=lambda t: (t["kind"] == "city", t["population"]), reverse=True)
    return index, towns


def _split_country(query: str) -> tuple[str, str | None]:
    head, _, tail = query.rpartition(",")
    code = COUNTRY_WORDS.get(normal(tail))
    return (head.strip(), code) if head.strip() and code else (query, None)


def _region_key(name: str) -> str:
    return re.sub(r"\s+(?:region|county|district)$", "", normal(name))


def find_towns(name: str, country: str | None = None) -> list[dict]:
    """Listed towns with this name, the biggest first. "Kayunga, Mukono" keeps
    only the one in that region, county or district."""
    head, _, region = name.partition(",")
    found = [t for t in _towns()[0].get(normal(head), []) if country in (None, t["country"])]
    if region.strip():
        found = [t for t in found if t["region"] and _region_key(t["region"]) == _region_key(region)]
    return found


def suggestions(query: str, limit: int = 3) -> tuple[str, ...]:
    key = normal(_split_country(query)[0])
    index, _ = _towns()
    starts = [k for k in index if k.startswith(key)] if len(key) >= 3 else []
    starts.sort(key=lambda k: index[k][0]["population"], reverse=True)
    close = difflib.get_close_matches(key, index, n=limit, cutoff=0.75)
    return tuple(dict.fromkeys(index[k][0]["names"][0] for k in starts + close))[:limit]


def _town_label(town: dict, with_region: bool = False) -> str:
    parts = [town["names"][0], town["region"] if with_region else None, COUNTRIES["en"][town["country"]]]
    return ", ".join(p for p in parts if p)


def _town_place(query: str, towns: list[dict], notice: str | None = None) -> Place:
    town = towns[0]
    others = [t for t in towns[1:]
              if haversine_km(t["lng"], t["lat"], town["lng"], town["lat"]) > SAME_TOWN_KM
              and not (town["kind"] == "city" and (t["kind"] != "city" or t["population"] * 10 < town["population"]))]
    if others and not notice:
        values = {"others": "; ".join(_town_label(t, True) for t in (town, *others)), "query": query.split(",")[0]}
        return Place(query, _town_label(town, True), town["lng"], town["lat"], "several_towns", values)
    return Place(query, _town_label(town), town["lng"], town["lat"], notice)


# Nominatim's usage policy allows one request a second and asks for caching. It
# blocks callers that ignore this. Both limits are per process.
LOOKUP_GAP_S = 1.0
LOOKUP_MAX_WAIT_S = 8.0
LOOKUP_KEEP_S = 24 * 3600
LOOKUP_KEEP_MAX = 5000
_lookups: dict[tuple, tuple[float, list[dict]]] = {}
_next_lookup_at = 0.0


async def _wait_turn(query: str) -> None:
    global _next_lookup_at
    now = time.monotonic()
    turn = max(now, _next_lookup_at)
    if turn - now > LOOKUP_MAX_WAIT_S:
        raise GeocodingUnavailable(f"Too many lookups waiting, gave up on {query!r}")
    _next_lookup_at = turn + LOOKUP_GAP_S
    await asyncio.sleep(turn - now)


async def _search(client: httpx.AsyncClient, query: str, countries: tuple[str, ...] = ()) -> list[dict]:
    key = (" ".join(query.casefold().split()), countries)
    kept = _lookups.get(key)
    if kept and time.monotonic() - kept[0] < LOOKUP_KEEP_S:
        return kept[1]
    await _wait_turn(query)
    found = await _request(client, query, countries)
    _lookups.pop(key, None)
    while len(_lookups) >= LOOKUP_KEEP_MAX:
        del _lookups[next(iter(_lookups))]
    _lookups[key] = (time.monotonic(), found)
    return found


async def _request(client: httpx.AsyncClient, query: str, countries: tuple[str, ...]) -> list[dict]:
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
    box = result.get("boundingbox")
    return {
        "name": result.get("name") or "",
        "kind": kind,
        "box": [float(x) for x in box] if box else None,
        "lng": float(result["lon"]),
        "lat": float(result["lat"]),
        "importance": float(result.get("importance") or 0),
        "group": group,
        "country": (address.get("country_code") or "").upper(),
        "label": ", ".join(dict.fromkeys(p for p in parts if p)),
    }


def _inside(place: dict, area: dict) -> bool:
    if not area["box"]:
        return False
    south, north, west, east = area["box"]
    return south <= place["lat"] <= north and west <= place["lng"] <= east


def choose(results: list[dict]) -> dict | None:
    """The result a customer most likely meant. Nominatim ranks a region above the
    town it is named after, so towns are preferred. A hamlet is not: it may share
    its name with a lake, or with a district at the other end of the country."""
    best = {}
    for r in results:
        if r["group"] not in best or r["importance"] > best[r["group"]]["importance"]:
            best[r["group"]] = r
    area, district = best.get("area"), best.get("district")
    for group in ("settlement", "site"):
        pick = best.get(group)
        if not pick:
            continue
        weak = pick["importance"] < WEAK_MATCH
        if weak and area and area["importance"] > pick["importance"] + MUCH_BIGGER:
            continue
        if weak and district and district["importance"] > pick["importance"] and not _inside(pick, district):
            continue
        return pick
    return max((a for a in (area, district) if a), key=lambda r: r["importance"], default=None)


async def _border_post(db: AsyncSession, query: str, name: str, country: str | None) -> Place | None:
    """With a country ("Malaba, Kenya") the customer means that side of the border,
    whichever side our point for the post is on."""
    rows = await db.execute(
        text("""
            SELECT name, name_sw, country_from, country_to, ST_X(location) AS lng, ST_Y(location) AS lat
            FROM checkpoints
            WHERE lower(:query) IN (lower(name), lower(name_sw), replace(lower(name), ' border', ''))
            LIMIT 1
        """),
        {"query": name},
    )
    row = rows.fetchone()
    if row is None or country not in (None, row.country_from, row.country_to):
        return None
    if country is None:
        return Place(query, row.name, row.lng, row.lat, name_sw=row.name_sw, post=row.name)
    en, sw = (f"{n}, {COUNTRIES[lang][country]}" for n, lang in ((row.name.removesuffix(" Border"), "en"), (row.name_sw, "sw")))
    return Place(query, en, row.lng, row.lat, name_sw=sw, side_of_border=country)


async def _say_if_on_both_sides(db: AsyncSession, place: Place, town: dict) -> Place:
    """Busia, Malaba and Namanga are one town in two countries. The side decides
    whether the truck waits at the border, so the customer has to know it."""
    rows = await db.execute(
        text("""
            SELECT country_from, country_to FROM checkpoints
            WHERE lower(name) IN (lower(:town), lower(:town) || ' border')
            LIMIT 1
        """),
        {"town": town["names"][0]},
    )
    post = rows.fetchone()
    pair = {post.country_from, post.country_to} if post else set()
    if place.notice or town["country"] not in pair or not pair <= set(COVERED):
        return place
    (other,) = pair - {town["country"]}
    values = {"query": town["names"][0], "other": f"{town['names'][0]}, {COUNTRIES['en'][other]}"}
    return replace(place, notice="both_sides", notice_values=values)


async def _in_covered_country(db: AsyncSession, lng: float, lat: float) -> bool:
    """About 1 km of slack, for quays and beaches just off the simplified outline."""
    rows = await db.execute(
        text("""
            SELECT 1 FROM country_areas
            WHERE ST_DWithin(geom, ST_SetSRID(ST_MakePoint(:lng, :lat), 4326), 0.01)
            LIMIT 1
        """),
        {"lng": lng, "lat": lat},
    )
    return rows.fetchone() is not None


async def resolve(db: AsyncSession, query: str, side: str, client: httpx.AsyncClient | None = None) -> Place:
    point = COORDINATES.match(query)
    if point:
        lat, lng = float(point[1]), float(point[2])
        name = f"{lat:g}, {lng:g}"
        if not await _in_covered_country(db, lng, lat):
            raise RouteProblem("outside_point", side, name=name)
        return Place(query, name, lng, lat)

    name, country = _split_country(query)
    towns = find_towns(name, country) or find_towns(TOWN_WORDS.sub("", normal(name)), country)
    if towns and (country or "," in name or towns[0]["kind"] == "city"):
        return _town_place(query, towns)
    if towns:
        return await _say_if_on_both_sides(db, await _unless_abroad(client, query, towns, side), towns[0])

    post = await _border_post(db, query, name, country)
    if post:
        return post

    towns = find_towns(SITE_WORDS.sub("", normal(name)), country)
    if towns:
        return _town_place(query, towns, "approximate")

    async with _session(client) as client:
        return await _ask_nominatim(client, query, country, side)


@asynccontextmanager
async def _session(client: httpx.AsyncClient | None):
    if client is not None:
        yield client
        return
    async with httpx.AsyncClient() as own:
        yield own


async def _far_bigger_abroad(client: httpx.AsyncClient, query: str, local: float, floor: float = 0.0) -> dict | None:
    """A town or region outside the covered countries with exactly this name and a
    much higher score than the local match: Lusaka in Zambia, not the Lusakas in
    Kenya and Uganda."""
    found = await _search(client, query)
    wanted = TOWN_WORDS.sub("", normal(query.split(",")[0]))
    local = max([local, *(r["importance"] for r in found if r["country"] in COVERED)])
    abroad = [r for r in found if r["country"] not in COVERED and r["group"] != "site"
              and TOWN_WORDS.sub("", normal(r["name"])) == wanted
              and not (floor and (r["group"] == "district" or r["kind"] in TOO_SMALL_ABROAD))
              and r["importance"] >= max(floor, local + MUCH_BIGGER)]
    return max(abroad, key=lambda r: r["importance"], default=None)


async def _unless_abroad(client: httpx.AsyncClient | None, query: str, towns: list[dict], side: str) -> Place:
    """Small towns on our own list can share a name with a capital abroad. If the
    lookup service is down the town is still a fair answer: the reply names it."""
    try:
        async with _session(client) as client:
            abroad = await _far_bigger_abroad(client, query, 0.0, FAMOUS)
    except GeocodingUnavailable:
        logger.warning("Could not check %r for a namesake abroad", query, exc_info=True)
        abroad = None
    if abroad:
        raise RouteProblem("outside", side, query=query, name=abroad["label"], country=towns[0]["country"])
    return _town_place(query, towns)


def _similar_town(query: str) -> str | None:
    key = normal(_split_country(query)[0])
    index, _ = _towns()
    close = difflib.get_close_matches(key, index, n=1, cutoff=CLOSE_SPELLING)
    return _town_label(index[close[0]][0]) if close else None


async def _ask_nominatim(client: httpx.AsyncClient, query: str, country: str | None, side: str) -> Place:
    found = choose(await _search(client, query, (country,) if country else COVERED))

    if country is None and (found is None or found["importance"] < WEAK_MATCH):
        abroad = await _far_bigger_abroad(client, query, found["importance"] if found else WEAK_MATCH)
        if abroad:
            home = found["country"] if found and found["group"] == "settlement" else None
            raise RouteProblem("outside", side, suggestions(query), query=query, name=abroad["label"], country=home)

    if found is None:
        raise RouteProblem("not_found", side, suggestions(query), query=query)
    if found["kind"] == "island":
        raise RouteProblem("island", side, query=query)
    if found["group"] == "area":
        raise RouteProblem("area", side, query=query, name=found["label"])

    notice, values = None, {}
    similar = _similar_town(query) if found["group"] == "settlement" and found["importance"] < WEAK_MATCH else None
    if found["group"] == "district":
        notice = "approximate_district"
    elif similar:
        notice, values = "similar_town", {"other": similar}
    return Place(query, found["label"], found["lng"], found["lat"], notice, values)
