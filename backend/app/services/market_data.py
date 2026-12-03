from __future__ import annotations

import math
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import yfinance as yf
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging_config import logger
from app.db.models import HistoricalPrice, MarketDataSnapshot, StockInstrument
from app.services.provenance import record_provenance

settings = get_settings()
IST = ZoneInfo("Asia/Kolkata")

DEFAULT_INDIAN_INSTRUMENTS: List[Dict[str, str]] = [
    {"symbol": "RELIANCE.NS", "display_symbol": "RELIANCE", "exchange": "NSE", "segment": "EQUITY", "company_name": "Reliance Industries Ltd", "sector": "Energy & Conglomerate"},
    {"symbol": "TCS.NS", "display_symbol": "TCS", "exchange": "NSE", "segment": "EQUITY", "company_name": "Tata Consultancy Services Ltd", "sector": "Information Technology"},
    {"symbol": "HDFCBANK.NS", "display_symbol": "HDFCBANK", "exchange": "NSE", "segment": "EQUITY", "company_name": "HDFC Bank Ltd", "sector": "Banking & Finance"},
    {"symbol": "INFY.NS", "display_symbol": "INFY", "exchange": "NSE", "segment": "EQUITY", "company_name": "Infosys Ltd", "sector": "Information Technology"},
    {"symbol": "ICICIBANK.NS", "display_symbol": "ICICIBANK", "exchange": "NSE", "segment": "EQUITY", "company_name": "ICICI Bank Ltd", "sector": "Banking & Finance"},
    {"symbol": "SBIN.NS", "display_symbol": "SBIN", "exchange": "NSE", "segment": "EQUITY", "company_name": "State Bank of India", "sector": "Banking & Finance"},
    {"symbol": "BHARTIARTL.NS", "display_symbol": "BHARTIARTL", "exchange": "NSE", "segment": "EQUITY", "company_name": "Bharti Airtel Ltd", "sector": "Telecom"},
    {"symbol": "ITC.NS", "display_symbol": "ITC", "exchange": "NSE", "segment": "EQUITY", "company_name": "ITC Ltd", "sector": "Consumer Staples"},
    {"symbol": "LT.NS", "display_symbol": "LT", "exchange": "NSE", "segment": "EQUITY", "company_name": "Larsen & Toubro Ltd", "sector": "Infrastructure"},
    {"symbol": "HINDUNILVR.NS", "display_symbol": "HINDUNILVR", "exchange": "NSE", "segment": "EQUITY", "company_name": "Hindustan Unilever Ltd", "sector": "Consumer Staples"},
    {"symbol": "SUNPHARMA.NS", "display_symbol": "SUNPHARMA", "exchange": "NSE", "segment": "EQUITY", "company_name": "Sun Pharmaceutical Industries Ltd", "sector": "Healthcare"},
    {"symbol": "BAJFINANCE.NS", "display_symbol": "BAJFINANCE", "exchange": "NSE", "segment": "EQUITY", "company_name": "Bajaj Finance Ltd", "sector": "Banking & Finance"},
    {"symbol": "TATAMOTORS.NS", "display_symbol": "TATAMOTORS", "exchange": "NSE", "segment": "EQUITY", "company_name": "Tata Motors Ltd", "sector": "Automobiles"},
    {"symbol": "RELIANCE.BO", "display_symbol": "RELIANCE (BSE)", "exchange": "BSE", "segment": "EQUITY", "company_name": "Reliance Industries Ltd (BSE)", "sector": "Energy & Conglomerate"},
    {"symbol": "TCS.BO", "display_symbol": "TCS (BSE)", "exchange": "BSE", "segment": "EQUITY", "company_name": "Tata Consultancy Services Ltd (BSE)", "sector": "Information Technology"},
    {"symbol": "HDFCBANK.BO", "display_symbol": "HDFCBANK (BSE)", "exchange": "BSE", "segment": "EQUITY", "company_name": "HDFC Bank Ltd (BSE)", "sector": "Banking & Finance"},
    {"symbol": "^NSEI", "display_symbol": "NIFTY 50", "exchange": "NSE", "segment": "INDEX", "company_name": "NIFTY 50 Index", "sector": "Market Benchmark"},
    {"symbol": "^BSESN", "display_symbol": "SENSEX", "exchange": "BSE", "segment": "INDEX", "company_name": "BSE SENSEX Index", "sector": "Market Benchmark"},
]

