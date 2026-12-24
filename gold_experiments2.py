"""
Ikinci tur - yalnizca GECMIS VERI DENEMESI. Kiyas: hedefsiz surum.
Olcut (sonuc gorulmeden): dort metalin en az ucunde PF kiyastan yuksek VE net kiyasin %90'indan az degil.
"""
import gold_experiments as lab
import gold_lab
from config import CONFIG, for_market

VARIANTS = {
    "kiyas_hedefsiz": {},
    "hedefsiz+iz_3atr": {"trail": 3.0},
    "hedefsiz+iz_5atr": {"trail": 5.0},
    "hedefsiz+kanal96": {"entry": 96},
    "hedefsiz+cikis48": {"exit": 48},
    "hedefsiz+cikis12": {"exit": 12},
    "hedefsiz+stop3.5": {"stop": 3.5},
    "hedefsiz+stop1.5": {"stop": 1.5},
}


def main():
    cfg = for_market(CONFIG, "gold")
    everything, scores = {name: [] for name in VARIANTS}, {}
    for symbol in ("GC=F", "SI=F", "PL=F", "HG=F"):
        candles = lab.history(symbol)
        if len(candles) < 800:
            raise SystemExit(f"{symbol}: VERI YETERSIZ")
        facts = lab.features(candles)
        for name, change in VARIANTS.items():
            trades = lab.backtest(candles, facts, cfg, target=0, **change)
            everything[name] += trades
            gain = sum(t["pnl"] for t in trades if t["pnl"] > 0)
            loss = -sum(t["pnl"] for t in trades if t["pnl"] < 0)
            scores[name, symbol] = (gain / loss if loss else 0, gain - loss)
            print(f"SONUC {symbol} {name} | {gold_lab.summary(trades, 1000)}")
    for name, trades in everything.items():
        wins = sum(scores[name, s][0] > scores["kiyas_hedefsiz", s][0]
                   and scores[name, s][1] >= 0.9 * scores["kiyas_hedefsiz", s][1]
                   for s in ("GC=F", "SI=F", "PL=F", "HG=F"))
        ordered = sorted(trades, key=lambda t: t["time"])
        print(f"SONUC SEPET {name} | {gold_lab.summary(ordered, 4000)} | gecen metal {wins}/4")


if __name__ == "__main__":
    main()
