"""
JOKER: kendi gostergen buraya. TradingView (Pine) kodu otomatik cevrilmez;
Python'a elle cevrilip signal() icine yazilir. Su anki icerik yalnizca ORNEKTIR.
candles: KAPANMIS mumlar (zaman, acilis, yuksek, dusuk, kapanis, hacim)
"""


def signal(candles):
    """'BUY', 'SELL' veya 'HOLD' dondurur."""
    if len(candles) < 51:
        return "HOLD"
    closes = [c[4] for c in candles]
    average = sum(closes[-50:]) / 50
    previous = sum(closes[-51:-1]) / 50
    if closes[-2] <= previous and closes[-1] > average:
        return "BUY"
    if closes[-1] < average:
        return "SELL"
    return "HOLD"
