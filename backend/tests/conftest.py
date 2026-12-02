from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

os.environ["ENVIRONMENT"] = "test"
os.environ["DEV_SQLITE_FALLBACK"] = "true"
os.environ["SQLITE_PATH"] = str(BACKEND_DIR / "test_liquidquant.db")

from app.db.base import Base  # noqa: E402
from app.db.models import HistoricalPrice, StockInstrument  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services.market_data import seed_instruments  # noqa: E402


def _seed_deterministic_ohlcv(db, symbol: str, base_price: float = 1500.0, seed: int = 42, n_days: int = 260):
    rng = np.random.default_rng(seed)
    inst = db.query(StockInstrument).filter(StockInstrument.symbol == symbol).first()
    if not inst:
        inst = StockInstrument(
            symbol=symbol,
            display_symbol=symbol.replace(".NS", ""),
            exchange="NSE",
            segment="EQUITY",
            company_name=symbol,
            sector="Test Sector",
        )
        db.add(inst)
        db.commit()
        db.refresh(inst)

    existing = db.query(HistoricalPrice).filter(HistoricalPrice.instrument_id == inst.id).count()
    if existing >= 200:
        return

    dates = pd.bdate_range(end=pd.Timestamp.now(tz="UTC").normalize(), periods=n_days)
    # Create shared market factor + stock-specific factor so dependency & delay tests work deterministically
    market_rng = np.random.default_rng(100)
    mkt_ret = market_rng.normal(0.0005, 0.011, size=n_days)
    stock_ret = 0.65 * mkt_ret + rng.normal(0.0002, 0.009, size=n_days)
    # Add a 1-day lagged spillover for lag tests
    if seed != 1:
        stock_ret[1:] += 0.25 * mkt_ret[:-1]

    prices = base_price * np.cumprod(1.0 + stock_ret)
    for dt, px in zip(dates, prices):
        o = round(float(px * (1.0 + rng.normal(0, 0.003))), 2)
        c = round(float(px), 2)
        h = round(max(o, c) * 1.012, 2)
        l = round(min(o, c) * 0.988, 2)
        vol = float(rng.integers(500_000, 3_500_000))
        db.add(
            HistoricalPrice(
                instrument_id=inst.id,
                bar_timestamp=dt.to_pydatetime(),
                timeframe="1d",
                open=o,
                high=h,
                low=l,
                close=c,
                volume=vol,
                source_name="Test Verified Fixture",
                data_mode="historical",
            )
        )
    db.commit()


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    test_db = BACKEND_DIR / "test_liquidquant.db"
    if test_db.exists():
        test_db.unlink()
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    seed_instruments(db)
    test_syms = [
        "^NSEI", "^BSESN", "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS",
        "INFY.NS", "ICICIBANK.NS", "SBIN.NS", "BHARTIARTL.NS", "ITC.NS", "LT.NS", "SUNPHARMA.NS",
    ]
    for idx, sym in enumerate(test_syms, start=1):
        _seed_deterministic_ohlcv(db, sym, base_price=1000.0 + idx * 150.0, seed=idx)
    db.close()
    yield
    engine.dispose()
    if test_db.exists():
        test_db.unlink()


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c
