import os
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path
from typing import Any, List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_SQLITE_ABS_PATH = str((BACKEND_DIR / "liquidquant_dev.db").resolve())


def _read_streamlit_secret(key: str) -> Optional[str]:
    """Safely read a top-level or [database]/[auth] secret from Streamlit when running in Streamlit."""
    try:
        import streamlit as st  # local import so FastAPI/CLI/alembic never require streamlit at import time

        secrets = getattr(st, "secrets", None)
        if secrets is None:
            return None
        # Probe carefully because st.secrets raises when no secrets.toml exists
        if key in secrets:
            val = secrets[key]
            return str(val) if val is not None else None
        for section in ("database", "auth", "app"):
            if section in secrets and isinstance(secrets[section], Mapping) and key in secrets[section]:
                val = secrets[section][key]
                return str(val) if val is not None else None
    except Exception:
        return None
    return None


def _resolve_setting(key: str, current_value: Any) -> Any:
    """Priority: explicit os.environ > st.secrets > .env / default."""
    if key in os.environ and os.environ[key] != "":
        return os.environ[key]
    sec = _read_streamlit_secret(key)
    if sec is not None and sec != "":
        return sec
    return current_value


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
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

    def model_post_init(self, __context: Any) -> None:
        # Merge Streamlit secrets when not explicitly overridden by os.environ
        for field_name in (
            "ENVIRONMENT",
            "JWT_SECRET_KEY",
            "API_ADMIN_KEY",
            "DATABASE_URL",
            "SQLITE_PATH",
            "CORS_ORIGINS",
            "MARKET_DATA_PRIMARY",
        ):
            resolved = _resolve_setting(field_name, getattr(self, field_name))
            object.__setattr__(self, field_name, resolved)

        for bool_field in ("DEBUG", "DEV_SQLITE_FALLBACK", "NEWS_RSS_ENABLED"):
            resolved = _resolve_setting(bool_field, getattr(self, bool_field))
            if isinstance(resolved, str):
                resolved = resolved.strip().lower() in ("1", "true", "yes", "on")
            object.__setattr__(self, bool_field, bool(resolved))

        for int_field in ("ACCESS_TOKEN_EXPIRE_MINUTES", "MARKET_DATA_CACHE_SECONDS", "MARKET_DATA_RATE_LIMIT_PER_MIN"):
            resolved = _resolve_setting(int_field, getattr(self, int_field))
            if isinstance(resolved, str) and resolved.strip().isdigit():
                object.__setattr__(self, int_field, int(resolved.strip()))

        # Normalize default relative SQLite path so running from repo root or backend/ uses the same dev DB
        if self.SQLITE_PATH in ("./liquidquant_dev.db", "liquidquant_dev.db"):
            object.__setattr__(self, "SQLITE_PATH", DEFAULT_SQLITE_ABS_PATH)

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.strip().lower() == "production"

    @property
    def has_external_database_secret(self) -> bool:
        sec_url = _read_streamlit_secret("DATABASE_URL")
        return bool(sec_url and sec_url.strip())

    @property
    def normalized_database_url(self) -> str:
        url = self.DATABASE_URL.strip()
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://") :]
        if url.startswith("postgresql://"):
            return "postgresql+psycopg://" + url[len("postgresql://") :]
        if url.startswith("postgresql+psycopg2://"):
            return "postgresql+psycopg://" + url[len("postgresql+psycopg2://") :]
        return url

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
