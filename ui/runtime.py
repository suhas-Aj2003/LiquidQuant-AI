from __future__ import annotations

import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Dict, Generator, List, Optional, Tuple

import streamlit as st

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"


def ensure_backend_path() -> None:
    backend_str = str(BACKEND_DIR)
    if backend_str not in sys.path:
        sys.path.insert(0, backend_str)


ensure_backend_path()

from app.core.config import get_settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import (  # noqa: E402
    SessionLocal,
    engine,
    get_db_diagnostics,
    reinitialize_database_engine,
    sanitize_db_error,
)
from app.services.auth_service import (  # noqa: E402
    resolve_user_from_token,
    serialize_user,
)
from app.services.forecasting import load_trained_models, sync_model_performance_to_db  # noqa: E402
from app.services.market_data import (  # noqa: E402
    get_indian_market_status,
    get_market_overview,
    get_quote_snapshot,
    get_stock_history_payload,
    list_instruments_filtered,
    seed_instruments,
)


@st.cache_resource(show_spinner="Loading trained ML models (Random Forest, XGBoost, LSTM, Linear Regression)...")
def get_cached_ml_bundle() -> Dict[str, Any]:
    return load_trained_models()


@st.cache_resource(show_spinner=False)
def _finalize_startup_once() -> Dict[str, Any]:
    """Run one-time post-schema startup seeding and ML performance sync once DB is ready."""
    db = SessionLocal()
    try:
        seed_instruments(db)
        try:
            sync_model_performance_to_db(db)
        except Exception:
            pass
    finally:
        db.close()

    return {
        "ready": True,
        "schema_ready": True,
        "diagnostics": get_db_diagnostics(),
        "error": None,
    }


def initialize_application_once() -> Dict[str, Any]:
    """
    Process startup check.
    - Never caches transient connection failures or unmigrated schema errors permanently.
    - Never runs Alembic migrations on every Streamlit rerun.
    - Never silently falls back to SQLite in production.
    - Bootstraps local SQLite dev tables automatically only when in dev SQLite mode.
    """
    diag = get_db_diagnostics()
    if not diag["connected"] or engine is None:
        return {
            "ready": False,
            "schema_ready": False,
            "diagnostics": diag,
            "error": diag.get("error") or "Database connection unavailable.",
        }

    if diag["tables_count"] == 0:
        if diag["backend"] == "sqlite":
            Base.metadata.create_all(bind=engine)
            diag = get_db_diagnostics()
        else:
            return {
                "ready": False,
                "schema_ready": False,
                "diagnostics": diag,
                "error": (
                    "PostgreSQL connected, but database tables have not been created yet. "
                    "Run `alembic upgrade head` (or `python scripts/init_db.py`) once before launching, "
                    "or use Settings & Account -> Database Setup with your Admin Key."
                ),
            }

    return _finalize_startup_once()


initialize_application_once.clear = _finalize_startup_once.clear


