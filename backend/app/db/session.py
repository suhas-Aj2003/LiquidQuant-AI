import re
from pathlib import Path
from typing import Any, Dict, Generator, Optional, Tuple
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.logging_config import logger

_CREDENTIAL_URL_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://[^:@/\s]+):([^@/\s]+)@")


def sanitize_db_error(exc: Any) -> str:
    """Redact credentials, passwords, and secrets from exception messages."""
    msg = str(exc) if exc is not None else "Unknown database error"
    msg = _CREDENTIAL_URL_RE.sub(r"\1:***@", msg)
    try:
        settings = get_settings()
        for secret_val in (settings.DATABASE_URL, settings.JWT_SECRET_KEY, settings.API_ADMIN_KEY):
            if secret_val and len(secret_val) > 6 and secret_val in msg:
                msg = msg.replace(secret_val, "***REDACTED***")
    except Exception:
        pass
    return msg


def _is_strict_postgres_mode() -> bool:
    settings = get_settings()
    if settings.is_production or not settings.DEV_SQLITE_FALLBACK:
        return True
    if settings.has_external_database_secret:
        return True
    return False


def _build_engine() -> Tuple[Optional[Engine], str, Optional[str]]:
    settings = get_settings()
    db_url = settings.normalized_database_url
    strict_mode = _is_strict_postgres_mode()

    if db_url.startswith("postgresql"):
        try:
            eng = create_engine(
                db_url,
                pool_pre_ping=True,
                pool_size=5,
                max_overflow=10,
                pool_recycle=300,
                connect_args={"connect_timeout": 10 if strict_mode else 2},
            )
            with eng.connect() as conn:
                conn.execute(text("SELECT 1"))
            logger.info("Connected to PostgreSQL database successfully.")
            return eng, "postgresql", None
        except Exception as exc:
            safe_err = sanitize_db_error(exc)
            if strict_mode:
                logger.error("PostgreSQL connection failed in strict/production mode: %s", safe_err)
                return None, "unavailable", (
                    f"PostgreSQL connection failed in production/strict mode (SQLite fallback disabled): {safe_err}"
                )
            logger.warning(
                "PostgreSQL unavailable (%s). Falling back to local SQLite dev database at %s.",
                safe_err,
                settings.SQLITE_PATH,
            )
    elif strict_mode and db_url.startswith("sqlite"):
        logger.warning("Running in strict/production mode with explicit SQLite URL.")

    sqlite_file = Path(settings.SQLITE_PATH)
    sqlite_file.parent.mkdir(parents=True, exist_ok=True)
    sqlite_url = f"sqlite:///{sqlite_file.as_posix()}"
    eng = create_engine(
        sqlite_url,
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )
    return eng, "sqlite", None


engine, ACTIVE_DB_BACKEND, DB_INIT_ERROR = _build_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def reinitialize_database_engine() -> Tuple[Optional[Engine], str, Optional[str]]:
    """Rebuild engine after configuration/secrets updates without exposing credentials."""
    global engine, ACTIVE_DB_BACKEND, DB_INIT_ERROR
    if engine is not None:
        try:
            engine.dispose()
        except Exception:
            pass
    get_settings.cache_clear()
    engine, ACTIVE_DB_BACKEND, DB_INIT_ERROR = _build_engine()
    SessionLocal.configure(bind=engine)
    return engine, ACTIVE_DB_BACKEND, DB_INIT_ERROR


def get_db_diagnostics() -> Dict[str, Any]:
    """Return safe, redacted database health diagnostics for UI and monitoring."""
    settings = get_settings()
    connected = False
    tables_count = 0
    alembic_rev = None
    error_msg = DB_INIT_ERROR

    if engine is not None:
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
                connected = True
                insp = inspect(conn)
                tables = insp.get_table_names()
                tables_count = len(tables)
                if "alembic_version" in tables:
                    row = conn.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).first()
                    alembic_rev = row[0] if row else None
        except Exception as exc:
            error_msg = sanitize_db_error(exc)

    return {
        "backend": ACTIVE_DB_BACKEND,
        "connected": connected,
        "environment": settings.ENVIRONMENT,
        "strict_postgres_mode": _is_strict_postgres_mode(),
        "sqlite_fallback_enabled": settings.DEV_SQLITE_FALLBACK and not _is_strict_postgres_mode(),
        "tables_count": tables_count,
        "alembic_revision": alembic_rev,
        "error": error_msg,
    }


def get_db() -> Generator[Session, None, None]:
    if engine is None:
        raise RuntimeError(DB_INIT_ERROR or "Database engine is unavailable.")
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
