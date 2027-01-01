"""Find where a route changes country, and which border post that is."""
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.route import Checkpoint, RouteOption
from app.services.geo import haversine_km, route_wkt
from app.services.messages import COUNTRIES, say

# A road that weaves along a border clips the other side for a few hundred
# metres without the truck ever crossing, so short visits are ignored.
MIN_STAY_KM = 2.0
# How far a listed post may be from the crossing and still be that post. Malaba
# and Busia, the closest pair, are 27 km apart.
POST_RADIUS_KM = 10.0
# A trip that ends this close to a post is going to the border.
AT_BORDER_KM = 5.0


@dataclass(frozen=True)
class Crossing:
    from_: str
    to: str
    lng: float
    lat: float


def find_crossings(points: list[tuple[float, float]], codes: list[str | None]) -> list[Crossing]:
    """`codes` holds the country of each point, None where no outline covers it
    (a lake, or a sliver between two outlines), which keeps the country before."""
    stays: list[dict] = []
    for i, code in enumerate(codes):
        step = haversine_km(*points[i - 1], *points[i]) if i else 0.0
        if stays and code in (None, stays[-1]["code"]):
            stays[-1]["km"] += step
        elif code is not None:
            stays.append({"code": code, "km": 0.0, "at": points[i]})

    kept: list[dict] = []
    for i, stay in enumerate(stays):
        ends_trip = i in (0, len(stays) - 1)
        if kept and kept[-1]["code"] == stay["code"]:
            kept[-1]["km"] += stay["km"]
        elif ends_trip or stay["km"] >= MIN_STAY_KM:
            kept.append(dict(stay))
    return [Crossing(a["code"], b["code"], *b["at"]) for a, b in zip(kept, kept[1:])]


async def countries_along(db: AsyncSession, points: list[tuple[float, float]]) -> list[str | None]:
    rows = await db.execute(
        text("""
            SELECT (SELECT a.code FROM country_areas a WHERE ST_Intersects(a.geom, p.geom) LIMIT 1) AS code
            FROM ST_DumpPoints(ST_GeomFromText(:wkt, 4326)) p
            ORDER BY p.path
        """),
        {"wkt": route_wkt(points)},
    )
    return [row.code for row in rows.fetchall()]


def _nearest(posts, lng: float, lat: float, within: float):
    near = [(haversine_km(lng, lat, p.lng, p.lat), p) for p in posts]
    near = [n for n in near if n[0] <= within]
    return min(near, key=lambda n: n[0])[1] if near else None


def _checkpoint(post, lang: str, crossed: bool) -> Checkpoint:
    sw = lang == "sw"
    return Checkpoint(
        name=(post.name_sw if sw and post.name_sw else post.name),
        lat=post.lat,
        lng=post.lng,
        avg_wait_hours=None if post.avg_wait_hours is None else float(post.avg_wait_hours),
        note=(post.notes_sw if sw and post.notes_sw else post.notes),
        crossed=crossed,
    )


async def get_for_route(db: AsyncSession, route: RouteOption, lang: str = "en") -> list[Checkpoint]:
    """Border posts in travel order: the ones the truck crosses, plus a post the
    trip starts or ends at without crossing."""
    if not route.waypoints:
        return []
    points = [(w.lng, w.lat) for w in route.waypoints]
    crossings = find_crossings(points, await countries_along(db, points))
    rows = await db.execute(
        text("""
            SELECT name, name_sw, country_from, country_to, ST_X(location) AS lng, ST_Y(location) AS lat,
                   avg_wait_hours, notes, notes_sw
            FROM checkpoints
        """)
    )
    posts = rows.fetchall()

    crossed, used = [], []
    for c in crossings:
        pair = {c.from_, c.to}
        post = _nearest([p for p in posts if {p.country_from, p.country_to} == pair], c.lng, c.lat, POST_RADIUS_KM)
        if post:
            used.append(post)
            crossed.append(_checkpoint(post, lang, True))
        else:
            label = COUNTRIES[lang]
            crossed.append(Checkpoint(
                name=say("unlisted_border", lang, from_=label[c.from_], to=label[c.to]),
                lat=c.lat, lng=c.lng, avg_wait_hours=None, crossed=True,
            ))

    start, end = (_nearest(posts, *p, AT_BORDER_KM) for p in (points[0], points[-1]))
    before = [_checkpoint(start, lang, False)] if start and start not in used else []
    after = [_checkpoint(end, lang, False)] if end and end not in used and end is not start else []
    return before + crossed + after
