import unittest

import market_data
import simulate

NOW = 1_750_000_000


class Tests(unittest.TestCase):
    def test_no_future_data(self):
        data = {"BTC-USD": market_data.demo(1, 3000, NOW)}
        start, middle = data["BTC-USD"][2100][0], data["BTC-USD"][2500][0]
        cut = {"BTC-USD": data["BTC-USD"][:2501]}
        self.assertEqual(simulate.run(data, start, middle), simulate.run(cut, start, middle))

    def test_report(self):
        data = {"BTC-USD": market_data.demo(2, 3000, NOW), "ETH-USD": market_data.demo(3, 3000, NOW)}
        self.assertIn("son %40", simulate.report(data))
        self.assertIn("yeterli veri yok", simulate.report({}))


if __name__ == "__main__":
    unittest.main()
