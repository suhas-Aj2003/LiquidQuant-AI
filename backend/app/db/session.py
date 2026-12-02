from pathlib import Path
from typing import Generator
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.logging_config import logger

settings = get_settings()


def _build_engine():
    db_url = settings.normalized_database_url
    if db_url.startswith("postgresql"):
        try:
            eng = create_engine(
                db_url,
                pool_pre_ping=True,
                pool_size=10,
                max_overflow=20,
                connect_args={"connect_timeout": 3},
            )
            with eng.connect() as conn:
                conn.execute(text("SELECT 1"))
            logger.info("Connected to PostgreSQL database successfully.")
            return eng, "postgresql"
        except Exception as exc:
            if not settings.DEV_SQLITE_FALLBACK or settings.ENVIRONMENT == "production":
                logger.error("PostgreSQL connection failed in strict/production mode: %s", exc)
                raise
            logger.warning(
                "PostgreSQL unavailable (%s). Falling back to local SQLite dev database at %s.",
                exc,
                settings.SQLITE_PATH,
            )

    sqlite_file = Path(settings.SQLITE_PATH)
    sqlite_file.parent.mkdir(parents=True, exist_ok=True)
    sqlite_url = f"sqlite:///{sqlite_file.as_posix()}"
    eng = create_engine(
        sqlite_url,
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )
    return eng, "sqlite"


engine, ACTIVE_DB_BACKEND = _build_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
