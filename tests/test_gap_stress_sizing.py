import unittest
from dataclasses import replace

import risk_manager
from config import CONFIG


class GapStressSizingTests(unittest.TestCase):
    def test_position_size_reserves_gap_stress_inside_risk_budget(self):
        cfg = replace(CONFIG, risk_per_trade=0.005, gap_stress_fraction=0.08)
        equity, cash, entry, stop = 1000.0, 1000.0, 100.0, 95.0
        qty = risk_manager.position_size(equity, cash, entry, stop, cfg)
        fill = entry * (1 + cfg.slippage)
        stop_fill = stop * (1 - cfg.slippage)
        stressed_loss_per_unit = (
            fill - stop_fill + fill * cfg.gap_stress_fraction
            + (fill + stop_fill) * cfg.fee_rate
        )
        self.assertLessEqual(qty * stressed_loss_per_unit,
                             equity * cfg.risk_per_trade + 1e-9)

    def test_gap_stress_reduces_size_vs_stop_only_sizing(self):
        base = replace(CONFIG, gap_stress_fraction=0.0)
        stressed = replace(CONFIG, gap_stress_fraction=0.08)
        plain_qty = risk_manager.position_size(1000.0, 1000.0, 100.0, 95.0, base)
        stressed_qty = risk_manager.position_size(1000.0, 1000.0, 100.0, 95.0, stressed)
        self.assertLess(stressed_qty, plain_qty)


if __name__ == "__main__":
    unittest.main()
