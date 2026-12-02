from functools import lru_cache
from typing import List
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "LiquidQuant AI - Stock Market Investment Planning & Predictive Analysis"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    API_PREFIX: str = "/api/v1"

    JWT_SECRET_KEY: str = "liquidquant-dev-only-secret-change-in-production-32chars"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 720
    API_ADMIN_KEY: str = "liquidquant-admin-dev-key"

    DATABASE_URL: str = "postgresql+psycopg://postgres:postgres@localhost:5432/liquidquant"
    DEV_SQLITE_FALLBACK: bool = True
    SQLITE_PATH: str = "./liquidquant_dev.db"

    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173"

    MARKET_DATA_PRIMARY: str = "yfinance"
    MARKET_DATA_CACHE_SECONDS: int = 60
    MARKET_DATA_RATE_LIMIT_PER_MIN: int = 30
    NEWS_RSS_ENABLED: bool = True
    RATE_LIMIT_DEFAULT: str = "120/minute"

    @property
    def normalized_database_url(self) -> str:
        url = self.DATABASE_URL.strip()
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://") :]
        if url.startswith("postgresql://"):
            return "postgresql+psycopg://" + url[len("postgresql://") :]
        return url

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