_MEMORY_QUOTE_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_LAST_PROVIDER_CALL_TS: float = 0.0
_LOCKS_GUARD = threading.Lock()
_SYMBOL_LOCKS: Dict[str, threading.Lock] = {}


def _get_symbol_lock(key: str) -> threading.Lock:
    with _LOCKS_GUARD:
        if key not in _SYMBOL_LOCKS:
            _SYMBOL_LOCKS[key] = threading.Lock()
        return _SYMBOL_LOCKS[key]


def _normalize_utc_dt(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc, microsecond=0)
    return dt.astimezone(timezone.utc).replace(microsecond=0)


def _is_valid_bar_dict(bar: Dict[str, Any]) -> bool:
    try:
        o, h, l, c, v = float(bar["open"]), float(bar["high"]), float(bar["low"]), float(bar["close"]), float(bar["volume"])
    except (TypeError, ValueError, KeyError):
        return False
    if not all(math.isfinite(x) for x in (o, h, l, c, v)):
        return False
    return o > 0 and h > 0 and l > 0 and c > 0 and v >= 0 and h >= l


def upsert_historical_bars(
    db: Session,
    *,
    instrument_id: int,
    timeframe: str,
    bars: List[Dict[str, Any]],
) -> int:
    """
    Atomically upsert validated OHLCV bars on (instrument_id, bar_timestamp, timeframe)
    using dialect-native ON CONFLICT DO UPDATE for SQLite and PostgreSQL.
    Deduplicates within the incoming batch and never overwrites good data with invalid/stale values.
    """
    deduped: Dict[Tuple[int, datetime, str], Dict[str, Any]] = {}
    for raw in bars:
        if not _is_valid_bar_dict(raw):
            continue
        ts = _normalize_utc_dt(raw["bar_timestamp"])
        ret_at = _normalize_utc_dt(raw["retrieved_at"])
        key = (instrument_id, ts, timeframe)
        prev = deduped.get(key)
        if prev is not None and ret_at < prev["retrieved_at"]:
            continue
        deduped[key] = {
            "instrument_id": instrument_id,
            "bar_timestamp": ts,
            "timeframe": timeframe,
            "open": round(float(raw["open"]), 4),
            "high": round(float(raw["high"]), 4),
            "low": round(float(raw["low"]), 4),
            "close": round(float(raw["close"]), 4),
            "volume": float(raw["volume"]),
            "source_name": str(raw["source_name"])[:64],
            "data_mode": str(raw["data_mode"])[:24],
            "retrieved_at": ret_at,
        }

    rows = list(deduped.values())
    if not rows:
        return 0

    dialect_name = db.get_bind().dialect.name if db.get_bind() is not None else "sqlite"
    insert_fn = pg_insert if dialect_name == "postgresql" else sqlite_insert

    chunk_size = 80
    for i in range(0, len(rows), chunk_size):
        chunk = rows[i : i + chunk_size]
        stmt = insert_fn(HistoricalPrice).values(chunk)
        update_cols = {
            "open": stmt.excluded.open,
            "high": stmt.excluded.high,
            "low": stmt.excluded.low,
            "close": stmt.excluded.close,
            "volume": stmt.excluded.volume,
            "source_name": stmt.excluded.source_name,
            "data_mode": stmt.excluded.data_mode,
            "retrieved_at": stmt.excluded.retrieved_at,
        }
        freshness_and_validity_guard = (
            (stmt.excluded.close > 0)
            & (stmt.excluded.open > 0)
            & (stmt.excluded.low > 0)
            & (stmt.excluded.high >= stmt.excluded.low)
            & (stmt.excluded.volume >= 0)
            & (stmt.excluded.retrieved_at >= HistoricalPrice.retrieved_at)
        )
        upsert_stmt = stmt.on_conflict_do_update(
            index_elements=["instrument_id", "bar_timestamp", "timeframe"],
            set_=update_cols,
            where=freshness_and_validity_guard,
        )
        db.execute(upsert_stmt)

    return len(rows)


