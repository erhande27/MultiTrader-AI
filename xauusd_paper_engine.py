"""XAUUSD multi-position paper engine.

Uses a cash-and-collateral ledger: BUY positions hold the purchased asset at
market value; SELL positions reserve entry notional as collateral and mark
unrealized PnL against that collateral. No broker/API connection.
"""
from dataclasses import dataclass, asdict
from typing import Dict
import uuid


@dataclass
class Position:
    position_id: str
    symbol: str
    side: str
    quantity: float
    entry: float
    stop: float
    target: float
    opened_at: int
    entry_fee: float
    last_price: float


class XAUUSDPaperEngine:
    """Independent long/short positions with shared cash, equity and risk limits."""

    def __init__(self, starting_balance=1000.0, risk_fraction=0.005,
                 max_daily_loss_fraction=0.02, max_drawdown_fraction=0.05,
                 max_positions=3, max_symbol_positions=3,
                 max_position_notional_fraction=0.25,
                 fee_rate=0.0002, slippage=0.0001,
                 stop_atr=2.0, reward_risk=2.0):
        if starting_balance <= 0 or not 0 < risk_fraction <= 0.02:
            raise ValueError("Invalid capital or risk fraction")
        if not 0 < max_daily_loss_fraction < 1 or not 0 < max_drawdown_fraction < 1:
            raise ValueError("Invalid loss limits")
        if max_positions < 1 or max_symbol_positions < 1:
            raise ValueError("Position limits must be positive")
        if (stop_atr <= 0 or reward_risk <= 0 or fee_rate < 0 or slippage < 0
                or not 0 < max_position_notional_fraction <= 1):
            raise ValueError("Invalid execution/risk settings")
        self.cash = float(starting_balance)
        self.starting_balance = float(starting_balance)
        self.risk_fraction = risk_fraction
        self.daily_limit = max_daily_loss_fraction
        self.drawdown_limit = max_drawdown_fraction
        self.max_positions = max_positions
        self.max_symbol_positions = max_symbol_positions
        self.max_notional_fraction = max_position_notional_fraction
        self.fee_rate, self.slippage = fee_rate, slippage
        self.stop_atr, self.reward_risk = stop_atr, reward_risk
        self.positions: Dict[str, Position] = {}
        self.trades = []
        self.peak_equity = self.cash
        self.day = None
        self.day_start_equity = self.cash
        self.halted = False

    def equity(self):
        """Cash plus marked BUY assets or SELL collateral and unrealized PnL."""
        position_value = 0.0
        for p in self.positions.values():
            unrealized = p.quantity * (p.last_price - p.entry) * (
                1 if p.side == "BUY" else -1
            )
            if p.side == "BUY":
                position_value += p.quantity * p.last_price
            else:
                # Entry notional remains an asset (reserved collateral).
                position_value += p.quantity * p.entry + unrealized
        return self.cash + position_value

    def _roll_day(self, day):
        if self.day != day:
            self.day = day
            self.day_start_equity = self.equity()

    def _check_limits(self, day):
        self._roll_day(day)
        eq = self.equity()
        self.peak_equity = max(self.peak_equity, eq)
        if eq <= self.peak_equity * (1 - self.drawdown_limit):
            self.halted = True
        if self.halted:
            return "TOTAL_DRAWDOWN_LOCK"
        if eq <= self.day_start_equity * (1 - self.daily_limit):
            return "DAILY_LOSS_LIMIT"
        if len(self.positions) >= self.max_positions:
            return "MAX_OPEN_POSITIONS"
        return None

    def open_position(self, symbol, side, price, atr, timestamp, day):
        if not isinstance(side, str):
            return {"approved": False, "reason": "INVALID_SIDE"}
        side = side.upper()
        if side not in ("BUY", "SELL"):
            return {"approved": False, "reason": "INVALID_SIDE"}
        if not symbol or price <= 0 or atr <= 0:
            return {"approved": False, "reason": "INVALID_MARKET_DATA"}
        reason = self._check_limits(day)
        if reason:
            return {"approved": False, "reason": reason}
        if sum(p.symbol == symbol for p in self.positions.values()) >= self.max_symbol_positions:
            return {"approved": False, "reason": "MAX_SYMBOL_POSITIONS"}

        direction = 1 if side == "BUY" else -1
        stop_distance = self.stop_atr * atr
        stop = price - direction * stop_distance
        target = price + direction * stop_distance * self.reward_risk
        entry = price * (1 + self.slippage * direction)
        exit_est = stop * (1 - self.slippage * direction)
        loss_per_unit = abs(entry - exit_est) + (entry + exit_est) * self.fee_rate
        if loss_per_unit <= 0:
            return {"approved": False, "reason": "INVALID_RISK"}

        equity = self.equity()
        risk_budget = equity * self.risk_fraction
        qty_by_risk = risk_budget / loss_per_unit
        qty_by_notional = equity * self.max_notional_fraction / entry
        # Both long purchase cost and short collateral are reserved from cash.
        qty_by_cash = self.cash / (entry * (1 + self.fee_rate))
        qty = max(0.0, min(qty_by_risk, qty_by_notional, qty_by_cash))
        if qty <= 0:
            return {"approved": False, "reason": "INSUFFICIENT_CASH"}

        fee = qty * entry * self.fee_rate
        self.cash -= qty * entry + fee
        pid = uuid.uuid4().hex[:12]
        self.positions[pid] = Position(
            pid, symbol, side, qty, entry, stop, target,
            int(timestamp), fee, price
        )
        return {"approved": True, "position": asdict(self.positions[pid])}

    def close_position(self, position_id, price, reason, timestamp):
        if price <= 0:
            raise ValueError("Price must be positive")
        p = self.positions.pop(position_id)
        direction = 1 if p.side == "BUY" else -1
        fill = price * (1 - self.slippage * direction)
        fee = p.quantity * fill * self.fee_rate
        gross = p.quantity * (fill - p.entry) * direction
        pnl = gross - fee - p.entry_fee

        if p.side == "BUY":
            self.cash += p.quantity * fill - fee
        else:
            # Release reserved short collateral and settle the short's PnL.
            self.cash += p.quantity * p.entry + gross - fee

        trade = {
            "position_id": p.position_id, "symbol": p.symbol, "side": p.side,
            "quantity": p.quantity, "entry": p.entry, "exit": fill,
            "pnl": pnl, "reason": reason, "opened_at": p.opened_at,
            "closed_at": int(timestamp),
        }
        self.trades.append(trade)
        return trade

    def update_price(self, symbol, price, timestamp):
        """Mark all matching positions; stop wins if stop and target gap."""
        if price <= 0:
            raise ValueError("Price must be positive")
        closed = []
        for pid, p in list(self.positions.items()):
            if p.symbol != symbol:
                continue
            p.last_price = price
            hit = None
            if p.side == "BUY":
                if price <= p.stop:
                    hit = "STOP"
                elif price >= p.target:
                    hit = "TAKE_PROFIT"
            else:
                if price >= p.stop:
                    hit = "STOP"
                elif price <= p.target:
                    hit = "TAKE_PROFIT"
            if hit:
                closed.append(self.close_position(pid, price, hit, timestamp))
        self.peak_equity = max(self.peak_equity, self.equity())
        return closed

    def status(self):
        return {
            "cash": round(self.cash, 2),
            "equity": round(self.equity(), 2),
            "open_positions": len(self.positions),
            "closed_trades": len(self.trades),
            "halted": self.halted,
        }
