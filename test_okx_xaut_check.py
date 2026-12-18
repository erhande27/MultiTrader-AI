import json
import unittest

import okx
import okx_xaut_check


class FakeOkx:
    def __init__(self, state="live"):
        self.state = state
        self.seen = []

    def __call__(self, method, url, headers, body):
        from urllib.parse import urlparse, parse_qs
        parsed = urlparse(url)
        self.seen.append((method, parsed.path, headers))
        if parsed.path.endswith("/instruments"):
            data = [{"instId": "XAUT-USDT", "state": self.state, "quoteCcy": "USDT",
                     "minSz": "0.0001", "lotSz": "0.0001", "tickSz": "0.01"}]
        elif parsed.path.endswith("/ticker"):
            data = [{"last": "3000.0"}]
        elif parsed.path.endswith("/account/balance"):
            data = [{"details": [{"ccy": "USDT", "availBal": "1000"},
                                 {"ccy": "XAUT", "availBal": "0.25"}]}]
        else:
            return 200, json.dumps({"code": "50000", "msg": "unexpected", "data": []})
        return 200, json.dumps({"code": "0", "msg": "", "data": data})


def client(fake):
    return okx.Client("test-key", "test-secret", "test-pass", demo=True,
                      transport=fake, clock=lambda: 1_750_000_000.5)


class Tests(unittest.TestCase):
    def test_xaut_spot_read_check_uses_demo_header_and_sends_no_orders(self):
        fake = FakeOkx()
        text = okx_xaut_check.report(client(fake))
        self.assertIn("XAUT-USDT spot aktif", text)
        self.assertIn("XAUT-USDT son fiyat: 3000", text)
        self.assertIn("USDT demo bakiyesi: 1000", text)
        self.assertIn("XAUT demo bakiyesi: 0.25", text)
        self.assertIn("Emir gonderimi: YAPILMADI", text)
        self.assertTrue(all(method == "GET" for method, _, _ in fake.seen))
        self.assertTrue(all(headers.get("x-simulated-trading") == "1"
                            for _, _, headers in fake.seen))

    def test_non_live_instrument_is_rejected(self):
        text = okx_xaut_check.report(client(FakeOkx(state="suspend")))
        self.assertIn("Enstruman islemde degil", text)
        self.assertIn("Sonuc:", text)

    def test_report_never_discloses_credentials(self):
        fake = FakeOkx()
        text = okx_xaut_check.report(client(fake))
        for secret in ("test-key", "test-secret", "test-pass"):
            self.assertNotIn(secret, text)


if __name__ == "__main__":
    unittest.main()