def get_indian_market_status(now_utc: Optional[datetime] = None) -> Dict[str, Any]:
    now = (now_utc or datetime.now(timezone.utc)).astimezone(IST)
    weekday = now.weekday()  # 0=Mon, 6=Sun
    market_open = now.replace(hour=9, minute=15, second=0, microsecond=0)
    market_close = now.replace(hour=15, minute=30, second=0, microsecond=0)
    is_open = weekday < 5 and market_open <= now <= market_close
    return {
        "is_open": is_open,
        "status": "open" if is_open else "closed",
        "ist_time": now.isoformat(),
        "message": (
            "NSE & BSE regular trading session is open (provider feed is ~15-min delayed)."
            if is_open
            else "NSE & BSE markets are currently closed (09:15–15:30 IST, Mon–Fri). Showing the latest validated historical closing prices."
        ),
    }


def seed_instruments(db: Session) -> List[StockInstrument]:
    existing = {inst.symbol: inst for inst in db.query(StockInstrument).all()}
    created = False
    for item in DEFAULT_INDIAN_INSTRUMENTS:
        if item["symbol"] not in existing:
            inst = StockInstrument(**item)
            db.add(inst)
            created = True
    if created:
        db.commit()
    return db.query(StockInstrument).filter(StockInstrument.is_active.is_(True)).order_by(StockInstrument.id.asc()).all()


def get_or_create_instrument(db: Session, symbol: str) -> StockInstrument:
    normalized = symbol.strip().upper()
    if "." not in normalized and not normalized.startswith("^"):
        normalized = f"{normalized}.NS"
    inst = db.query(StockInstrument).filter(StockInstrument.symbol == normalized).first()
    if inst:
        return inst
    exchange = "BSE" if normalized.endswith(".BO") else "NSE"
    display = normalized.replace(".NS", "").replace(".BO", "")
    inst = StockInstrument(
        symbol=normalized,
        display_symbol=display,
        exchange=exchange,
        segment="INDEX" if normalized.startswith("^") else "EQUITY",
        company_name=display,
        sector="Indian Equities",
    )
    db.add(inst)
    db.commit()
    db.refresh(inst)
    return inst


def validate_and_clean_ohlcv(df: pd.DataFrame) -> Tuple[pd.DataFrame, List[str]]:
    """Validate OHLCV integrity: deduplicate timestamps, drop NaNs, enforce high>=low and positive prices."""
    anomalies: List[str] = []
    if df is None or df.empty:
        return pd.DataFrame(), ["Empty market dataframe received from provider."]

    work = df.copy()
    if isinstance(work.columns, pd.MultiIndex):
        work.columns = [c[0] for c in work.columns]

    rename_map = {c: c.capitalize() for c in work.columns}
    work = work.rename(columns=rename_map)

    required_cols = ["Open", "High", "Low", "Close", "Volume"]
    missing_cols = [c for c in required_cols if c not in work.columns]
    if missing_cols:
        return pd.DataFrame(), [f"Missing required OHLCV columns: {missing_cols}"]

    work = work[required_cols].copy()
    work.index = pd.to_datetime(work.index, utc=True)
    dup_count = int(work.index.duplicated().sum())
    if dup_count > 0:
        anomalies.append(f"Removed {dup_count} duplicate timestamp bars.")
        work = work[~work.index.duplicated(keep="last")]

    work = work.sort_index()
    nan_rows = int(work[["Open", "High", "Low", "Close"]].isna().any(axis=1).sum())
    if nan_rows > 0:
        anomalies.append(f"Dropped {nan_rows} bars with missing OHLC price values.")
        work = work.dropna(subset=["Open", "High", "Low", "Close"])

    work["Volume"] = work["Volume"].fillna(0.0).clip(lower=0.0)

    valid_mask = (
        (work["Close"] > 0)
        & (work["Open"] > 0)
        & (work["Low"] > 0)
        & (work["High"] >= work["Low"])
        & (work["High"] >= work[["Open", "Close"]].max(axis=1) * 0.999)
        & (work["Low"] <= work[["Open", "Close"]].min(axis=1) * 1.001)
    )
    invalid_count = int((~valid_mask).sum())
    if invalid_count > 0:
        anomalies.append(f"Filtered {invalid_count} inconsistent OHLC bars (e.g. high < low or non-positive price).")
        work = work[valid_mask]

    # Detect extreme >40% single-day price jumps as potential split/data-glitch flags (kept but logged)
    if len(work) > 2:
        pct = work["Close"].pct_change().abs()
        extreme = pct[pct > 0.40]
        if len(extreme) > 0:
            anomalies.append(f"Detected {len(extreme)} extreme single-bar price move(s) >40% (check corporate action/split).")

    return work, anomalies


