from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import (
    create_access_token,
    get_current_user_optional,
    get_current_user_required,
    hash_password,
    verify_password,
)
from app.db.models import StockInstrument, User, UserPreference, WatchlistItem
from app.db.session import get_db
from app.schemas.requests import LoginRequest, PreferencesUpdateRequest, RegisterRequest, WatchlistAddRequest
from app.services.market_data import get_or_create_instrument, get_quote_snapshot, seed_instruments

router = APIRouter(tags=["Auth & Watchlist"])


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register_user(req: RegisterRequest, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == req.email.lower()).first()
    if existing:
        raise HTTPException(status_code=400, detail="An account with this email already exists.")
    user = User(
        email=req.email.lower(),
        full_name=req.full_name.strip(),
        password_hash=hash_password(req.password),
        role="investor",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    pref = UserPreference(user_id=user.id, beginner_mode=True, preferred_exchange="NSE")
    db.add(pref)
    db.commit()

    token = create_access_token(str(user.id), role=user.role)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role},
    }


@router.post("/auth/login")
def login_user(req: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == req.email.lower()).first()
    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    token = create_access_token(str(user.id), role=user.role)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role},
    }


@router.get("/auth/me")
def get_me(user: User = Depends(get_current_user_required)):
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "beginner_mode": user.preferences.beginner_mode if user.preferences else True,
        "preferred_exchange": user.preferences.preferred_exchange if user.preferences else "NSE",
    }


@router.put("/auth/preferences")
def update_preferences(
    req: PreferencesUpdateRequest,
    user: User = Depends(get_current_user_required),
    db: Session = Depends(get_db),
):
    pref = db.query(UserPreference).filter(UserPreference.user_id == user.id).first()
    if not pref:
        pref = UserPreference(user_id=user.id)
        db.add(pref)
    pref.beginner_mode = req.beginner_mode
    pref.preferred_exchange = req.preferred_exchange
    db.commit()
    return {"beginner_mode": pref.beginner_mode, "preferred_exchange": pref.preferred_exchange}


@router.get("/watchlist")
def get_watchlist(user: User | None = Depends(get_current_user_optional), db: Session = Depends(get_db)):
    seed_instruments(db)
    if user:
        items = db.query(WatchlistItem).filter(WatchlistItem.user_id == user.id).all()
        symbols = [db.query(StockInstrument).filter(StockInstrument.id == it.instrument_id).first().symbol for it in items]
    else:
        symbols = ["RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ITC.NS"]

    quotes = []
    for sym in symbols:
        try:
            quotes.append(get_quote_snapshot(db, sym))
        except Exception as exc:
            quotes.append({"symbol": sym, "error": str(exc)})
    return {"items": quotes}


@router.post("/watchlist")
def add_watchlist(
    req: WatchlistAddRequest,
    user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    inst = get_or_create_instrument(db, req.symbol)
    if user:
        exists = db.query(WatchlistItem).filter(
            WatchlistItem.user_id == user.id, WatchlistItem.instrument_id == inst.id
        ).first()
        if not exists:
            db.add(WatchlistItem(user_id=user.id, instrument_id=inst.id))
            db.commit()
    return {"added": inst.symbol, "quote": get_quote_snapshot(db, inst.symbol)}


@router.delete("/watchlist/{symbol}")
def remove_watchlist(
    symbol: str,
    user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    if user:
        inst = db.query(StockInstrument).filter(StockInstrument.symbol == symbol.upper()).first()
        if inst:
            db.query(WatchlistItem).filter(
                WatchlistItem.user_id == user.id, WatchlistItem.instrument_id == inst.id
            ).delete()
            db.commit()
    return {"removed": symbol.upper()}
