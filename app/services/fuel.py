from app.schemas.route import RouteOption, Estimates

# Litres per 100km by truck class on quality-adjusted road
CONSUMPTION_BASE = {
    "rigid": 28.0,
    "semi": 38.0,
    "tanker": 42.0,
}

TZS_PER_LITRE = 3200  # approximate — should come from config/DB


async def estimate(truck_class: str, route: RouteOption) -> Estimates:
    base = CONSUMPTION_BASE.get(truck_class, 38.0)
    avg_quality = sum(w.road_quality_score for w in route.waypoints) / max(len(route.waypoints), 1)
    # poor roads increase consumption — inverse quality scaling
    quality_multiplier = 1.0 + (1.0 - avg_quality) * 0.4

    litres = (route.distance_km / 100) * base * quality_multiplier
    cost_tzs = litres * TZS_PER_LITRE

    # transit time: rough estimate 60km/h adjusted for road quality
    speed_kmh = 60 * avg_quality + 20
    hours = route.distance_km / speed_kmh

    return Estimates(
        transit_hours_min=round(hours * 0.9, 1),
        transit_hours_max=round(hours * 1.3, 1),
        fuel_litres=round(litres, 1),
        fuel_cost_tzs=round(cost_tzs, 0),
    )