def _respect_rate_limit():
    global _LAST_PROVIDER_CALL_TS
    min_interval = 60.0 / max(settings.MARKET_DATA_RATE_LIMIT_PER_MIN, 1)
    elapsed = time.time() - _LAST_PROVIDER_CALL_TS
    if elapsed < min_interval * 0.25:
        time.sleep(0.05)
    _LAST_PROVIDER_CALL_TS = time.time()


def fetch_and_store_history(
    db: Session,
    symbol: str,
    period: str = "2y",
    interval: str = "1d",
    force_refresh: bool = False,
) -> Dict[str, Any]:
    inst = get_or_create_instrument(db, symbol)
    lock = _get_symbol_lock(f"{inst.symbol}:{interval}")

    with lock:
        now = datetime.now(timezone.utc).replace(microsecond=0)

        # Check DB freshness first unless force_refresh
        existing_bars = (
            db.query(HistoricalPrice)
            .filter(HistoricalPrice.instrument_id == inst.id, HistoricalPrice.timeframe == interval)
            .order_by(HistoricalPrice.bar_timestamp.asc())
            .all()
        )

        if existing_bars and not force_refresh:
            latest_retrieved = existing_bars[-1].retrieved_at
            if latest_retrieved.tzinfo is None:
                latest_retrieved = latest_retrieved.replace(tzinfo=timezone.utc)
            mkt_status = get_indian_market_status(now)
            age_seconds = (now - latest_retrieved).total_seconds()
            cache_window = (
                settings.MARKET_DATA_CACHE_SECONDS * 15
                if mkt_status["is_open"]
                else max(settings.MARKET_DATA_CACHE_SECONDS * 240, 14400)
            )
            if age_seconds < cache_window and len(existing_bars) >= 60:
                return {
                    "instrument": inst,
                    "bars": existing_bars,
                    "source": existing_bars[-1].source_name,
                    "data_mode": "historical" if not mkt_status["is_open"] else "delayed",
                    "anomalies": [],
                    "from_cache": True,
                    "market_status": mkt_status,
                }

        anomalies: List[str] = []
        cleaned_df = pd.DataFrame()
        provider_error: Optional[str] = None

        for attempt in range(2):
            try:
                _respect_rate_limit()
                ticker = yf.Ticker(inst.symbol)
                raw_df = ticker.history(period=period, interval=interval, auto_adjust=True)
                cleaned_df, anomalies = validate_and_clean_ohlcv(raw_df)
                if not cleaned_df.empty:
                    break
            except Exception as exc:
                provider_error = str(exc)
                logger.warning("yfinance fetch attempt %s failed for %s: %s", attempt + 1, inst.symbol, exc)
                time.sleep(0.4)

        mkt_status = get_indian_market_status(now)
        if cleaned_df.empty:
            # Never invent fake prices if DB already has validated records; return preserved validated data with error notice
            if existing_bars:
                return {
                    "instrument": inst,
                    "bars": existing_bars,
                    "source": f"{existing_bars[-1].source_name} (preserved cache)",
                    "data_mode": "historical",
                    "anomalies": anomalies + ([f"Provider error: {provider_error}"] if provider_error else ["Provider returned no rows"]),
                    "from_cache": True,
                    "provider_error": provider_error or "Unable to fetch fresh data; serving last validated DB records.",
                    "market_status": mkt_status,
                }
            raise RuntimeError(f"Market data unavailable for {inst.symbol}: {provider_error or 'No validated bars returned.'}")

        data_mode = "delayed" if mkt_status["is_open"] else "historical"
        source_name = "Yahoo Finance (yfinance NSE/BSE delayed/EOD)"

        incoming_bars: List[Dict[str, Any]] = []
        for ts, row in cleaned_df.iterrows():
            ts_utc = ts.to_pydatetime().astimezone(timezone.utc).replace(microsecond=0)
            incoming_bars.append({
                "bar_timestamp": ts_utc,
                "open": float(row["Open"]),
                "high": float(row["High"]),
                "low": float(row["Low"]),
                "close": float(row["Close"]),
                "volume": float(row["Volume"]),
                "source_name": source_name,
                "data_mode": data_mode,
                "retrieved_at": now,
            })

        upserted = upsert_historical_bars(
            db,
            instrument_id=inst.id,
            timeframe=interval,
            bars=incoming_bars,
        )

        # Update snapshot
        last_bar = cleaned_df.iloc[-1]
        prev_close = float(cleaned_df.iloc[-2]["Close"]) if len(cleaned_df) >= 2 else float(last_bar["Close"])
        last_close = float(last_bar["Close"])
        change_pct = ((last_close - prev_close) / prev_close * 100.0) if prev_close > 0 else 0.0
        last_ts = cleaned_df.index[-1].to_pydatetime().astimezone(timezone.utc).replace(microsecond=0)

        snapshot = MarketDataSnapshot(
            instrument_id=inst.id,
            price=round(last_close, 2),
            previous_close=round(prev_close, 2),
            change_pct=round(change_pct, 2),
            day_high=round(float(last_bar["High"]), 2),
            day_low=round(float(last_bar["Low"]), 2),
            volume=float(last_bar["Volume"]),
            data_mode=data_mode,
            source_name=source_name,
            market_status=mkt_status["status"],
            data_timestamp=last_ts,
            retrieved_at=now,
            is_validated=len(anomalies) == 0,
        )
        db.add(snapshot)
        db.commit()

        record_provenance(
            db,
            entity_type="market_ohlcv",
            entity_ref=inst.symbol,
            data_source=source_name,
            retrieval_timestamp=now,
            data_version=f"ohlcv-{last_ts.strftime('%Y%m%d')}",
            feature_version="ohlcv-validator-v1.0",
            payload={"bars": len(cleaned_df), "upserted": upserted, "last_close": last_close, "data_mode": data_mode},
            anomalies=anomalies,
            calculation_status="verified" if not anomalies else "degraded",
        )

        refreshed_bars = (
            db.query(HistoricalPrice)
            .filter(HistoricalPrice.instrument_id == inst.id, HistoricalPrice.timeframe == interval)
            .order_by(HistoricalPrice.bar_timestamp.asc())
            .all()
        )

        return {
            "instrument": inst,
            "bars": refreshed_bars,
            "source": source_name,
            "data_mode": data_mode,
            "anomalies": anomalies,
            "from_cache": False,
            "inserted_bars": upserted,
            "market_status": mkt_status,
        }


