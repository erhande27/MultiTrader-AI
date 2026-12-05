"""
Ileriye donuk SANAL takip. Gercek emir gondermez.
Her calismada START tarihinden bugune ayni kurali bastan hesaplar;
bu yuzden kayit dosyasi gerekmez ve atlanan gunler sorun olmaz.
START ve WEIGHTS degerlerini izleme sirasinda DEGISTIRMEYIN.
"""
import math
import os
from datetime import datetime, timezone

from daily import COST, PERIOD, positions

START = "2026-12-05"
CAPITAL = 1000.0
# kripto toplam %10
WEIGHTS = {"SPY": .20, "QQQ": .20, "EEM": .15, "GLD": .20, "TLT": .15,
           "BTC-USD": .06, "ETH-USD": .04}


def replay(rows, money, start=START):
    """rows: [(tarih, kapanis)], yalnizca tamamlanmis gunler."""
    closes = [r[1] for r in rows]
    held = positions(closes)
    bot = hold = money
    current = trades = 0
    owned = False
    for i in range(1, len(rows)):
        if rows[i][0] <= start:
            continue
        change = closes[i] / closes[i - 1] - 1
        bot *= 1 + current * change
        if owned:
            hold *= 1 + change
        else:
            hold, owned = hold * (1 - COST), True
        if held[i - 1] != current:
            bot *= 1 - COST
            current, trades = held[i - 1], trades + 1
    return {"bot": bot, "hold": hold, "trades": trades, "signal": held[-1],
            "date": rows[-1][0], "close": closes[-1],
            "average": sum(closes[-PERIOD:]) / PERIOD}


def report(data):
    lines = [f"# Sanal takip (baslangic {START})", "",
             "| Varlik | Sinyal | Fiyat / 200 gun ort. | Son veri | Trend $ | Al-tut $ | Islem |",
             "|---|---|---|---|---|---|---|"]
    bot = hold = 0.0
    for symbol, weight in WEIGHTS.items():
        r = replay(data[symbol], CAPITAL * weight)
        bot += r["bot"]
        hold += r["hold"]
        lines.append(f"| {symbol} | {'YATIRIMDA' if r['signal'] else 'NAKITTE'} "
                     f"| {(r['close'] / r['average'] - 1) * 100:+.1f}% | {r['date']} "
                     f"| {r['bot']:.2f} | {r['hold']:.2f} | {r['trades']} |")
    lines += ["", f"**Trend portfoyu: {bot:.2f} $ ({(bot / CAPITAL - 1) * 100:+.2f}%)**",
              f"**Al-tut portfoyu: {hold:.2f} $ ({(hold / CAPITAL - 1) * 100:+.2f}%)**", "",
              "Sinyal bir sonraki islem gununun kapanisinda uygulanir. Yatirim tavsiyesi degildir."]
    return "\n".join(lines)


def main():
    import yfinance as yf
    today = datetime.now(timezone.utc).date().isoformat()
    data = {}
    for symbol in WEIGHTS:
        frame = yf.Ticker(symbol).history(period="3y", interval="1d", auto_adjust=True)
        rows = [(i.date().isoformat(), float(c)) for i, c in frame["Close"].items()
                if math.isfinite(c) and c > 0 and i.date().isoformat() < today]
        if len(rows) <= PERIOD:
            raise SystemExit(f"{symbol}: veri alinamadi veya yetersiz")
        age = (datetime.fromisoformat(today) - datetime.fromisoformat(rows[-1][0])).days
        if age > 7:
            raise SystemExit(f"{symbol}: veri eski ({rows[-1][0]})")
        data[symbol] = rows
    text = report(data)
    print(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as file:
            file.write(text + "\n")


if __name__ == "__main__":
    main()
