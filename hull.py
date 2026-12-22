"""
HullMA(23) + RSI(14) kesisimi. Mum: (zaman, acilis, yuksek, dusuk, kapanis).

  AL  (long):  kapanis HullMA ustunde VE RSI(14) kendi ortalamasini yukari keser
  SAT (short): kapanis HullMA altinda VE RSI(14) kendi ortalamasini asagi keser
  Stop:        long = HullMA - 1.5 x ATR, short = HullMA + 1.5 x ATR
  Hedef:       riskin 3 kati (RR 1/3)
  Cikis:       yalnizca stop veya hedef; ters sinyal acik pozisyonu kapatmaz

Varsayimlar (TradingView varsayilanlari; grafiktekiler farkliysa buradan degistirin):
RSI ortalamasi = 14 mumluk basit ortalama, ATR = 14 (Wilder).
"""
import strategy

HMA_PERIOD = 23
RSI_PERIOD = 14
RSI_MA_PERIOD = 14
ATR_PERIOD = 14
ATR_MULT = 1.5
REWARD = 3.0
MIN_CANDLES = 60


def wma(values, period):
    window = values[-period:]
    return sum(i * v for i, v in enumerate(window, 1)) / (period * (period + 1) / 2)


def hma(values, period=HMA_PERIOD):
    """TradingView ta.hma: WMA(2*WMA(n/2) - WMA(n), karekok(n)), asagi yuvarlanir."""
    half, root = period // 2, int(period ** 0.5)
    raw = [2 * wma(values[:i], half) - wma(values[:i], period)
           for i in range(len(values) - root + 1, len(values) + 1)]
    return wma(raw, root)


def analyze(candles):
    """Yalnizca KAPANMIS mumlar verilmelidir; sinyal son mumun kapanisina aittir."""
    if len(candles) < MIN_CANDLES:
        return {"action": "HOLD", "atr": 0.0, "score": 0.0, "hma": 0.0}
    window = candles[-strategy.WINDOW:]
    closes = [c[4] for c in window]
    # son RSI_MA_PERIOD + 1 RSI degeri: onceki ve simdiki ortalama icin yeterli
    values = [strategy.rsi(closes[:i], RSI_PERIOD)
              for i in range(len(closes) - RSI_MA_PERIOD, len(closes) + 1)]
    before, now = values[-2], values[-1]
    average_before = sum(values[:-1]) / RSI_MA_PERIOD
    average_now = sum(values[1:]) / RSI_MA_PERIOD
    line, close = hma(closes), closes[-1]
    volatility = strategy.atr(window, ATR_PERIOD)
    action = "HOLD"
    if volatility > 0:
        if before <= average_before and now > average_now and close > line:
            action = "BUY"
        elif before >= average_before and now < average_now and close < line:
            action = "SELL"
    return {"action": action, "atr": volatility, "score": abs(now - average_now), "hma": line}


def stop_price(signal):
    side = -1 if signal["action"] == "BUY" else 1
    return signal["hma"] + side * ATR_MULT * signal["atr"]
