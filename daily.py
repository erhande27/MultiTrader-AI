"""
Gunluk trend arastirmasi (yalnizca olcum, islem yapmaz).
Kural onceden sabittir, ayar aranmaz:
  kapanis 200 gunluk ortalamanin %1 ustundeyse yatirimda, %1 altindaysa nakitte.
Sinyalden sonraki gunun kapanisinda islem varsayilir.
"""
SYMBOLS = ("SPY", "QQQ", "EEM", "GLD", "TLT", "BTC-USD", "ETH-USD")
PERIOD, BAND, COST = 200, 0.01, 0.0015


def positions(closes):
    """Her gun kapanisinda istenen durum: 1 yatirimda, 0 nakit."""
    out, held = [], 0
    for i, close in enumerate(closes):
        if i >= PERIOD - 1:
            average = sum(closes[i - PERIOD + 1:i + 1]) / PERIOD
            if close > average * (1 + BAND):
                held = 1
            elif close < average * (1 - BAND):
                held = 0
        out.append(held)
    return out


def measure(closes, held, start, end, years):
    """held=None ise al-tut. Donus: yillik getiri %, en buyuk dusus %, islem."""
    value = peak = 1.0
    drawdown, current, trades = 0.0, 0, 0
    for i in range(start, end):
        value *= 1 + current * (closes[i] / closes[i - 1] - 1)
        # i-1 sinyali i kapanisinda uygulanir
        wanted = 1 if held is None else held[i - 1]
        if wanted != current:
            value *= 1 - COST
            current, trades = wanted, trades + 1
        peak = max(peak, value)
        drawdown = max(drawdown, 1 - value / peak)
    return (value ** (1 / years) - 1) * 100, drawdown * 100, trades


def analyze(rows):
    """rows: [(zaman_saniye, kapanis)]. Iki ayri donem olculur."""
    times, closes = [r[0] for r in rows], [r[1] for r in rows]
    held = positions(closes)
    middle = (PERIOD + 1 + len(rows)) // 2
    result = []
    for start, end in ((PERIOD + 1, middle), (middle, len(rows))):
        years = (times[end - 1] - times[start - 1]) / (365.25 * 86400)
        result.append((measure(closes, held, start, end, years),
                       measure(closes, None, start, end, years), years))
    return result


def main():
    import math
    import yfinance as yf
    print("yillik = yillik bilesik getiri, dusus = zirveden en buyuk kayip")
    totals = []
    for symbol in SYMBOLS:
        try:
            data = yf.Ticker(symbol).history(period="max", interval="1d", auto_adjust=True)
            rows = [(i.timestamp(), float(c)) for i, c in data["Close"].items()
                    if math.isfinite(c) and c > 0]
        except Exception as error:
            print(symbol, "veri alinamadi:", error)
            continue
        if len(rows) < PERIOD + 600:
            print(symbol, "yetersiz veri")
            continue
        print(f"\n{symbol}")
        for number, (bot, hold, years) in enumerate(analyze(rows), 1):
            print(f" Donem {number} ({years:.1f} yil)")
            print(f"  trend : yillik {bot[0]:+.1f}%  dusus {bot[1]:.0f}%  islem {bot[2]}")
            print(f"  al-tut: yillik {hold[0]:+.1f}%  dusus {hold[1]:.0f}%")
            totals.append((bot, hold))
    if not totals:
        raise SystemExit("Hic veri alinamadi")
    n = len(totals)
    print(f"\nOZET ({n} olcum)")
    print(f" Trend artida: {sum(b[0] > 0 for b, h in totals)}/{n}")
    print(f" Getiride al-tutu gecen: {sum(b[0] > h[0] for b, h in totals)}/{n}")
    print(f" Dususu al-tuttan az: {sum(b[1] < h[1] for b, h in totals)}/{n}")
    print(f" Ortalama yillik: trend {sum(b[0] for b, h in totals) / n:+.1f}%  al-tut {sum(h[0] for b, h in totals) / n:+.1f}%")
    print(f" Ortalama dusus : trend {sum(b[1] for b, h in totals) / n:.0f}%  al-tut {sum(h[1] for b, h in totals) / n:.0f}%")


if __name__ == "__main__":
    main()
