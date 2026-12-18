import unittest

import okx
import okxgoldcheck


class Fake:
    demo = True

    def __init__(self):
        self.calls = []

    def instrument(self, inst):
        self.calls.append(("instrument", inst))
        return {"instId": inst, "state": "live", "quoteCcy": "USDT",
                "minSz": "0.0001", "lotSz": "0.0001", "tickSz": "0.01"}

    def ticker(self, inst):
        self.calls.append(("ticker", inst))
        return 3400.0

    def total(self, ccy):
        self.calls.append(("total", ccy))
        return 0.25 if ccy == "XAUT" else 0.0

    def available(self, ccy):
        self.calls.append(("available", ccy))
        return 100.0


class Tests(unittest.TestCase):
    def test_reports_xaut_read_only(self):
        fake = Fake()
        text = okxgoldcheck.report(fake)
        self.assertIn("XAUT-USDT", text)
        self.assertIn("Son fiyat: 3400", text)
        self.assertIn("EMIR GONDERILMEDI", text)
        self.assertEqual([name for name, _ in fake.calls],
                         ["instrument", "ticker", "total", "available"])

    def test_uses_requested_instrument(self):
        fake = Fake()
        text = okxgoldcheck.report(fake, "XAUT-USDC")
        self.assertIn("XAUT-USDC", text)
        self.assertEqual(fake.calls[0], ("instrument", "XAUT-USDC"))


if __name__ == "__main__":
    unittest.main()