def get_ohlcv_dataframe(db: Session, symbol: str, period: str = "2y") -> Tuple[pd.DataFrame, Dict[str, Any]]:
    res = fetch_and_store_history(db, symbol, period=period, interval="1d")
    bars: List[HistoricalPrice] = res["bars"]
    records = [
        {
            "timestamp": b.bar_timestamp,
            "open": b.open,
            "high": b.high,
            "low": b.low,
            "close": b.close,
            "volume": b.volume,
        }
        for b in bars
    ]
    df = pd.DataFrame(records)
    if not df.empty:
        df = df.set_index("timestamp").sort_index()
    return df, res


def get_quote_snapshot(db: Session, symbol: str) -> Dict[str, Any]:
    now_ts = time.time()
    cached = _MEMORY_QUOTE_CACHE.get(symbol.upper())
    if cached and (now_ts - cached[0]) < settings.MARKET_DATA_CACHE_SECONDS:
        return cached[1]

    res = fetch_and_store_history(db, symbol, period="6mo", interval="1d")
    inst: StockInstrument = res["instrument"]
    snap = (
        db.query(MarketDataSnapshot)
        .filter(MarketDataSnapshot.instrument_id == inst.id)
        .order_by(MarketDataSnapshot.id.desc())
        .first()
    )
    mkt_status = get_indian_market_status()
    payload = {
        "symbol": inst.symbol,
        "display_symbol": inst.display_symbol,
        "company_name": inst.company_name,
        "exchange": inst.exchange,
        "sector": inst.sector,
        "price": snap.price if snap else res["bars"][-1].close,
        "previous_close": snap.previous_close if snap else res["bars"][-2].close,
        "change_pct": snap.change_pct if snap else 0.0,
        "day_high": snap.day_high if snap else res["bars"][-1].high,
        "day_low": snap.day_low if snap else res["bars"][-1].low,
        "volume": snap.volume if snap else res["bars"][-1].volume,
        "data_mode": res["data_mode"],
        "source": res["source"],
        "data_timestamp": (snap.data_timestamp if snap else res["bars"][-1].bar_timestamp).isoformat(),
        "retrieved_at": (snap.retrieved_at if snap else datetime.now(timezone.utc)).isoformat(),
        "market_status": mkt_status,
        "freshness_label": (
            "Delayed (~15m) Market Feed" if res["data_mode"] == "delayed"
            else "Validated Historical EOD Data (Market Closed)"
        ),
        "is_real_time": False,  # Explicit honesty: yfinance is never true tick-by-tick real-time exchange feed
    }
    _MEMORY_QUOTE_CACHE[symbol.upper()] = (now_ts, payload)
    return payload


