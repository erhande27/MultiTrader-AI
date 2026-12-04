"""
python main.py demo       internetsiz, SAHTE veriyle deneme
python main.py once       canli veriyle tek tur (sanal islem)
python main.py loop       surekli calisir (Ctrl+C ile durur)
python main.py backtest   gecmis veri testi
python main.py status     sanal hesap durumu
"""
import logging
import sys
import time
import zlib

import backtester
import bot
import broker
import market_data
from config import CONFIG


def main(command):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    if command == "demo":
        print("SAHTE VERI - sonuclar gercek performans degildir")
        for _, symbol in CONFIG.symbols:
            print(backtester.run(symbol, market_data.demo(zlib.crc32(symbol.encode()))))
    elif command == "backtest":
        for market, symbol in CONFIG.symbols:
            candles = market_data.fetch(market, symbol)
            print(backtester.run(symbol, candles) if len(candles) > 100 else f"{symbol}: yetersiz veri")
    elif command in ("once", "loop"):
        while True:
            state = broker.load(CONFIG.state_file)
            print(bot.run_once(state, lambda m, s: market_data.fetch(m, s, 300)))
            broker.save(state, CONFIG.state_file)
            if command == "once":
                break
            time.sleep(CONFIG.scan_interval_seconds)
    elif command == "status":
        state = broker.load(CONFIG.state_file)
        print("Bakiye:", round(broker.equity(state), 2), "Kilit:", state["halted"])
        print("Acik pozisyonlar:", state["positions"])
        print("Son islemler:", state["trades"][-10:])
    else:
        print(__doc__)


if __name__ == "__main__":
    try:
        main(sys.argv[1] if len(sys.argv) > 1 else "")
    except KeyboardInterrupt:
        print("Durduruldu.")
