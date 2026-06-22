from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_VERSION: str = "1.0.0"
    DATABASE_URL: str
    API_KEY_HEADER: str = "Authorization"
    FREE_TIER_DAILY_LIMIT: int = 100
    PAID_TIER_DAILY_LIMIT: int = 10000

    class Config:
        env_file = ".env"


settings = Settings()
