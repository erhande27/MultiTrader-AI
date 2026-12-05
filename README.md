# MultiTrader AI v2 - Sanal Al-Sat Botu

**Yalnizca sanal islem.** Gercek emir gondermez. Kar garantisi yoktur.

## Kurulum
    pip install -r requirements.txt

## Kullanim
    python -m unittest        # testler
    python main.py demo       # sahte veriyle deneme (internet gerekmez)
    python main.py backtest   # gercek gecmis veri testi
    python main.py once       # tek tur
    python main.py loop       # surekli calisma
    python main.py status     # hesap durumu

Python 3.9 veya ustu gerekir.

## Karsilastirma
`python main.py backtest`: 3 strateji x 2 zaman dilimi; secim ilk %60 veride, sinama son %40 veride.
Secilen ayari `config.py` icine elle yazin. Maliyetler `config.py` COSTS icinde varsayimdir.

## Strateji (varsayilan: ema)
- Alis: EMA20 > EMA50, fiyat EMA20 ustunde, RSI 50-70
- Satis: stop (2 x ATR), kar al (riskin 2 kati) veya EMA20 < EMA50
- Yalnizca alis yonlu (aciga satis yok)

## Risk
Islem basi %0.5, gunluk %2 (UTC gunu), toplam %5 (kalici kilit), en fazla 3 pozisyon.
Sinirlar yeni alimi durdurur; ani fiyat boslugunda kayip siniri asabilir.

- Acil durdurma: klasorde `STOP` adli dosya olusturun (acik pozisyonlarin cikislari surer).
- Sifirlama: `state.json` dosyasini silin.
- Stoplar yalnizca bot calisirken kontrol edilir.
