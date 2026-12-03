from __future__ import annotations

from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.db.models import VirtualPortfolio, VirtualTransaction
from app.services.audit_log import append_audit_event
from app.services.market_data import get_quote_snapshot


def get_or_create_virtual_portfolio(
    db: Session,
    portfolio_id: Optional[int] = None,
    initial_capital: float = 1_000_000.0,
    user_id: Optional[int] = None,
) -> VirtualPortfolio:
    if portfolio_id:
        vp = db.query(VirtualPortfolio).filter(VirtualPortfolio.id == portfolio_id).first()
        if vp:
            return vp
    if user_id is not None:
        vp = (
            db.query(VirtualPortfolio)
            .filter(VirtualPortfolio.user_id == user_id)
            .order_by(VirtualPortfolio.id.asc())
            .first()
        )
        if vp:
            return vp
    else:
        vp = (
            db.query(VirtualPortfolio)
            .filter(VirtualPortfolio.user_id.is_(None))
            .order_by(VirtualPortfolio.id.asc())
            .first()
        )
        if vp:
            return vp
        vp = db.query(VirtualPortfolio).order_by(VirtualPortfolio.id.asc()).first()
        if vp:
            return vp
    vp = VirtualPortfolio(
        user_id=user_id,
        name="Virtual Paper Portfolio (Simulation Only)",
        initial_capital=initial_capital,
        cash_balance=initial_capital,
        realized_pnl=0.0,
        holdings_json={},
        is_simulation=True,
    )
    db.add(vp)
    db.commit()
    db.refresh(vp)
    return vp


def execute_virtual_order(
    db: Session,
    *,
    symbol: str,
    side: str,
    quantity: float,
    portfolio_id: Optional[int] = None,
    user_id: Optional[int] = None,
) -> Dict[str, Any]:
    side_u = side.strip().upper()
    if side_u not in ("BUY", "SELL"):
        raise ValueError("Order side must be BUY or SELL.")
    if quantity <= 0:
        raise ValueError("Order quantity must be positive.")

    vp = get_or_create_virtual_portfolio(db, portfolio_id=portfolio_id, user_id=user_id)
    quote = get_quote_snapshot(db, symbol)
    price = float(quote["price"])
    norm_symbol = quote["symbol"]
    total_value = round(price * quantity, 2)

    holdings: Dict[str, Dict[str, float]] = dict(vp.holdings_json or {})
    pos = dict(holdings.get(norm_symbol, {"quantity": 0.0, "avg_cost": 0.0}))
    realized_delta = 0.0

    if side_u == "BUY":
        if vp.cash_balance < total_value:
            raise ValueError(f"Insufficient virtual cash (available ₹{vp.cash_balance:,.2f}, needed ₹{total_value:,.2f}).")
        new_qty = pos["quantity"] + quantity
        new_avg = ((pos["quantity"] * pos["avg_cost"]) + total_value) / new_qty
        holdings[norm_symbol] = {"quantity": round(new_qty, 4), "avg_cost": round(new_avg, 2)}
        vp.cash_balance = round(vp.cash_balance - total_value, 2)
    else:
        if pos["quantity"] < quantity:
            raise ValueError(f"Cannot sell {quantity} shares of {norm_symbol}; simulated holdings only have {pos['quantity']}.")
        realized_delta = round((price - pos["avg_cost"]) * quantity, 2)
        vp.realized_pnl = round(vp.realized_pnl + realized_delta, 2)
        vp.cash_balance = round(vp.cash_balance + total_value, 2)
        rem = round(pos["quantity"] - quantity, 4)
        if rem <= 1e-6:
            holdings.pop(norm_symbol, None)
        else:
            holdings[norm_symbol] = {"quantity": rem, "avg_cost": pos["avg_cost"]}

    vp.holdings_json = holdings
    tx = VirtualTransaction(
        portfolio_id=vp.id,
        symbol=norm_symbol,
        side=side_u,
        quantity=quantity,
        execution_price=price,
        total_value=total_value,
        realized_pnl_delta=realized_delta,
        note="SIMULATED PAPER TRADE — Not connected to any real brokerage",
    )
    db.add(tx)
    db.commit()
    db.refresh(vp)

    append_audit_event(
        db,
        event_type="VIRTUAL_TRADE_SIMULATED",
        actor="virtual_simulator",
        summary=f"Simulated {side_u} {quantity} {norm_symbol} @ ₹{price:,.2f}",
        payload={"portfolio_id": vp.id, "symbol": norm_symbol, "side": side_u, "total_value": total_value},
    )
    return get_virtual_portfolio_summary(db, vp.id)


