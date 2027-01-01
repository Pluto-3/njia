from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_VERSION: str = "1.0.0"
    DATABASE_URL: str
    ROUTING_ENGINE: Literal["pgrouting", "osrm"] = "pgrouting"
    OSRM_URL: str = "http://localhost:5001"
    OSRM_TIMEOUT_SECONDS: float = 3.0
    API_KEY_HEADER: str = "Authorization"
    FREE_TIER_DAILY_LIMIT: int = 100
    PAID_TIER_DAILY_LIMIT: int = 10000
    # Max distance (km) between a geocoded place and the road vertex it snaps
    # to before the request is rejected as outside the network.
    MAX_SNAP_KM: float = 50.0

    model_config = SettingsConfigDict(env_file=".env")


settings = Settings()
