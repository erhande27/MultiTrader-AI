"""OKX XAUT DEMO KONTROLU: yalnizca okur, emir gondermez."""
import os

import okx


def report(client, inst_id="XAUT-USDT"):
    lines = ["OKX ALTIN/XAUT KONTROLU (YALNIZCA OKUMA)",
             f"Mod: {'DEMO' if client.demo else 'GERCEK'} | Enstruman: {inst_id}"]
    info = client.instrument(inst_id)
    price = client.ticker(inst_id)
    lines.append(f"Enstruman: {info.get('instId', inst_id)} | Durum: {info.get('state', 'bilinmiyor')}")
    lines.append(f"Son fiyat: {price:g} {info.get('quoteCcy', 'karsi para')}")
    lines.append(f"Minimum miktar: {info.get('minSz', 'bilinmiyor')} | Adim: {info.get('lotSz', 'bilinmiyor')} | Fiyat adimi: {info.get('tickSz', 'bilinmiyor')}")
    lines.append(f"XAUT toplam bakiye: {client.total('XAUT'):g}")
    lines.append(f"USDT kullanilabilir bakiye: {client.available('USDT'):g}")
    lines.append("EMIR GONDERILMEDI: Bu kontrol sadece enstruman, fiyat ve bakiyeyi okur.")
    return "\n".join(lines)


def main():
    inst_id = os.environ.get("OKX_GOLD_INST_ID", "XAUT-USDT").strip().upper()
    try:
        client = okx.Client.from_env(demo=True, base=os.environ.get("OKX_BASE", okx.BASE))
        text = report(client, inst_id)
    except Exception as error:
        text = "OKX ALTIN/XAUT KONTROLU\nBAGLANTI/URUN HATASI: " + str(error)[:200]
        print(text)
        raise SystemExit(1) from None
    print(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as file:
            file.write("```text\n" + text + "\n```\n")


if __name__ == "__main__":
    main()
