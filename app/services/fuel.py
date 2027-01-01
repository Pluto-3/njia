from app.schemas.route import Checkpoint, Estimates, RouteOption

# Litres per 100km by truck class on quality-adjusted road
CONSUMPTION_BASE = {
    "rigid": 28.0,
    "semi": 38.0,
    "tanker": 42.0,
}

TZS_PER_LITRE = 3200  # approximate — should come from config/DB


def _hours(value: float) -> float:
    return round(value, 1) if value >= 1 else max(0.01, round(value, 2))


async def estimate(truck_class: str, route: RouteOption, checkpoints: list[Checkpoint]) -> Estimates:
    base = CONSUMPTION_BASE.get(truck_class, 38.0)
    avg_quality = sum(w.road_quality_score for w in route.waypoints) / max(len(route.waypoints), 1)
    # poor roads increase consumption — inverse quality scaling
    quality_multiplier = 1.0 + (1.0 - avg_quality) * 0.4

    litres = (route.distance_km / 100) * base * quality_multiplier
    cost_tzs = litres * TZS_PER_LITRE

    # Same speeds as the routing engine: 20 km/h on the worst road, 80 on the
    # best. 80 is already the truck's top speed, so this is the shortest time.
    speed_kmh = 60 * avg_quality + 20
    hours = route.distance_km / speed_kmh

    crossed = [c for c in checkpoints if c.crossed]
    waits = sum(c.avg_wait_hours for c in crossed if c.avg_wait_hours is not None)

    return Estimates(
        transit_hours_min=_hours(hours),
        transit_hours_max=_hours(hours * 1.3),
        border_wait_hours=round(waits, 1),
        border_waits_unknown=sum(c.avg_wait_hours is None for c in crossed),
        total_hours_min=_hours(hours + waits),
        total_hours_max=_hours(hours * 1.3 + waits),
        fuel_litres=round(litres, 1),
        fuel_cost_tzs=round(cost_tzs, 0),
    )
