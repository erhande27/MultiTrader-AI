import unittest
from datetime import datetime, timezone

import research


class CommonCalendarSplitTests(unittest.TestCase):
    def test_walk_forward_folds_compound_one_shared_account(self):
        points = [
            (None, 1000.0),
            (100, 1010.0),
            (150, 1020.0),
            (200, 1010.0),
            (250, 1030.0),
            (300, 1025.0),
        ]
        result = research._shared_fold_metrics(
            {"equity_curve": points, "islemler": []},
            [(100, 199), (200, 299), (300, 300)],
            1000.0,
        )
        self.assertEqual(len(result), 3)
        self.assertAlmostEqual(result[0]["baslangic_bakiye"], 1000.0)
        self.assertAlmostEqual(result[0]["bitis_bakiye"], 1020.0)
        self.assertAlmostEqual(result[1]["baslangic_bakiye"], 1020.0)
        self.assertAlmostEqual(result[1]["bitis_bakiye"], 1030.0)
        self.assertAlmostEqual(result[2]["baslangic_bakiye"], 1030.0)
        self.assertAlmostEqual(result[2]["bitis_bakiye"], 1025.0)
        self.assertTrue(all(fold["ortak_hesap"] for fold in result))

    def _rows(self, start, count):
        return [(start + i * 3600, 100.0, 101.0, 99.0, 100.0) for i in range(count)]

    def test_all_assets_use_one_shared_cut_timestamp(self):
        start = int(datetime(2025, 1, 1, tzinfo=timezone.utc).timestamp())
        data = {
            "AAPL": ("stock", self._rows(start, 800)),
            "BTC-USD": ("crypto", self._rows(start - 50 * 3600, 900)),
            "EURUSD=X": ("forex", self._rows(start + 25 * 3600, 700)),
        }
        prepared, starts = research.portfolio_data(data, 3600, "test")
        self.assertEqual(set(prepared), {"AAPL", "BTC-USD", "EURUSD=X"})
        first_test_times = {
            symbol: rows[starts[symbol]][0]
            for symbol, (_, rows) in prepared.items()
        }
        self.assertEqual(len(set(first_test_times.values())), 1)

    def test_cut_candle_is_excluded_from_both_sides(self):
        start = int(datetime(2025, 1, 1, tzinfo=timezone.utc).timestamp())
        data = {
            "A": ("crypto", self._rows(start, 800)),
            "B": ("forex", self._rows(start, 800)),
        }
        train, _ = research.portfolio_data(data, 3600, "train")
        test, test_starts = research.portfolio_data(data, 3600, "test")
        self.assertEqual(train["A"][1][-1][0] + 7200, test["A"][1][test_starts["A"]][0])
        self.assertEqual(test["A"][1][test_starts["A"]][0],
                         test["B"][1][test_starts["B"]][0])


if __name__ == "__main__":
    unittest.main()
