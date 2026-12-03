from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user_optional, get_current_user_required
from app.db.models import User
from app.db.session import get_db
from app.schemas.requests import LoginRequest, PreferencesUpdateRequest, RegisterRequest, WatchlistAddRequest
from app.services.auth_service import (
    add_user_watchlist_symbol,
    authenticate_user_account,
    get_user_watchlist_quotes,
    register_user_account,
    remove_user_watchlist_symbol,
    serialize_user,
    update_user_preferences_service,
)

router = APIRouter(tags=["Auth & Watchlist"])


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register_user(req: RegisterRequest, db: Session = Depends(get_db)):
    try:
        return register_user_account(
            db, email=req.email, full_name=req.full_name, password=req.password
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/auth/login")
def login_user(req: LoginRequest, db: Session = Depends(get_db)):
    try:
        return authenticate_user_account(db, email=req.email, password=req.password)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


@router.get("/auth/me")
def get_me(user: User = Depends(get_current_user_required)):
    return serialize_user(user)


@router.put("/auth/preferences")
def update_preferences(
    req: PreferencesUpdateRequest,
    user: User = Depends(get_current_user_required),
    db: Session = Depends(get_db),
):
    try:
        return update_user_preferences_service(
            db,
            user_id=user.id,
            beginner_mode=req.beginner_mode,
            preferred_exchange=req.preferred_exchange,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/watchlist")
def get_watchlist(user: User | None = Depends(get_current_user_optional), db: Session = Depends(get_db)):
    return {"items": get_user_watchlist_quotes(db, user_id=user.id if user else None)}


@router.post("/watchlist")
def add_watchlist(
    req: WatchlistAddRequest,
    user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    return add_user_watchlist_symbol(db, symbol=req.symbol, user_id=user.id if user else None)


@router.delete("/watchlist/{symbol}")
def remove_watchlist(
    symbol: str,
    user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    return remove_user_watchlist_symbol(db, symbol=symbol, user_id=user.id if user else None)
