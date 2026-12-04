
"""
MultiTrader AI - Main Application
Ana uygulama baslatma dosyasi.
"""

import json
import logging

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

    brain = AIBrain(starting_balance=1000)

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
    
