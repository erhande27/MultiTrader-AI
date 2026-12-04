import json
import logging

from config import CONFIG
from ai_brain import AIBrain


def main():

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s"
    )

    print("=" * 40)
    print("       MULTITRADER AI")
    print("=" * 40)

    print("Başlangıç sermayesi:", CONFIG.starting_capital)
    print("Piyasalar:", CONFIG.supported_markets)
    print("İşlem modu:", CONFIG.trading_mode)

    if CONFIG.emergency_stop:
        print("ACİL DURDURMA AKTİF!")
        return

    brain = AIBrain()

    report = brain.get_report()

    print("\nANALİZ RAPORU:")
    print(json.dumps(report, indent=4, ensure_ascii=False))

    print("\nGerçek para ile işlem: KAPALI")
    print("Sistem analiz modunda çalışıyor.")


if __name__ == "__main__":
    main()
