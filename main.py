"""
python main.py demo       internetsiz, SAHTE veriyle deneme
python main.py once       canli veriyle tek tur (sanal islem)
python main.py loop       stop izleme 10 sn, strateji tarama 5 dk (sanal)
python main.py backtest   stratejileri karsilastirir (egitim/test ayrimli)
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
import research
import stop_watcher
from config import CONFIG

STOP_POLL_SECONDS = 10


def main(command):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if command == "demo":
        print("SAHTE VERI - sonuclar gercek performans degildir")
        for _, symbol in CONFIG.symbols:
            print(backtester.run(symbol, market_data.demo(zlib.crc32(symbol.encode()))))
    elif command == "backtest":
        data = {}
        for market, symbol in CONFIG.symbols:
            candles = market_data.fetch(market, symbol, 20000)
            if len(candles) > 2000:
                data[symbol] = (market, candles)
            else:
                print(f"{symbol}: yetersiz veri, atlandi")
        print(research.report(data))
    elif command == "once":
        state = broker.load(CONFIG.state_file)
        print(bot.run_once(state, lambda m, s: market_data.fetch(m, s, 1000)))
        broker.save(state, CONFIG.state_file)
    elif command == "loop":
        market_by_symbol = {symbol: market for market, symbol in CONFIG.symbols}
        next_strategy_scan = 0.0
        while True:
            state = broker.load(CONFIG.state_file)
            watch = stop_watcher.check_positions(
                state, market_data.fetch_quote, market_by_symbol, cfg=CONFIG)
            if watch["healthy"] and time.time() >= next_strategy_scan:
                print(bot.run_once(
                    state, lambda m, s: market_data.fetch(m, s, 1000)))
                next_strategy_scan = time.time() + CONFIG.scan_interval_seconds
            elif not watch["healthy"]:
                logging.error("STOP IZLEME SAGLIKSIZ: yeni strateji taramasi/alimi durduruldu")
            broker.save(state, CONFIG.state_file)
            time.sleep(STOP_POLL_SECONDS)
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
