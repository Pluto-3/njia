"""Seasonal calendar — needs only pydantic."""
from datetime import date

import pytest

from app.services.season import season_for


@pytest.mark.parametrize("month", [6, 7, 8, 9])
def test_june_to_september_is_kipupwe_cool_dry(month):
    s = season_for(date(2027, month, 15))
    assert "Kipupwe" in s.name and s.risk_level == "low"


@pytest.mark.parametrize("month", [1, 2])
def test_january_february_is_kiangazi_hot_dry(month):
    s = season_for(date(2027, month, 15))
    assert "Kiangazi" in s.name and s.risk_level == "low"


@pytest.mark.parametrize("month,name,risk", [
    (3, "Masika", "high"), (4, "Masika", "high"), (5, "Masika", "high"),
    (10, "Vuli", "moderate"), (11, "Vuli", "moderate"), (12, "Vuli", "moderate"),
])
def test_rainy_seasons(month, name, risk):
    s = season_for(date(2027, month, 1))
    assert name in s.name and s.risk_level == risk


def test_every_month_has_a_season():
    for m in range(1, 13):
        season_for(date(2027, m, 1))
