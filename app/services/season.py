"""Seasonal calendar for East African freight — pure, no DB."""
from datetime import date

from app.schemas.route import SeasonInfo
from app.services.messages import say

# Tanzanian Swahili seasons. Kipupwe is the cool dry season (Jun-Sep);
# Kiangazi is the hot dry season (Jan-Feb).
_SEASONS = {
    **dict.fromkeys((3, 4, 5), ("Long Rains (Masika)", "high")),
    **dict.fromkeys((10, 11, 12), ("Short Rains (Vuli)", "moderate")),
    **dict.fromkeys((6, 7, 8, 9), ("Dry Season (Kipupwe)", "low")),
    **dict.fromkeys((1, 2), ("Dry Season (Kiangazi)", "low")),
}


_SWAHILI = {
    "Long Rains (Masika)": "Masika (mvua za muda mrefu)",
    "Short Rains (Vuli)": "Vuli (mvua za muda mfupi)",
    "Dry Season (Kipupwe)": "Kipupwe (msimu wa baridi na ukavu)",
    "Dry Season (Kiangazi)": "Kiangazi (msimu wa joto na ukavu)",
}


def season_for(departure: date, lang: str = "en") -> SeasonInfo:
    name, risk = _SEASONS[departure.month]
    return SeasonInfo(
        name=_SWAHILI[name] if lang == "sw" else name,
        risk_level=risk,
        warning=None if risk == "low" else say(f"season_{risk}", lang),
    )
