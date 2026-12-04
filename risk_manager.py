
"""
MultiTrader AI - Risk Manager
Sermayeyi korumak ve riskli işlemleri engellemek için kullanılır.
"""

class RiskManager:

    def __init__(
        self,
        risk_per_trade=0.01,
        max_daily_loss=0.03,
        max_open_trades=3
    ):
        self.risk_per_trade = risk_per_trade
        self.max_daily_loss = max_daily_loss
        self.max_open_trades = max_open_trades

        self.daily_start_balance = 0
        self.current_balance = 0
        self.open_trades = 0

    def set_balance(self, balance):
        if balance <= 0:
            raise ValueError("Bakiye sıfırdan büyük olmalı.")

        self.daily_start_balance = balance
        self.current_balance = balance

    def calculate_position_size(self, balance, entry_price, stop_loss):
        if balance <= 0 or entry_price <= 0:
            return 0

        risk_amount = balance * self.risk_per_trade
        price_difference = abs(entry_price - stop_loss)

        if price_difference <= 0:
            return 0

        position_size = risk_amount / price_difference

        return round(position_size, 8)

    def check_daily_loss(self):
        if self.daily_start_balance <= 0:
            return False

        daily_loss = (
            self.daily_start_balance - self.current_balance
        )

        loss_limit = self.daily_start_balance * self.max_daily_loss

        return daily_loss < loss_limit

    def can_open_trade(self):
        if self.open_trades >= self.max_open_trades:
            return False

        if not self.check_daily_loss():
            return False

        return True

    def register_trade(self):
        if not self.can_open_trade():
            return False

        self.open_trades += 1
        return True

    def close_trade(self, profit_loss):
        self.current_balance += profit_loss

        if self.open_trades > 0:
            self.open_trades -= 1

    def get_status(self):
        return {
            "balance": round(self.current_balance, 2),
            "daily_start_balance": self.daily_start_balance,
            "open_trades": self.open_trades,
            "daily_loss_limit": self.max_daily_loss,
            "can_trade": self.can_open_trade()
        }


if __name__ == "__main__":
    manager = RiskManager()

    manager.set_balance(10000)

    print("Pozisyon büyüklüğü:",
          manager.calculate_position_size(10000, 100, 95))

    print("Risk durumu:", manager.get_status())
  
