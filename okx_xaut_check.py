"""OKX DEMO XAUT-USDT spot kontrolu; yalnizca okuma, emir gondermez."""
import os

import okx


INSTRUMENT = "XAUT-USDT"


def report(client):
    lines = [
        "OKX XAUT SPOT KONTROLU (DEMO / YALNIZCA OKUMA)",
        f"Mod: {'DEMO' if client.demo else 'GERCEK'} | Adres: {client.base}",
    ]
    problems = 0

    def check(label, action):
        nonlocal problems
        try:
            lines.append(f"TAMAM  {label}: {action()}")
        except Exception as error:
            problems += 1
            # API anahtari, imza veya passphrase asla rapora eklenmez.
            lines.append(f"HATA   {label}: {str(error)[:140]}")

    def instrument():
        info = client.instrument(INSTRUMENT)
        state = info.get("state", "bilinmiyor")
        if state != "live":
            raise okx.OkxError(f"Enstruman islemde degil: state={state}")
        if info.get("quoteCcy") not in (None, "USDT"):
            raise okx.OkxError(f"Beklenmeyen kotasyon para birimi: {info.get('quoteCcy')}")
        return (f"{INSTRUMENT} spot aktif, minSz={info.get('minSz')}, "
                f"lotSz={info.get('lotSz')}, tickSz={info.get('tickSz')}")

    check("Spot enstruman", instrument)
    check("XAUT-USDT son fiyat", lambda: f"{client.ticker(INSTRUMENT):g}")
    check("USDT demo bakiyesi", lambda: f"{client.available('USDT'):g}")
    check("XAUT demo bakiyesi", lambda: f"{client.available('XAUT'):g}")

    lines.append("Emir gonderimi: YAPILMADI")
    lines.append("Sonuc: " + ("OKUMA KONTROLLERİ TAMAM" if not problems else f"{problems} kontrol hatasi"))
    lines.append("Not: Bu test Trade iznini veya emir kabulunu dogrulamaz.")
    return "\n".join(lines)


def main():
    try:
        client = okx.Client.from_env(demo=True, base=os.environ.get("OKX_BASE", okx.BASE))
        text = report(client)
    except okx.OkxError as error:
        text = f"OKX XAUT DEMO KONTROLU\nHATA: {error}. GitHub Secrets'taki uc OKX API degerini kontrol et."
    print(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as file:
            file.write("```\n" + text + "\n```\n")
    if "HATA" in text:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
