import os
import tempfile
import unittest

import okx
import shadow
from test_okx import FakeOkx

NONE = os.path.join(tempfile.mkdtemp(), "STOP")


def client(fake):
    return okx.Client("k", "s", "p", transport=fake, clock=lambda: 1_750_000_000.5)


def paper(*symbols, halted=False):
    return {"halted": halted, "positions": {
        s: {"qty": 0.5, "entry": 100.0, "stop": 95.0, "opened": 1000} for s in symbols}}


def run(fake, p, state, stop_file=NONE):
    return shadow.sync(client(fake), p, state, 1_750_000_000, lambda s: None, stop_file)


class Tests(unittest.TestCase):
    def fresh(self):
        return {"baseline": None, "positions": {}, "log": []}

    def test_mirrors_buy_once_and_sells_when_bot_sells(self):
        fake, state = FakeOkx(), self.fresh()
        fake.coins["BTC"] = 1.0
        events, problems, _ = run(fake, paper("BTC-USD"), state)
        self.assertEqual((len(events), problems), (1, []))
        self.assertIn("BTC-USD", state["positions"])
        self.assertEqual(len(fake.algos), 1)
        events, problems, _ = run(fake, paper("BTC-USD"), state)  # ikinci tur: tekrar alim yok
        self.assertEqual((events, problems), ([], []))
        events, problems, _ = run(fake, paper(), state)
        self.assertEqual(len(events), 1)
        self.assertEqual((state["positions"], fake.algos), ({}, {}))
        self.assertAlmostEqual(fake.coins["BTC"], 1.0, places=3)  # onceki coin duruyor

    def test_order_size_is_capped(self):
        fake, state = FakeOkx(), self.fresh()
        big = paper("BTC-USD")
        big["positions"]["BTC-USD"]["qty"] = 100  # 10.000 $
        run(fake, big, state)
        self.assertLess(fake.coins["BTC"], 0.26)  # 25 $ / 100

    def test_no_buy_with_stop_file_or_halt(self):
        for kwargs in ({"stop_file": __file__}, {}):
            fake, state = FakeOkx(), self.fresh()
            p = paper("BTC-USD", halted=bool(not kwargs))
            events, problems, notes = run(fake, p, state, **kwargs)
            self.assertEqual((events, fake.coins["BTC"]), ([], 0.0))
            self.assertTrue(notes)

    def test_far_price_is_skipped(self):
        fake, state = FakeOkx(price=120.0), self.fresh()
        events, _, notes = run(fake, paper("BTC-USD"), state)
        self.assertEqual(events, [])
        self.assertIn("uzak", notes[0])

    def test_detects_exchange_stop(self):
        fake, state = FakeOkx(), self.fresh()
        run(fake, paper("BTC-USD"), state)
        qty = state["positions"]["BTC-USD"]["qty"]
        fake.algos.clear()
        fake.coins["BTC"] = 0.0  # borsa stopu hepsini satti (kucuk toz sayilmaz)
        events, problems, _ = run(fake, paper(), state)
        self.assertIn("BORSA STOPU", events[0])
        self.assertEqual((state["positions"], problems), ({}, []))

    def test_mismatch_blocks_new_buys(self):
        fake, state = FakeOkx(), self.fresh()
        run(fake, paper(), state)  # baslangic kaydi
        fake.coins["ETH"] = 5.0  # disaridan gelen degisiklik
        events, problems, notes = run(fake, paper("BTC-USD"), state)
        self.assertTrue(problems)
        self.assertEqual((events, fake.coins["BTC"]), ([], 0.0))

    def test_failed_stop_flattens_and_reports(self):
        fake, state = FakeOkx(fail_stop=True), self.fresh()
        events, problems, _ = run(fake, paper("BTC-USD"), state)
        self.assertTrue(problems)
        self.assertEqual(state["positions"], {})
        self.assertLess(fake.coins["BTC"], 0.001)


if __name__ == "__main__":
    unittest.main()
