
"""
MultiTrader AI - Risk Agent
Islem risklerini denetleyen guvenlik ajani.
"""

import math


class RiskAgent:

    def __init__(self, risk_manager):

        if risk_manager is None:
            raise ValueError("Risk Manager is required.")

        self.risk_manager = risk_manager
        self.emergency_stopped = False

    def _valid_number(self, value):

        return (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
            and value > 0
        )

    def authorize(self, proposal):

        if self.emergency_stopped:
            return False

        if not isinstance(proposal, dict):
            return False

        required = (
            "order_id",
            "symbol",
            "signal",
            "quantity",
            "price",
            "stop_loss"
        )

        if any(key not in proposal for key in required):
            return False

        if not isinstance(proposal["order_id"], str):
            return False

        if not proposal["order_id"].strip():
            return False

        if not isinstance(proposal["symbol"], str):
            return False

        if not proposal["symbol"].strip():
            return False

        signal = proposal["signal"]
        quantity = proposal["quantity"]
        price = proposal["price"]
        stop_loss = proposal["stop_loss"]

        if signal not in ("BUY", "SELL"):
            return False

        if not all(
            self._valid_number(value)
            for value in (quantity, price, stop_loss)
        ):
            return False

        # Risk Manager balance kontrolu
        balance = self.risk_manager.current_balance

        if not self._valid_number(balance):
            return False

        # Alim islemi kontrolleri
        if signal == "BUY":

            if stop_loss >= price:
                return False

            if not self.risk_manager.can_open_trade():
                return False

            # Pozisyon buyuklugu Risk Manager tarafindan hesaplanir.
            approved_quantity = (
                self.risk_manager.calculate_position_size(
                    balance,
                    price,
                    stop_loss
                )
            )

            if not self._valid_number(approved_quantity):
                return False

            # Onaylanmis pozisyon buyuklugu degistirilemez.
            if not math.isclose(
                quantity,
                approved_quantity,
                rel_tol=1e-8,
                abs_tol=1e-8
            ):
                return False

            return True

        # Satis islemi mevcut pozisyonu kapatmak icindir.
        if signal == "SELL":

            if self.risk_manager.open_trades <= 0:
                return False

            return True

        return False

    def approve(self, proposal):
        return self.authorize(proposal)

    def emergency_stop(self):

        self.emergency_stopped = True
        return True

    def reset_emergency_stop(self):

        self.emergency_stopped = False
        return True

    def get_status(self):

        return {
            "agent": "RiskAgent",
            "emergency_stopped": self.emergency_stopped,
            "risk_manager_connected": True,
            "current_balance": self.risk_manager.current_balance,
            "open_trades": self.risk_manager.open_trades,
            "can_trade": (
                not self.emergency_stopped
                and self.risk_manager.can_open_trade()
            )
      }
      
