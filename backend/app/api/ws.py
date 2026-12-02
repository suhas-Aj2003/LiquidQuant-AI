from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import List
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.db.session import SessionLocal
from app.services.market_data import get_indian_market_status, get_quote_snapshot

ws_router = APIRouter()


class MarketConnectionManager:
    def __init__(self):
        self.active: List[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.active.append(ws)

    def disconnect(self, ws: WebSocket):
        if ws in self.active:
            self.active.remove(ws)

    async def broadcast_json(self, data: dict):
        stale = []
        for conn in self.active:
            try:
                await conn.send_json(data)
            except Exception:
                stale.append(conn)
        for conn in stale:
            self.disconnect(conn)


manager = MarketConnectionManager()


@ws_router.websocket("/ws/market")
async def market_stream(ws: WebSocket, symbols: str = "^NSEI,RELIANCE.NS,TCS.NS,HDFCBANK.NS,INFY.NS"):
    await manager.connect(ws)
    sym_list = [s.strip().upper() for s in symbols.split(",") if s.strip()][:8]
    try:
        while True:
            db = SessionLocal()
            try:
                quotes = []
                for sym in sym_list:
                    try:
                        quotes.append(get_quote_snapshot(db, sym))
                    except Exception as exc:
                        quotes.append({"symbol": sym, "error": str(exc)})
                payload = {
                    "type": "market_pulse",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "market_status": get_indian_market_status(),
                    "is_real_time": False,
                    "data_mode_notice": "Validated NSE/BSE delayed or historical closing feed (never simulated as live ticks).",
                    "quotes": quotes,
                }
            finally:
                db.close()

            await ws.send_json(payload)
            await asyncio.sleep(30)
    except WebSocketDisconnect:
        manager.disconnect(ws)
    except Exception:
        manager.disconnect(ws)