def clear_quote_cache(symbol: Optional[str] = None) -> None:
    if symbol:
        _MEMORY_QUOTE_CACHE.pop(symbol.strip().upper(), None)
    else:
        _MEMORY_QUOTE_CACHE.clear()


def list_instruments_filtered(db: Session, q: str = "", exchange: str = "") -> List[Dict[str, Any]]:
    instruments = seed_instruments(db)
    query_str = q.strip().lower()
    exch = exchange.strip().upper()
    out: List[Dict[str, Any]] = []
    for inst in instruments:
        if exch and inst.exchange != exch:
            continue
        if query_str and (
            query_str not in inst.symbol.lower()
            and query_str not in inst.company_name.lower()
            and query_str not in inst.sector.lower()
        ):
            continue
        out.append({
            "symbol": inst.symbol,
            "display_symbol": inst.display_symbol,
            "exchange": inst.exchange,
            "segment": inst.segment,
            "company_name": inst.company_name,
            "sector": inst.sector,
        })
    return out


def get_market_overview(db: Session, force_refresh: bool = False) -> Dict[str, Any]:
    seed_instruments(db)
    if force_refresh:
        clear_quote_cache()
    mkt_status = get_indian_market_status()
    benchmarks: List[Dict[str, Any]] = []
    for bm in ("^NSEI", "^BSESN"):
        try:
            if force_refresh:
                fetch_and_store_history(db, bm, period="6mo", force_refresh=True)
            benchmarks.append(get_quote_snapshot(db, bm))
        except Exception as exc:
            benchmarks.append({"symbol": bm, "error": str(exc)})

    top_stocks: List[Dict[str, Any]] = []
    for sym in ("RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ICICIBANK.NS", "SBIN.NS"):
        try:
            if force_refresh:
                fetch_and_store_history(db, sym, period="6mo", force_refresh=True)
            top_stocks.append(get_quote_snapshot(db, sym))
        except Exception as exc:
            top_stocks.append({"symbol": sym, "error": str(exc)})

    return {
        "market_status": mkt_status,
        "benchmarks": benchmarks,
        "top_stocks": top_stocks,
    }


def get_stock_history_payload(
    db: Session,
    symbol: str,
    period: str = "1y",
    force_refresh: bool = False,
) -> Dict[str, Any]:
    if force_refresh:
        clear_quote_cache(symbol)
    res = fetch_and_store_history(db, symbol, period=period, force_refresh=force_refresh)
    bars = [
        {
            "date": b.bar_timestamp.strftime("%Y-%m-%d"),
            "open": b.open,
            "high": b.high,
            "low": b.low,
            "close": b.close,
            "volume": b.volume,
        }
        for b in res["bars"][-250:]
    ]
    return {
        "symbol": res["instrument"].symbol,
        "display_symbol": res["instrument"].display_symbol,
        "exchange": res["instrument"].exchange,
        "source": res["source"],
        "data_mode": res["data_mode"],
        "anomalies": res["anomalies"],
        "provider_error": res.get("provider_error"),
        "market_status": res["market_status"],
        "bar_count": len(bars),
        "bars": bars,
    }
