import os
import tempfile
import unittest

import okx
import okxtest
from test_okx import FakeOkx


def client(fake):
    return okx.Client("k", "s", "p", transport=fake, clock=lambda: 1_750_000_000.5)


class Tests(unittest.TestCase):
    none = os.path.join(tempfile.mkdtemp(), "STOP")

    def test_full_cycle_leaves_preloaded_coin_alone(self):
        fake = FakeOkx()
        fake.coins["BTC"] = 1.0
        ok, lines = okxtest.run(client(fake), now=1, sleep=lambda s: None, stop_file=self.none)
        self.assertTrue(ok, lines)
        self.assertEqual(fake.algos, {})
        self.assertAlmostEqual(fake.coins["BTC"], 1.0, places=3)

    def test_stop_failure_is_reported_and_flattened(self):
        fake = FakeOkx(fail_stop=True)
        ok, lines = okxtest.run(client(fake), now=2, sleep=lambda s: None, stop_file=self.none)
        self.assertFalse(ok)
        self.assertLess(fake.coins["BTC"], 0.001)

    def test_demo_only(self):
        self.assertTrue(client(FakeOkx()).demo)
        with self.assertRaises(SystemExit):
            os.environ.pop("ONAY", None)
            okxtest.main()

    def test_plain_numbers(self):
        self.assertEqual(okx.plain("2E-8"), "0.00000002")
        self.assertEqual(okx.plain(0.5), "0.5")


if __name__ == "__main__":
    unittest.main()