def reset_virtual_portfolio(
    db: Session,
    portfolio_id: Optional[int] = None,
    initial_capital: float = 1_000_000.0,
    user_id: Optional[int] = None,
) -> Dict[str, Any]:
    vp = get_or_create_virtual_portfolio(db, portfolio_id=portfolio_id, user_id=user_id)
    vp.initial_capital = initial_capital
    vp.cash_balance = initial_capital
    vp.realized_pnl = 0.0
    vp.holdings_json = {}
    db.query(VirtualTransaction).filter(VirtualTransaction.portfolio_id == vp.id).delete()
    db.commit()
    return get_virtual_portfolio_summary(db, vp.id, user_id=user_id)


def get_virtual_portfolio_summary(
    db: Session,
    portfolio_id: Optional[int] = None,
    user_id: Optional[int] = None,
) -> Dict[str, Any]:
    vp = get_or_create_virtual_portfolio(db, portfolio_id=portfolio_id, user_id=user_id)
    holdings_list: List[Dict[str, Any]] = []
    market_value = 0.0
    unrealized_pnl = 0.0

    for sym, pos in (vp.holdings_json or {}).items():
        qty = float(pos["quantity"])
        avg_cost = float(pos["avg_cost"])
        try:
            q = get_quote_snapshot(db, sym)
            curr_price = float(q["price"])
        except Exception:
            curr_price = avg_cost
        val = round(qty * curr_price, 2)
        u_pnl = round((curr_price - avg_cost) * qty, 2)
        market_value += val
        unrealized_pnl += u_pnl
        holdings_list.append({
            "symbol": sym,
            "quantity": qty,
            "avg_cost": avg_cost,
            "current_price": curr_price,
            "market_value": val,
            "unrealized_pnl": u_pnl,
            "return_pct": round(((curr_price - avg_cost) / avg_cost * 100.0) if avg_cost > 0 else 0.0, 2),
        })

    total_value = round(vp.cash_balance + market_value, 2)
    total_pnl = round(total_value - vp.initial_capital, 2)
    total_return_pct = round((total_pnl / vp.initial_capital * 100.0) if vp.initial_capital > 0 else 0.0, 2)

    txs = (
        db.query(VirtualTransaction)
        .filter(VirtualTransaction.portfolio_id == vp.id)
        .order_by(VirtualTransaction.id.desc())
        .limit(30)
        .all()
    )

    return {
        "portfolio_id": vp.id,
        "name": vp.name,
        "is_simulation": True,
        "simulation_notice": "VIRTUAL CAPITAL SIMULATION ONLY — No real money or real brokerage account is connected.",
        "initial_capital": vp.initial_capital,
        "cash_balance": vp.cash_balance,
        "invested_market_value": round(market_value, 2),
        "total_portfolio_value": total_value,
        "unrealized_pnl": round(unrealized_pnl, 2),
        "realized_pnl": round(vp.realized_pnl, 2),
        "total_pnl": total_pnl,
        "total_return_pct": total_return_pct,
        "holdings": holdings_list,
        "transactions": [
            {
                "id": t.id,
                "symbol": t.symbol,
                "side": t.side,
                "quantity": t.quantity,
                "execution_price": t.execution_price,
                "total_value": t.total_value,
                "realized_pnl_delta": t.realized_pnl_delta,
                "executed_at": t.executed_at.isoformat(),
                "note": t.note,
            }
            for t in txs
        ],
    }
