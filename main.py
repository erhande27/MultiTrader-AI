
"""
MultiTrader AI - Main Application
Ana uygulama baslatma dosyasi.
"""

import json
import logging

from config import CONFIG
from ai_brain import AIBrain


def main():

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s"
    )

    print("=" * 45)
    print("       MULTITRADER AI")
    print("   MULTI-MARKET TRADING SYSTEM")
    print("=" * 45)

    print("\nSistem ayarlari:")
    print("Baslangic sermayesi:", CONFIG.starting_capital)
    print("Islem modu:", CONFIG.trading_mode)
    print("Gercek islem:", CONFIG.real_trading_enabled)
    print("Acil durdurma:", CONFIG.emergency_stop)

    if CONFIG.emergency_stop:
        print("\nACIL DURDURMA AKTIF!")
        print("Piyasa taramasi yapilmadi.")
        return

    brain = AIBrain()

    print("\nPiyasalar taraniyor...")
    print("Forex, Crypto ve Stocks")

    report = brain.get_report()

    print("\nANALIZ SONUCLARI")
    print("-" * 45)

    print(json.dumps(
        report,
        indent=4,
        ensure_ascii=False
    ))

    print("\nSistem analizini tamamladi.")
    print("Gercek emir gonderimi: KAPALI")
    print("=" * 45)


if __name__ == "__main__":
    main()
    
