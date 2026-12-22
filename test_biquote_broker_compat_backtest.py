"""Unit tests for broker-compatible minimum-lot sizing; no network or orders."""
import unittest
from biquote_h4_broker_compat_backtest import (
    MIN_VOLUME, VOLUME_STEP, floor_volume, minimum_lot_stop_risk, size_volume
)


class BrokerCompatibleSizingTests(unittest.TestCase):
    def test_volume_is_floored_to_broker_step(self):
        self.assertEqual(floor_volume(0.019), 0.01)
        self.assertEqual(floor_volume(0.009), 0.0)
        self.assertEqual(floor_volume(0.029), 0.02)

    def test_minimum_lot_stop_risk_includes_costs(self):
        risk = minimum_lot_stop_risk(3600.0, 100.0)
        self.assertGreater(risk, 100.0 * MIN_VOLUME * 100.0)

    def test_buy_and_sell_stop_risk_are_directionally_symmetric(self):
        buy = minimum_lot_stop_risk(3600.0, 25.0, side=1)
        sell = minimum_lot_stop_risk(3600.0, 25.0, side=-1)
        self.assertGreater(buy, 0)
        self.assertGreater(sell, 0)
        # Percentage slippage and fees are applied adversely on both sides.
        self.assertAlmostEqual(buy, sell, places=6)

    def test_sell_sizing_uses_sell_stop_risk(self):
        volume, status, min_risk, planned = size_volume(
            equity=10000.0, free_margin=10000.0, entry=3600.0,
            stop_distance=10.0, side=-1
        )
        self.assertGreaterEqual(volume, MIN_VOLUME)
        self.assertEqual(status, "OK")
        self.assertLessEqual(planned, 50.0)

    def test_no_trade_when_minimum_lot_exceeds_risk_budget(self):
        volume, status, min_risk, planned = size_volume(
            equity=1000.0, free_margin=1000.0, entry=3600.0, stop_distance=100.0
        )
        self.assertEqual(volume, 0.0)
        self.assertEqual(status, "BELOW_MINIMUM_OR_RISK_MARGIN_LIMIT")
        self.assertGreater(min_risk, 1000.0 * 0.005)
        self.assertEqual(planned, 0.0)

    def test_minimum_lot_can_pass_only_when_budget_allows(self):
        volume, status, min_risk, planned = size_volume(
            equity=10000.0, free_margin=10000.0, entry=3600.0, stop_distance=10.0
        )
        self.assertGreaterEqual(volume, MIN_VOLUME)
        self.assertEqual(volume % VOLUME_STEP, 0.0)
        self.assertEqual(status, "OK")
        self.assertLessEqual(planned, 10000.0 * 0.005)

    def test_margin_limit_can_block_trade(self):
        volume, status, _, planned = size_volume(
            equity=10000.0, free_margin=1.0, entry=3600.0, stop_distance=10.0
        )
        self.assertEqual(volume, 0.0)
        self.assertEqual(status, "BELOW_MINIMUM_OR_RISK_MARGIN_LIMIT")
        self.assertEqual(planned, 0.0)


if __name__ == "__main__":
    unittest.main()
