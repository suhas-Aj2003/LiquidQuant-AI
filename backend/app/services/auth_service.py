from __future__ import annotations

import re
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.core.security import (
    create_access_token,
    decode_access_token_safe,
    hash_password,
    verify_admin_secret,
    verify_password,
)
from app.db.models import StockInstrument, User, UserPreference, WatchlistItem
from app.services.audit_log import append_audit_event
from app.services.market_data import get_or_create_instrument, get_quote_snapshot, seed_instruments

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def serialize_user(user: User) -> Dict[str, Any]:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "beginner_mode": user.preferences.beginner_mode if user.preferences else True,
        "preferred_exchange": user.preferences.preferred_exchange if user.preferences else "NSE",
    }


def register_user_account(
    db: Session,
    *,
    email: str,
    full_name: str,
    password: str,
    role: str = "investor",
) -> Dict[str, Any]:
    norm_email = email.strip().lower()
    if not _EMAIL_RE.match(norm_email):
        raise ValueError("Please enter a valid email address.")
    clean_name = full_name.strip()
    if len(clean_name) < 2:
        raise ValueError("Full name must be at least 2 characters.")
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters.")

    existing = db.query(User).filter(User.email == norm_email).first()
    if existing:
        raise ValueError("An account with this email already exists.")

    user = User(
        email=norm_email,
        full_name=clean_name,
        password_hash=hash_password(password),
        role=role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    pref = UserPreference(user_id=user.id, beginner_mode=True, preferred_exchange="NSE")
    db.add(pref)
    db.commit()
    db.refresh(user)

    append_audit_event(
        db,
        event_type="USER_REGISTERED",
        actor=f"user:{user.id}",
        summary=f"Registered investor account ({user.role})",
        payload={"user_id": user.id, "role": user.role},
    )

    token = create_access_token(str(user.id), role=user.role)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": serialize_user(user),
    }


def authenticate_user_account(db: Session, *, email: str, password: str) -> Dict[str, Any]:
    norm_email = email.strip().lower()
    user = db.query(User).filter(User.email == norm_email).first()
    if not user or not user.is_active or not verify_password(password, user.password_hash):
        raise ValueError("Invalid email or password.")

    token = create_access_token(str(user.id), role=user.role)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": serialize_user(user),
    }


def resolve_user_from_token(db: Session, token: Optional[str]) -> Optional[User]:
    if not token:
        return None
    payload = decode_access_token_safe(token)
    if not payload:
        return None
    user_id = payload.get("sub")
    if not user_id:
        return None
    try:
        uid = int(user_id)
    except (TypeError, ValueError):
        return None
    user = db.query(User).filter(User.id == uid, User.is_active.is_(True)).first()
    return user


def update_user_preferences_service(
    db: Session,
    *,
    user_id: int,
    beginner_mode: bool,
    preferred_exchange: str = "NSE",
) -> Dict[str, Any]:
    exch = preferred_exchange.strip().upper()
    if exch not in ("NSE", "BSE"):
        raise ValueError("Preferred exchange must be NSE or BSE.")

    pref = db.query(UserPreference).filter(UserPreference.user_id == user_id).first()
    if not pref:
        pref = UserPreference(user_id=user_id)
        db.add(pref)
    pref.beginner_mode = bool(beginner_mode)
    pref.preferred_exchange = exch
    db.commit()
    return {"beginner_mode": pref.beginner_mode, "preferred_exchange": pref.preferred_exchange}


def get_user_watchlist_quotes(db: Session, user_id: Optional[int] = None) -> List[Dict[str, Any]]:
    seed_instruments(db)
    if user_id is not None:
        items = db.query(WatchlistItem).filter(WatchlistItem.user_id == user_id).all()
        symbols: List[str] = []
        for it in items:
            inst = db.query(StockInstrument).filter(StockInstrument.id == it.instrument_id).first()
            if inst:
                symbols.append(inst.symbol)
    else:
        symbols = ["RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ITC.NS"]

    quotes: List[Dict[str, Any]] = []
    for sym in symbols:
        try:
            quotes.append(get_quote_snapshot(db, sym))
        except Exception as exc:
            quotes.append({"symbol": sym, "error": str(exc)})
    return quotes


def add_user_watchlist_symbol(db: Session, *, symbol: str, user_id: Optional[int] = None) -> Dict[str, Any]:
    inst = get_or_create_instrument(db, symbol)
    if user_id is not None:
        exists = db.query(WatchlistItem).filter(
            WatchlistItem.user_id == user_id, WatchlistItem.instrument_id == inst.id
        ).first()
        if not exists:
            db.add(WatchlistItem(user_id=user_id, instrument_id=inst.id))
            db.commit()
    return {"added": inst.symbol, "quote": get_quote_snapshot(db, inst.symbol)}


def remove_user_watchlist_symbol(db: Session, *, symbol: str, user_id: Optional[int] = None) -> Dict[str, Any]:
    if user_id is not None:
        inst = db.query(StockInstrument).filter(StockInstrument.symbol == symbol.upper()).first()
        if inst:
            db.query(WatchlistItem).filter(
                WatchlistItem.user_id == user_id, WatchlistItem.instrument_id == inst.id
            ).delete()
            db.commit()
    return {"removed": symbol.upper()}


def authorize_admin_action(*, admin_key: Optional[str] = None, user: Optional[User] = None) -> bool:
    if user is not None and user.role.lower() == "admin":
        return True
    return verify_admin_secret(admin_key)
