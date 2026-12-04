
"""
MultiTrader AI - Backtester
Gelistirilmis sermaye ve pozisyon test motoru.
"""

import math
from finder import Finder


class Backtester:

    def __init__(self, starting_balance=1000, fee_rate=0.001):

        if not math.isfinite(starting_balance) or starting_balance <= 0:
            raise ValueError("Starting balance must be positive.")

        if not math.isfinite(fee_rate) or not 0 <= fee_rate < 1:
            raise ValueError("Fee rate must be between 0 and 1.")

        self.starting_balance = float(starting_balance)
        self.fee_rate = float(fee_rate)
        self.finder = Finder(min_score=60)

    def run(self, symbol, prices):

        if not isinstance(prices, (list, tuple)) or len(prices) < 21:
            raise ValueError("At least 21 price values are required.")

        if any(
            isinstance(p, bool)
            or not isinstance(p, (int, float))
            or not math.isfinite(p)
            or p <= 0
            for p in prices
        ):
            raise ValueError("All prices must be positive finite numbers.")

        balance = self.starting_balance
        position = None
        trades = []
        equity_curve = [balance]

        for index in range(20, len(prices)):

            current_price = prices[index]

            signal = self.finder.analyze_market(
                symbol,
                prices[:index + 1]
            )

            if signal is not None:

                action = signal.get("signal")

                if action == "BUY" and position is None:

                    quantity = balance / (
                        current_price * (1 + self.fee_rate)
                    )

                    if quantity > 0:

                        entry_cost = quantity * current_price
                        entry_fee = entry_cost * self.fee_rate

                        balance -= entry_cost + entry_fee

                        position = {
                            "entry_price": current_price,
                            "quantity": quantity,
                            "entry_fee": entry_fee
                        }

                elif action == "SELL" and position is not None:

                    trades.append(
                        self._close_position(
                            position,
                            current_price,
                            balance
                        )
                    )

                    balance = (
                        trades[-1]["balance_after"]
                    )

                    position = None

            equity = balance

            if position is not None:
                market_value = position["quantity"] * current_price
                estimated_exit_fee = market_value * self.fee_rate

                equity += market_value - estimated_exit_fee

            equity_curve.append(equity)

        # Acik pozisyonu son fiyattan kapat.

        if position is not None:

            trade = self._close_position(
                position,
                prices[-1],
                balance
            )

            trades.append(trade)
            balance = trade["balance_after"]
            equity_curve.append(balance)

        winning = sum(
            1 for trade in trades
            if trade["profit_loss"] > 0
        )

        losing = sum(
            1 for trade in trades
            if trade["profit_loss"] < 0
        )

        peak = self.starting_balance
        max_drawdown = 0

        for equity in equity_curve:

            peak = max(peak, equity)

            if peak > 0:
                drawdown = (peak - equity) / peak * 100
                max_drawdown = max(max_drawdown, drawdown)

        return {
            "symbol": symbol,
            "starting_balance": self.starting_balance,
            "ending_balance": round(balance, 2),
            "total_profit_loss": round(
                balance - self.starting_balance, 2
            ),
            "total_trades": len(trades),
            "winning_trades": winning,
            "losing_trades": losing,
            "win_rate": round(
                winning / len(trades) * 100, 2
            ) if trades else 0,
            "max_drawdown_percent": round(max_drawdown, 2),
            "trades": [
                {
                    key: value
                    for key, value in trade.items()
                    if key != "balance_after"
                }
                for trade in trades
            ]
        }

    def _close_position(self, position, current_price, balance):

        quantity = position["quantity"]

        revenue = quantity * current_price
        exit_fee = revenue * self.fee_rate

        profit = (
            revenue
            - exit_fee
            - quantity * position["entry_price"]
            - position["entry_fee"]
        )

        return {
            "entry_price": position["entry_price"],
            "exit_price": current_price,
            "quantity": quantity,
            "entry_fee": round(position["entry_fee"], 4),
            "exit_fee": round(exit_fee, 4),
            "profit_loss": round(profit, 4),
            "profit_loss_percent": round(
                profit / (
                    quantity * position["entry_price"]
                    + position["entry_fee"]
                ) * 100, 2
            ),
            "balance_after": balance + revenue - exit_fee
        }


if __name__ == "__main__":

    prices = [100 + i * 0.5 for i in range(100)]

    tester = Backtester(starting_balance=1000)

    print(tester.run("TEST/USDT", prices))
    
