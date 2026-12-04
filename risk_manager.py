
"""
MultiTrader AI - Risk Manager Agent
Merkezi risk kontrolu ve sermaye koruma sistemi.
Islem acmaz, yalnizca risk onayi verir.
"""

from dataclasses import dataclass
from config import CONFIG


@dataclass
class RiskDecision:
    approved: bool
    reason: str
    position_size: float = 0.0
    risk_amount: float = 0.0


class RiskManager:

    def __init__(
        self,
        risk_per_trade=None,
        max_daily_loss=None,
        max_total_drawdown=None,
        max_open_trades=3,
        max_leverage=1.0
    ):
        self.risk_per_trade = (
            CONFIG.max_risk_per_trade
            if risk_per_trade is None else risk_per_trade
        )

        self.max_daily_loss = (
            CONFIG.max_daily_loss
            if max_daily_loss is None else max_daily_loss
        )

        self.max_total_drawdown = (
            CONFIG.max_total_drawdown
            if max_total_drawdown is None
            else max_total_drawdown
        )

        self.max_open_trades = max_open_trades
        self.max_leverage = max_leverage

        self.daily_start_balance = 0.0
        self.current_balance = 0.0
        self.peak_balance = 0.0

        self.open_trades = 0
        self.open_exposure = 0.0
        self.exposure_records = []

        self.emergency_stop = False
        self.trading_blocked = False
        self._pending_approval = None

    def set_balance(self, balance):
        if balance <= 0:
            raise ValueError("Bakiye sifirdan buyuk olmali.")

        self.daily_start_balance = float(balance)
        self.current_balance = float(balance)
        self.peak_balance = max(self.peak_balance, balance)

    def calculate_position_size(
        self, balance, entry_price, stop_loss
    ):
        if balance <= 0 or entry_price <= 0:
            return 0.0

        if stop_loss is None or stop_loss <= 0:
            return 0.0

        price_difference = abs(entry_price - stop_loss)

        if price_difference <= 0:
            return 0.0

        risk_amount = balance * self.risk_per_trade

        return round(risk_amount / price_difference, 8)

    def check_daily_loss(self):
        if self.daily_start_balance <= 0:
            return False

        daily_loss = max(
            0.0,
            self.daily_start_balance - self.current_balance
        )

        loss_limit = (
            self.daily_start_balance * self.max_daily_loss
        )

        return daily_loss < loss_limit

    def check_total_drawdown(self):
        if self.peak_balance <= 0:
            return False

        drawdown = max(
            0.0,
            self.peak_balance - self.current_balance
        )

        limit = self.peak_balance * self.max_total_drawdown

        return drawdown < limit

    def can_open_trade(self):
        if self.emergency_stop:
            return False

        if getattr(CONFIG, "emergency_stop", False):
            return False

        if self.trading_blocked:
            return False

        if self.open_trades >= self.max_open_trades:
            return False

        if not self.check_daily_loss():
            return False

        if not self.check_total_drawdown():
            return False

        return True

    def approve_trade(
        self,
        entry_price,
        stop_loss,
        leverage=1.0,
        data_reliable=True
    ):
        self._pending_approval = None

        if not self.can_open_trade():
            return RiskDecision(
                False, "Sistem risk limitleri nedeniyle engellendi."
            )

        if not data_reliable:
            self.trading_blocked = True
            return RiskDecision(
                False, "Piyasa verisi guvenilir degil."
            )

        if entry_price is None or stop_loss is None:
            return RiskDecision(
                False, "Stop-Loss zorunludur."
            )

        if entry_price <= 0 or stop_loss <= 0:
            return RiskDecision(
                False, "Gecersiz fiyat bilgisi."
            )

        if entry_price == stop_loss:
            return RiskDecision(
                False, "Stop-Loss mesafesi sifir."
            )

        if leverage <= 0 or leverage > self.max_leverage:
            return RiskDecision(
                False, "Kaldirac limiti asildi."
            )

        position_size = self.calculate_position_size(
            self.current_balance,
            entry_price,
            stop_loss
        )

        if position_size <= 0:
            return RiskDecision(
                False, "Pozisyon boyutu hesaplanamadi."
            )

        risk_amount = (
            self.current_balance * self.risk_per_trade
        )

        position_value = position_size * entry_price

        max_exposure = self.current_balance * self.max_leverage

        if self.open_exposure + position_value > max_exposure:
            return RiskDecision(
                False, "Toplam portfoy maruziyeti asildi."
            )

        decision = RiskDecision(
            approved=True,
            reason="Risk kontrolu basarili.",
            position_size=position_size,
            risk_amount=risk_amount
        )

        self._pending_approval = decision

        return decision

    def register_trade(self, decision=None):
        if not isinstance(decision, RiskDecision):
            return False

        if decision is not self._pending_approval:
            return False

        if not decision.approved:
            return False

        if not self.can_open_trade():
            return False

        self.open_trades += 1
        self._pending_approval = None

        return True

    def close_trade(self, profit_loss):
        self.current_balance += profit_loss

        if self.current_balance <= 0:
            self.current_balance = 0.0
            self.trading_blocked = True

        if self.current_balance > self.peak_balance:
            self.peak_balance = self.current_balance

        if self.open_trades > 0:
            self.open_trades -= 1

    def activate_emergency_stop(self):
        self.emergency_stop = True
        self.trading_blocked = True
        self._pending_approval = None

    def reset_emergency_stop(self, administrator_approved=False):
        if not administrator_approved:
            return False

        if getattr(CONFIG, "emergency_stop", False):
            return False

        self.emergency_stop = False
        self.trading_blocked = False

        return True

    def set_market_data_reliability(self, reliable):
        if not reliable:
            self.trading_blocked = True
            self._pending_approval = None
            return False

        return True

    def set_exposure(self, exposure):
        if exposure < 0:
            return False

        self.open_exposure = float(exposure)
        return True

    def get_status(self):
        daily_loss = max(
            0.0,
            self.daily_start_balance - self.current_balance
        )

        drawdown = (
            (self.peak_balance - self.current_balance)
            / self.peak_balance
            if self.peak_balance > 0 else 0.0
        )

        return {
            "balance": round(self.current_balance, 2),
            "daily_start_balance": self.daily_start_balance,
            "daily_loss": round(daily_loss, 2),
            "daily_loss_limit": self.max_daily_loss,
            "total_drawdown": round(drawdown, 4),
            "total_drawdown_limit": self.max_total_drawdown,
            "risk_per_trade": self.risk_per_trade,
            "open_trades": self.open_trades,
            "open_exposure": self.open_exposure,
            "emergency_stop": self.emergency_stop,
            "trading_blocked": self.trading_blocked,
            "can_trade": self.can_open_trade()
        }
