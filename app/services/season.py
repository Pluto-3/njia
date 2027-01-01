"""Seasonal calendar for East African freight — pure, no DB."""
from datetime import date

from app.schemas.route import SeasonInfo

# Tanzanian Swahili seasons. Kipupwe is the cool dry season (Jun-Sep);
# Kiangazi is the hot dry season (Jan-Feb).
_SEASONS = {
    **dict.fromkeys((3, 4, 5), ("Long Rains (Masika)", "high")),
    **dict.fromkeys((10, 11, 12), ("Short Rains (Vuli)", "moderate")),
    **dict.fromkeys((6, 7, 8, 9), ("Dry Season (Kipupwe)", "low")),
    **dict.fromkeys((1, 2), ("Dry Season (Kiangazi)", "low")),
}


def season_for(departure: date) -> SeasonInfo:
    name, risk = _SEASONS[departure.month]
    return SeasonInfo(name=name, risk_level=risk)