@contextmanager
def db_session() -> Generator[Any, None, None]:
    diag = get_db_diagnostics()
    if engine is None or not diag["connected"]:
        raise RuntimeError(diag.get("error") or "Database engine is unavailable.")
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def safe_service_call(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Tuple[Optional[Any], Optional[str]]:
    """Run a backend service call safely, returning (result, sanitized_error)."""
    try:
        return fn(*args, **kwargs), None
    except Exception as exc:
        return None, sanitize_db_error(exc)


def init_session_state() -> None:
    defaults: Dict[str, Any] = {
        "selected_symbol": "RELIANCE.NS",
        "beginner_mode": True,
        "preferred_exchange": "All",
        "risk_category": "Moderate",
        "risk_profile_id": None,
        "auth_token": None,
        "current_user": None,
        "admin_verified": False,
        "market_refresh_nonce": 0,
        "auto_refresh_enabled": False,
        "memo_cache": {},
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

    # Re-hydrate user session from stored JWT token if needed
    if st.session_state["auth_token"] and not st.session_state["current_user"]:
        try:
            with db_session() as db:
                user = resolve_user_from_token(db, st.session_state["auth_token"])
                if user:
                    user_dict = serialize_user(user)
                    st.session_state["current_user"] = user_dict
                    st.session_state["beginner_mode"] = user_dict["beginner_mode"]
                else:
                    st.session_state["auth_token"] = None
        except Exception:
            pass


def get_active_user() -> Optional[Dict[str, Any]]:
    return st.session_state.get("current_user")


def get_active_user_id() -> Optional[int]:
    user = get_active_user()
    return int(user["id"]) if user and "id" in user else None


def set_authenticated_session(auth_payload: Dict[str, Any]) -> None:
    user_dict = auth_payload["user"]
    st.session_state["auth_token"] = auth_payload["access_token"]
    st.session_state["current_user"] = user_dict
    if "beginner_mode" in user_dict:
        st.session_state["beginner_mode"] = bool(user_dict["beginner_mode"])
    if "preferred_exchange" in user_dict:
        st.session_state["preferred_exchange"] = user_dict["preferred_exchange"]
    if str(user_dict.get("role", "")).lower() == "admin":
        st.session_state["admin_verified"] = True


def clear_authenticated_session() -> None:
    st.session_state["auth_token"] = None
    st.session_state["current_user"] = None
    st.session_state["admin_verified"] = False


def memoized_compute(
    cache_key: str,
    signature: Any,
    compute_fn: Callable[[], Any],
    *,
    force: bool = False,
) -> Tuple[Optional[Any], Optional[str]]:
    """
    Prevent Streamlit reruns from re-executing DB-writing analytical engines unnecessarily
    while immediately computing on initial visit, parameter change, or explicit refresh button.
    """
    memo: Dict[str, Dict[str, Any]] = st.session_state.setdefault("memo_cache", {})
    entry = memo.get(cache_key)
    if not force and entry is not None and entry.get("sig") == signature:
        return entry.get("data"), None
    data, err = safe_service_call(compute_fn)
    if err is None and data is not None:
        memo[cache_key] = {"sig": signature, "data": data}
    return data, err


def clear_memo_cache(prefix: Optional[str] = None) -> None:
    memo: Dict[str, Any] = st.session_state.setdefault("memo_cache", {})
    if prefix is None:
        memo.clear()
    else:
        for k in [key for key in memo if key.startswith(prefix)]:
            memo.pop(k, None)


@st.cache_data(ttl=60, show_spinner=False)
def cached_market_overview(refresh_nonce: int = 0) -> Dict[str, Any]:
    with db_session() as db:
        return get_market_overview(db, force_refresh=False)


@st.cache_data(ttl=120, show_spinner=False)
def cached_instruments(q: str = "", exchange: str = "") -> List[Dict[str, Any]]:
    exch = "" if exchange in ("", "All") else exchange
    with db_session() as db:
        return list_instruments_filtered(db, q=q, exchange=exch)


@st.cache_data(ttl=60, show_spinner=False)
def cached_quote(symbol: str, refresh_nonce: int = 0) -> Dict[str, Any]:
    with db_session() as db:
        return get_quote_snapshot(db, symbol)


@st.cache_data(ttl=120, show_spinner=False)
def cached_history(symbol: str, period: str = "6mo", refresh_nonce: int = 0) -> Dict[str, Any]:
    with db_session() as db:
        return get_stock_history_payload(db, symbol, period=period, force_refresh=False)


def trigger_market_refresh() -> None:
    st.session_state["market_refresh_nonce"] = int(st.session_state.get("market_refresh_nonce", 0)) + 1
    cached_market_overview.clear()
    cached_quote.clear()
    cached_history.clear()
    clear_memo_cache()


def run_db_schema_upgrade_once() -> Tuple[bool, str]:
    """Controlled Alembic schema setup for admin use when Postgres starts empty."""
    import os
    import subprocess

    settings = get_settings()
    env = os.environ.copy()
    env["DATABASE_URL"] = settings.normalized_database_url
    env["ENVIRONMENT"] = settings.ENVIRONMENT
    env["DEV_SQLITE_FALLBACK"] = "true" if settings.DEV_SQLITE_FALLBACK else "false"
    res = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        return False, sanitize_db_error(res.stderr or res.stdout or "Alembic migration failed.")
    reinitialize_database_engine()
    initialize_application_once.clear()
    _finalize_startup_once()
    return True, "Alembic migrations applied and instruments seeded successfully."


def get_market_status_badge() -> Dict[str, Any]:
    return get_indian_market_status()
