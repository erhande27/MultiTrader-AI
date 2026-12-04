
"""
MultiTrader AI - Trade Memory
İşlem geçmişini JSON dosyasında saklar.
"""

import json
import os
from datetime import datetime, timezone


class TradeMemory:

    def __init__(self, filename="trade_history.json"):
        self.filename = filename
        self.trades = []
        self.load_history()

    def load_history(self):
        if not os.path.exists(self.filename):
            self.trades = []
            return

        try:
            with open(self.filename, "r", encoding="utf-8") as file:
                self.trades = json.load(file)

            if not isinstance(self.trades, list):
                self.trades = []

        except (json.JSONDecodeError, OSError):
            self.trades = []

    def save_history(self):
        with open(self.filename, "w", encoding="utf-8") as file:
            json.dump(
                self.trades,
                file,
                indent=4,
                ensure_ascii=False
            )

    def add_trade(self, symbol, action, entry_price, exit_price, profit_loss):
        trade = {
            "symbol": symbol,
            "action": action,
            "entry_price": entry_price,
            "exit_price": exit_price,
            "profit_loss": profit_loss,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }

        self.trades.append(trade)
        self.save_history()

        return trade

    def get_history(self):
        return self.trades

    def get_statistics(self):
        total = len(self.trades)

        if total == 0:
            return {
                "total_trades": 0,
                "winning_trades": 0,
                "losing_trades": 0,
                "total_profit_loss": 0
            }

        winning = sum(1 for trade in self.trades
                      if trade["profit_loss"] > 0)

        losing = sum(1 for trade in self.trades
                     if trade["profit_loss"] < 0)

        total_profit = sum(
            trade["profit_loss"] for trade in self.trades
        )

        return {
            "total_trades": total,
            "winning_trades": winning,
            "losing_trades": losing,
            "total_profit_loss": round(total_profit, 2)
        }


if __name__ == "__main__":
    memory = TradeMemory()

    memory.add_trade(
        symbol="BTC/USDT",
        action="BUY",
        entry_price=95000,
        exit_price=96000,
        profit_loss=10
    )

    print(memory.get_statistics())
  
