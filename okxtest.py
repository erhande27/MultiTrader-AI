"""
OKX DEMO EMIR DENEMESI (elle baslatilir): kucuk alim -> borsada stop -> satim.
YALNIZCA DEMO hesap. Istemci demo=True ile kurulur; gercek hesap bu dosyada kurulamaz.
Bot kararlarina bagli degildir.
"""
import os
import time

import executor
import okx
import tracker

USD = 20.0
SYMBOL = "BTC-USD"


def run(client, usd=USD, now=None, sleep=time.sleep, stop_file=executor.STOP_FILE):
    inst = executor.inst_of(SYMBOL)
    base = inst.split("-")[0]
    key = f"t{int(now or time.time())}"
    lines, qty = [], None
    before_coin, before_usdt = client.total(base), client.total("USDT")
    lines.append(f"Baslangic: {base} {before_coin:g}, USDT {before_usdt:g}")
    try:
        price = client.ticker(inst)
        result = executor.buy(client, SYMBOL, usd, price * 0.97, before_usdt, key, sleep, stop_file)
        qty = result["qty"]
        lines.append(f"1) ALIM tamam: {qty:g} {base}, ortalama fiyat {result['price']:g}")
        stops = executor.own_stops(client, inst)
        lines.append(f"2) BORSA STOP: {'VAR (' + str(len(stops)) + ' adet)' if stops else 'YOK  <- SORUN'}")
        if not stops:
            raise okx.OkxError("Stop emri gorunmuyor")
        got = client.total(base) - before_coin
        free = client.available(base) - before_coin
        lines.append(f"3) Toplam bakiye artisi: {got:g} {base} (kayitli {qty:g}); "
                     f"kullanilabilir artis {free:g} (stop kilitler)")
        if abs(got - qty) > max(qty * 0.02, 1e-8):
            raise okx.OkxError("Bakiye kayitla uyusmuyor  <- SORUN")
    except Exception as error:
        lines.append(f"HATA: {str(error)[:200]}")
    finally:
        held = client.total(base) - before_coin
        if qty is not None or held > 1e-9:
            try:
                done = executor.sell(client, SYMBOL, qty if qty is not None else held, key + "s", sleep)
                lines.append("4) SATIM tamam" if done else "4) Satilacak bir sey kalmamis")
            except Exception as error:
                lines.append(f"4) SATIM HATASI: {str(error)[:200]}  <- ELLE KONTROL ET")
    left = executor.own_stops(client, inst)
    after_coin, after_usdt = client.total(base), client.total("USDT")
    cost = before_usdt - after_usdt
    lines += [f"5) Acik stop kaldi mi: {'EVET  <- SORUN' if left else 'hayir'}",
              f"Bitis: {base} {after_coin:g} (fark {after_coin - before_coin:+.8f}), "
              f"USDT {after_usdt:g} (maliyet {cost:.4f})"]
    ok = not any("SORUN" in x or "HATA" in x for x in lines)
    return ok, lines


def main():
    if os.environ.get("ONAY", "").strip() != "EVET":
        raise SystemExit("Onay verilmedi (ONAY=EVET gerekli)")
    client = okx.Client.from_env(demo=True, base=os.environ.get("OKX_BASE", okx.BASE))
    ok, lines = run(client)
    text = "\n".join(["OKX DEMO EMIR DENEMESI", f"Sonuc: {'BASARILI' if ok else 'SORUN VAR'}", *lines])
    print(text)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as file:
            file.write("```\n" + text + "\n```\n")
    if os.environ.get("TELEGRAM_TOKEN"):
        tracker.send(text)
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
