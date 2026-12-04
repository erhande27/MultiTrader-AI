
"""
MultiTrader AI - Execution Agent
Guvenli sanal islem motoru.
"""

import json
import os
from datetime import datetime, timezone


class ExecutionAgent:

    def __init__(
        self,
        risk_check,
        starting_balance=1000.0,
        fee_rate=0.001,
        state_file="execution_state.json",
        history_file="execution_history.json"
    ):

        if not callable(risk_check):
            raise ValueError("Risk Manager authorization is required.")

        if starting_balance <= 0 or fee_rate < 0 or fee_rate >= 1:
            raise ValueError("Invalid balance or fee rate.")

        self.risk_check = risk_check
        self.starting_balance = float(starting_balance)
        self.fee_rate = float(fee_rate)
        self.state_file = state_file
        self.history_file = history_file

        self.balance = self.starting_balance
        self.positions = {}
        self.executed_orders = set()
        self.emergency_stopped = False

        self._load_state()

    def _load_state(self):

        if not os.path.exists(self.state_file):
            return

        try:
            with open(self.state_file, "r") as file:
                data = json.load(file)

            self.balance = data["balance"]
            self.positions = data["positions"]
            self.executed_orders = set(data["executed_orders"])
            self.emergency_stopped = data["emergency_stopped"]

        except (OSError, ValueError, KeyError, TypeError):
            raise RuntimeError(
                "Execution state could not be loaded safely."
            )

    def _save_state(self):

        data = {
            "balance": self.balance,
            "positions": self.positions,
            "executed_orders": list(self.executed_orders),
            "emergency_stopped": self.emergency_stopped
        }

        temp_file = self.state_file + ".tmp"

        with open(temp_file, "w") as file:
            json.dump(data, file, indent=4)

        os.replace(temp_file, self.state_file)

    def _record(self, action, details):

        record = {
            "timestamp": datetime.now(
                timezone.utc
            ).isoformat(),
            "action": action,
            "details": details
        }

        history = []

        if os.path.exists(self.history_file):
            try:
                with open(self.history_file, "r") as file:
                    history = json.load(file)
            except (OSError, ValueError):
                raise RuntimeError("Trade history is corrupted.")

        history.append(record)

        temp_file = self.history_file + ".tmp"

        with open(temp_file, "w") as file:
            json.dump(history, file, indent=4)

        os.replace(temp_file, self.history_file)

    def execute(self, proposal):

        if self.emergency_stopped:
            return {"status": "BLOCKED", "reason": "Emergency stop active."}

        if not isinstance(proposal, dict):
            return {"status": "REJECTED", "reason": "Invalid proposal."}

        required = (
            "order_id",
            "symbol",
            "signal",
            "quantity",
            "price",
            "stop_loss"
        )

        if any(key not in proposal for key in required):
            return {"status": "REJECTED", "reason": "Missing proposal fields."}

        order_id = proposal["order_id"]
        symbol = proposal["symbol"]
        signal = proposal["signal"]
        quantity = proposal["quantity"]
        price = proposal["price"]
        stop_loss = proposal["stop_loss"]

        if not isinstance(order_id, str) or not order_id.strip():
            return {"status": "REJECTED", "reason": "Invalid order ID."}

        if order_id in self.executed_orders:
            return {"status": "REJECTED", "reason": "Duplicate order."}

        if (
            not isinstance(symbol, str)
            or not symbol.strip()
            or signal not in ("BUY", "SELL")
        ):
            return {"status": "REJECTED", "reason": "Invalid symbol or signal."}

        if any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not 0 < value < float("inf")
            for value in (quantity, price, stop_loss)
        ):
            return {"status": "REJECTED", "reason": "Invalid trade values."}

        if signal == "BUY" and stop_loss >= price:
            return {"status": "REJECTED", "reason": "Invalid stop-loss."}

        if signal == "SELL" and symbol not in self.positions:
            return {"status": "REJECTED", "reason": "No open position."}

        if signal == "SELL":
            position = self.positions[symbol]

            if quantity != position["quantity"]:
                return {
                    "status": "REJECTED",
                    "reason": "Position size cannot be changed."
                }

            if stop_loss != position["stop_loss"]:
                return {
                    "status": "REJECTED",
                    "reason": "Approved stop-loss cannot be changed."
                }

        try:
            authorized = self.risk_check(proposal)
        except Exception as error:
            self._record("AUTHORIZATION_ERROR", {
                "order_id": order_id,
                "error": str(error)
            })
            return {"status": "REJECTED", "reason": "Risk check failed."}

        if authorized is not True:
            self._record("REJECTED", {
                "order_id": order_id,
                "reason": "Risk Manager denied execution."
            })
            return {"status": "REJECTED", "reason": "Risk Manager denied."}

        notional = quantity * price
        fee = notional * self.fee_rate

        if signal == "BUY":

            total_cost = notional + fee

            if total_cost > self.balance:
                return {"status": "REJECTED", "reason": "Insufficient balance."}

            self.balance -= total_cost

            self.positions[symbol] = {
                "quantity": quantity,
                "entry_price": price,
                "entry_fee": fee,
                "stop_loss": stop_loss
            }

        else:

            position = self.positions[symbol]

            revenue = notional - fee

            profit = (
                revenue
                - position["quantity"] * position["entry_price"]
                - position["entry_fee"]
            )

            self.balance += revenue
            del self.positions[symbol]

        self.executed_orders.add(order_id)

        result = {
            "order_id": order_id,
            "symbol": symbol,
            "signal": signal,
            "quantity": quantity,
            "price": price,
            "fee": round(fee, 4),
            "balance": round(self.balance, 4)
        }

        if signal == "SELL":
            result["profit_loss"] = round(profit, 4)

        self._record("EXECUTED", result)
        self._save_state()

        return {"status": "EXECUTED", "result": result}

    def monitor_positions(self, current_prices):

        alerts = []

        for symbol, position in list(self.positions.items()):

            if symbol not in current_prices:
                continue

            price = current_prices[symbol]

            if price <= 0:
                continue

            if price <= position["stop_loss"]:
                alerts.append({
                    "symbol": symbol,
                    "status": "STOP_LOSS_TRIGGERED",
                    "price": price
                })

        return alerts

    def emergency_stop(self):

        self.emergency_stopped = True
        self._save_state()

        self._record("EMERGENCY_STOP", {
            "status": "ALL_EXECUTION_BLOCKED"
        })

        return True

    def reset_emergency_stop(self):

        self.emergency_stopped = False
        self._save_state()

        self._record("EMERGENCY_STOP_RESET", {
            "status": "MANUAL_RESET"
        })

        return True

    def get_status(self):

        return {
            "mode": "PAPER_TRADING_ONLY",
            "real_trading": False,
            "balance": round(self.balance, 2),
            "open_positions": self.positions,
            "emergency_stopped": self.emergency_stopped,
            "executed_orders": len(self.executed_orders)
      }
      
