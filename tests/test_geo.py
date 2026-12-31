"""Pure geometry helpers — no dependencies beyond the stdlib."""
import math

import pytest

from app.services.geo import haversine_km, route_wkt


def test_haversine_dar_to_dodoma_is_about_400km():
    # Dar es Salaam (39.28, -6.79) to Dodoma (35.74, -6.17): ~398 km great-circle
    d = haversine_km(39.2833, -6.7924, 35.7395, -6.1630)
    assert 390 < d < 405


def test_haversine_zero_for_same_point():
    assert haversine_km(36.8, -1.3, 36.8, -1.3) == 0


def test_route_wkt_empty_is_none():
    assert route_wkt([]) is None


def test_route_wkt_single_point_is_a_point_not_an_invalid_linestring():
    # PostGIS rejects LINESTRING with one point ("geometry requires more points")
    assert route_wkt([(39.28, -6.79)]) == "POINT(39.28 -6.79)"


def test_route_wkt_keeps_every_point_in_order():
    pts = [(30.0 + i * 0.01, -6.0) for i in range(500)]
    wkt = route_wkt(pts)
    assert wkt.startswith("LINESTRING(") and wkt.count(",") == 499
    assert wkt.endswith(f"{30.0 + 499 * 0.01!r} -6.0)")


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_route_wkt_rejects_non_finite(bad):
    with pytest.raises(ValueError):
        route_wkt([(39.0, -6.0), (bad, -6.1)])
