import json
import unittest

import okx
import okxcheck
from test_okx import FakeOkx


def client(fake):
    return okx.Client("k", "s", "p", transport=fake, clock=lambda: 1_750_000_000.5)


class Tests(unittest.TestCase):
    def test_reads_only_and_reports_ok(self):
        fake = FakeOkx()
        text = okxcheck.report(client(fake), lambda s: 100.0)
        self.assertIn("HER SEY TAMAM", text)
        self.assertIn("DEMO", text)
        self.assertFalse([1 for m, p, h in fake.seen if m != "GET"])  # hic emir yok

    def test_big_price_gap_is_flagged(self):
        text = okxcheck.report(client(FakeOkx()), lambda s: 80.0)
        self.assertIn("DIKKAT", text)

    def test_failures_are_listed_without_secrets(self):
        bad = lambda *a: (200, json.dumps({"code": "50101", "msg": "APIKey does not match environment", "data": []}))
        text = okxcheck.report(okx.Client("KEYVALUE", "SECRETVALUE", "PASSVALUE", transport=bad), lambda s: 1.0)
        self.assertIn("sorun var", text)
        for secret in ("KEYVALUE", "SECRETVALUE", "PASSVALUE"):
            self.assertNotIn(secret, text)


if __name__ == "__main__":
    unittest.main()
