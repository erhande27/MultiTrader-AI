"""
Ileriye donuk SANAL takip. Gercek emir gondermez.
Her calismada START tarihinden bugune ayni kurali bastan hesaplar;
bu yuzden kayit dosyasi gerekmez ve atlanan gunler sorun olmaz.
START ve WEIGHTS degerlerini izleme sirasinda DEGISTIRMEYIN.
"""
import json
import math
import os
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone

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


def changes(data, today):
    """Dun kapanan mumda sinyali degisen varliklar. Ayni degisim tekrar bildirilmez."""
    found = []
    for symbol in WEIGHTS:
        rows = data[symbol]
        if (date.fromisoformat(today) - date.fromisoformat(rows[-1][0])).days != 1:
            continue
        held = positions([r[1] for r in rows])
        if held[-1] != held[-2]:
            state = "YATIRIMA GIR" if held[-1] else "NAKITE GEC"
            found.append(f"{symbol}: {state} (kapanis {rows[-1][1]:.2f}, {rows[-1][0]})")
    return found


def message(data, today, manual):
    """Gonderilecek metin; bildirilecek bir sey yoksa None."""
    found = changes(data, today)
    if found:
        return "Sinyal degisti (SANAL takip):\n" + "\n".join(found)
    if manual:
        status = [f"{s}: {'YATIRIMDA' if positions([r[1] for r in data[s]])[-1] else 'NAKITTE'}"
                  for s in WEIGHTS]
        return "Deneme mesaji. Guncel durum:\n" + "\n".join(status)
    return None


def send(text):
    token = os.environ.get("TELEGRAM_TOKEN", "").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        raise SystemExit("Telegram ayarli degil: TELEGRAM_TOKEN / TELEGRAM_CHAT_ID eksik")
    body = urllib.parse.urlencode({"chat_id": chat, "text": text}).encode()
    try:
        request = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data=body,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))
        if payload.get("ok") is not True or not isinstance(payload.get("result"), dict):
            description = str(payload.get("description", "Telegram API yanit vermedi"))[:160]
            raise RuntimeError(description)
        if not payload["result"].get("message_id"):
            raise RuntimeError("Telegram API basarili yanitinda message_id yok")
    except Exception as error:
        # Bot tokeni veya sohbet adresi hata kaydina yazilmaz.
        code = getattr(error, "code", type(error).__name__)
        raise SystemExit(f"Telegram mesaji onaylanmadi: {code}") from None
    print(f"Telegram mesaji API tarafindan onaylandi (id={payload['result']['message_id']})")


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
    note = message(data, today, os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch")
    if note:
        send(note)


if __name__ == "__main__":
    import alerts
    alerts.run("Takip botu", main)
