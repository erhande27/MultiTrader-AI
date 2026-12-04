
"""
MultiTrader AI - Risk Manager
Merkezi risk ayarlarıyla sermaye koruma sistemi.
"""

from config import CONFIG


class RiskManager:

    def __init__(self, max_open_trades=3):
        self.risk_per_trade = CONFIG.max_risk_per_trade
        self.max_daily_loss = CONFIG.max_daily_loss
        self.max_total_drawdown = CONFIG.max_total_drawdown
        self.max_open_trades = max_open_trades

        self.daily_start_balance = 0.0
        self.current_balance = 0.0
        self.peak_balance = 0.0
        self.open_trades = 0

    def set_balance(self, balance):
        if balance <= 0:
            raise ValueError("Bakiye sıfırdan büyük olmalı.")

        self.daily_start_balance = balance
        self.current_balance = balance
        self.peak_balance = max(self.peak_balance, balance)

    def calculate_position_size(self, balance, entry_price, stop_loss):
        if balance <= 0 or entry_price <= 0:
            return 0

        price_difference = abs(entry_price - stop_loss)

        if price_difference <= 0:
            return 0

        risk_amount = balance * self.risk_per_trade
        return round(risk_amount / price_difference, 8)

    def check_daily_loss(self):
        if self.daily_start_balance <= 0:
            return False

        daily_loss = self.daily_start_balance - self.current_balance
        loss_limit = self.daily_start_balance * self.max_daily_loss

        return daily_loss < loss_limit

    def check_total_drawdown(self):
        if self.peak_balance <= 0:
            return False

        drawdown = self.peak_balance - self.current_balance
        limit = self.peak_balance * self.max_total_drawdown

        return drawdown < limit

    def can_open_trade(self):
        if CONFIG.emergency_stop:
            return False

        if self.open_trades >= self.max_open_trades:
            return False

        if not self.check_daily_loss():
            return False

        if not self.check_total_drawdown():
            return False

        return True

    def register_trade(self):
        if not self.can_open_trade():
            return False

        self.open_trades += 1
        return True

    def close_trade(self, profit_loss):
        self.current_balance += profit_loss

        if self.current_balance > self.peak_balance:
            self.peak_balance = self.current_balance

        if self.open_trades > 0:
            self.open_trades -= 1

    def get_status(self):
        return {
            "balance": round(self.current_balance, 2),
            "daily_start_balance": self.daily_start_balance,
            "open_trades": self.open_trades,
            "can_trade": self.can_open_trade(),
            "daily_loss_limit": self.max_daily_loss,
            "total_drawdown_limit": self.max_total_drawdown
        }
        
