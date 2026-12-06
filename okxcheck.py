"""
OKX BAGLANTI KONTROLU: yalnizca OKUR, hicbir emir GONDERMEZ.
Anahtar, parola ve gizli anahtar hicbir yere yazdirilmaz.
"""
import os

import executor
import market_data
import okx
import tracker

LIMIT = 0.02  # OKX ile Yahoo fiyati arasinda izin verilen fark


def yahoo_price(symbol):
    rows = market_data.fetch("yahoo", symbol, 100)
    return rows[-1][4] if rows else None


def report(client, get_yahoo=yahoo_price):
    lines, problems = [], 0

    def check(label, action):
        nonlocal problems
        try:
            lines.append(f"TAMAM  {label}: {action()}")
        except Exception as error:
            problems += 1
            lines.append(f"HATA   {label}: {str(error)[:160]}")

    for symbol in executor.ALLOWED:
        inst = executor.inst_of(symbol)

        def market():
            info, price = client.instrument(inst), client.ticker(inst)
            ref = get_yahoo(symbol)
            note = "Yahoo fiyati yok"
            if ref:
                diff = price / ref - 1
                note = f"Yahoo farki {diff * 100:+.2f}%" + ("  DIKKAT: fark buyuk" if abs(diff) > LIMIT else "")
            return f"fiyat {price:g}, en kucuk emir {info['minSz']}, adim {info['lotSz']}, {note}"
        check(inst, market)
    check("USDT bakiyesi", lambda: f"{client.available('USDT'):g}")
    check("Acik koruma emirleri", lambda: f"{len(client.pending_stops())} adet")
    def holdings():
        found = {s: client.available(s[:-4]) for s in executor.ALLOWED}
        present = ", ".join(f"{s[:-4]} {v:g}" for s, v in found.items() if v)
        return (f"hesapta onceden var: {present}. Demo hesaplarda hazir bakiye normaldir; "
                "calistirici bunlara dokunmaz, yalnizca kendi aldigini satar") if present else "hazir coin yok"
    check("Mevcut coin bakiyesi (bilgi)", holdings)
    head = ["OKX BAGLANTI KONTROLU (yalnizca okuma)",
            f"Mod: {'DEMO' if client.demo else 'GERCEK'} | Adres: {client.base}",
            "Sonuc: " + ("HER SEY TAMAM" if not problems else f"{problems} sorun var")]
    return "\n".join(head + lines)


def main():
    base = os.environ.get("OKX_BASE", okx.BASE)
    try:
        client = okx.Client.from_env(demo=True, base=base)
    except okx.OkxError as error:
        text = f"OKX BAGLANTI KONTROLU\nHATA: {error}. GitHub Secrets'taki 3 OKX adini kontrol et."
    else:
        text = report(client)
    print(text)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as file:
            file.write("```\n" + text + "\n```\n")
    if os.environ.get("TELEGRAM_TOKEN"):
        tracker.send(text)


if __name__ == "__main__":
    main()
