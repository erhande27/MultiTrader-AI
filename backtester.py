
"""
MultiTrader AI - Backtester
Sermaye ve pozisyon hesaplamalari duzeltilmis test motoru.
"""

from finder import Finder


class Backtester:

    def __init__(self, starting_balance=1000, fee_rate=0.001):
        self.starting_balance = starting_balance
        self.fee_rate = fee_rate
        self.finder = Finder(min_score=60)

    def run(self, symbol, prices):

        if self.starting_balance <= 0:
            raise ValueError("Starting balance must be positive.")

        if not prices or any(p <= 0 for p in prices):
            raise ValueError("Prices must be positive.")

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

                action = signal["signal"]

                if action == "BUY" and position is None:

                    quantity = balance / (
                        current_price * (1 + self.fee_rate)
                    )

                    if quantity > 0:
                        entry_fee = (
                            quantity * current_price * self.fee_rate
                        )

                        balance -= (
                            quantity * current_price + entry_fee
                        )

                        position = {
                            "entry_price": current_price,
                            "quantity": quantity,
                            "entry_fee": entry_fee
                        }

                elif action == "SELL" and position is not None:

                    revenue = (
                        position["quantity"] * current_price
                    )

                    exit_fee = revenue * self.fee_rate

                    profit = (
                        revenue
                        - exit_fee
                        - position["quantity"] * position["entry_price"]
                        - position["entry_fee"]
                    )

                    balance += revenue - exit_fee

                    trades.append({
                        "entry_price": position["entry_price"],
                        "exit_price": current_price,
                        "profit_loss": round(profit, 4)
                    })

                    position = None

            equity = balance

            if position is not None:
                equity += position["quantity"] * current_price

            equity_curve.append(equity)

        # Acik pozisyonu son fiyattan kapat.
        if position is not None:

            current_price = prices[-1]
            revenue = position["quantity"] * current_price
            exit_fee = revenue * self.fee_rate

            profit = (
                revenue
                - exit_fee
                - position["quantity"] * position["entry_price"]
                - position["entry_fee"]
            )

            balance += revenue - exit_fee

            trades.append({
                "entry_price": position["entry_price"],
                "exit_price": current_price,
                "profit_loss": round(profit, 4)
            })

            position = None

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
            "trades": trades
        }


if __name__ == "__main__":

    prices = [100 + i * 0.5 for i in range(100)]

    tester = Backtester(starting_balance=1000)

    print(tester.run("TEST/USDT", prices))
    
