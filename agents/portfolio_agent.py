
"""
MultiTrader AI - Portfolio Agent
Portfoy ve sermaye yonetimi ajani.
"""

import math


class PortfolioAgent:

    def __init__(self, starting_balance=1000.0):

        if (
            isinstance(starting_balance, bool)
            or not isinstance(starting_balance, (int, float))
            or not math.isfinite(starting_balance)
            or starting_balance <= 0
        ):
            raise ValueError("Starting balance must be positive.")

        self.starting_balance = float(starting_balance)
        self.cash_balance = float(starting_balance)
        self.positions = {}

    def _valid_number(self, value):

        return (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
            and value > 0
        )

    def add_position(
        self,
        symbol,
        market,
        quantity,
        entry_price
    ):

        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError("Invalid symbol.")

        if market not in ("forex", "crypto", "stock"):
            raise ValueError("Unsupported market.")

        if not self._valid_number(quantity):
            raise ValueError("Invalid quantity.")

        if not self._valid_number(entry_price):
            raise ValueError("Invalid entry price.")

        if symbol in self.positions:
            raise ValueError("Position already exists.")

        cost = quantity * entry_price

        if cost > self.cash_balance:
            raise ValueError("Insufficient portfolio balance.")

        self.cash_balance -= cost

        self.positions[symbol] = {
            "market": market,
            "quantity": float(quantity),
            "entry_price": float(entry_price),
            "current_price": float(entry_price)
        }

        return True

    def update_price(self, symbol, current_price):

        if symbol not in self.positions:
            raise ValueError("Position not found.")

        if not self._valid_number(current_price):
            raise ValueError("Invalid current price.")

        self.positions[symbol]["current_price"] = float(
            current_price
        )

        return True

    def close_position(self, symbol):

        if symbol not in self.positions:
            raise ValueError("Position not found.")

        position = self.positions.pop(symbol)

        revenue = (
            position["quantity"] * position["current_price"]
        )

        cost = (
            position["quantity"] * position["entry_price"]
        )

        profit_loss = revenue - cost

        self.cash_balance += revenue

        return {
            "symbol": symbol,
            "profit_loss": round(profit_loss, 4),
            "cash_balance": round(self.cash_balance, 2)
        }

    def get_portfolio_value(self):

        positions_value = sum(
            position["quantity"] * position["current_price"]
            for position in self.positions.values()
        )

        return round(
            self.cash_balance + positions_value,
            4
        )

    def get_market_distribution(self):

        distribution = {
            "forex": 0.0,
            "crypto": 0.0,
            "stock": 0.0
        }

        for position in self.positions.values():

            market = position["market"]

            value = (
                position["quantity"]
                * position["current_price"]
            )

            distribution[market] += value

        total = self.get_portfolio_value()

        return {
            market: {
                "value": round(value, 2),
                "percentage": round(
                    value / total * 100, 2
                ) if total > 0 else 0
            }
            for market, value in distribution.items()
        }

    def get_report(self):

        portfolio_value = self.get_portfolio_value()

        profit_loss = portfolio_value - self.starting_balance

        return {
            "starting_balance": self.starting_balance,
            "cash_balance": round(self.cash_balance, 2),
            "portfolio_value": portfolio_value,
            "total_profit_loss": round(profit_loss, 2),
            "profit_loss_percent": round(
                profit_loss / self.starting_balance * 100,
                2
            ),
            "open_positions": len(self.positions),
            "positions": self.positions,
            "market_distribution": self.get_market_distribution()
        }


if __name__ == "__main__":

    portfolio = PortfolioAgent(1000)

    portfolio.add_position(
        "BTC/USDT",
        "crypto",
        0.01,
        50000
    )

    portfolio.update_price("BTC/USDT", 52000)

    print(portfolio.get_report())
  
