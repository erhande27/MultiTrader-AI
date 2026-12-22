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
Tum varliklar tek 1.000 USD sanal hesapta, ortak nakit ve pozisyon/risk sinirlariyla test edilir; esit agirlikli al-tut karsilastirmasi da ayni sermayeyle yapilir.
Secilen ayari `config.py` icine elle yazin. Maliyetler `config.py` COSTS icinde varsayimdir. Gecmis test sonucu gelecek kar garantisi degildir.

## Al-sat botu stratejisi: HullMA(23) + RSI(14)
**Canli ayar:** XU030 + 18 BIST30 hissesi, GUNLUK mum, yalnizca LONG, sanal TL hesap.
Asagidaki SHORT kurali kodda duruyor ama kapali (`long_only`).
Endeks filtresi: XU030 gunluk kapanisi EMA50 ustunde degilse yeni alim yok.

- AL: gunluk mum HullMA(23) ustunde VE RSI(14) 14'luk ortalamasini yukari keser
- SHORT: mum HullMA(23) altinda kapanir VE RSI ortalamasini asagi keser
- Stop: HullMA -/+ 1.5 x ATR(14); hedef: riskin 3 kati; cikis yalnizca stop veya hedef
- Ek suzgec (haber, SNIPER, FORVET) yok; risk sinirlari ve STOP dosyasi gecerli
- Otomatik calisan tek strateji budur; haber ekibi ve ozel botlar yalnizca elle calisir
- Short yalnizca sanal hesapta; OKX demo golgesi (spot) short aynalamaz

## Diger stratejiler (main.py backtest, haber ekibi, ozel botlar)
- Alis: EMA20 > EMA50, fiyat EMA20 ustunde, RSI 50-70
- Satis: stop (2 x ATR), kar al (riskin 2 kati) veya EMA20 < EMA50
- Bu bolumdeki stratejiler yalnizca alis yonludur

## Risk
Islem basi %0.5, gunluk %2 (UTC gunu), toplam %5 (kalici kilit), en fazla 3 pozisyon.
Sinirlar yeni alimi durdurur; ani fiyat boslugunda kayip siniri asabilir.

- Acil durdurma: klasorde `STOP` adli dosya olusturun (acik pozisyonlarin cikislari surer).
- Sifirlama: `state.json` dosyasini silin.
- Stoplar yalnizca bot calisirken kontrol edilir.

## SNIPER GUARD (paper-only)
Every entry is screened by independent sentinels before it reaches the paper broker:
- Three strategy voters (EMA, trend, breakout); at least two must vote BUY.
- A long-term EMA200 regime filter blocks long entries below the trend.
- A market-specific ATR/price ceiling blocks unusually volatile entries.
- The same guard is applied in historical backtests and the live paper loop.
- The guard is a hypothesis to test, not a profitability guarantee. Real orders remain disabled.


## FORVET & DEFANS takimi (paper-only)
- **FORVET / Opportunity Hunter:** pozitif ana sinyal, EMA trend uyumu, RSI ve momentum kalitesini kontrol eder; zayif veya asiri isinmis firsatlari reddeder.
- **DEFANS / Capital Guardian:** gunluk/toplam kayip kilidi, acik pozisyon siniri, nakit ve pozisyon risk butcesini emirden once yeniden denetler.
- Islem ancak mevcut SNIPER GUARD + FORVET + DEFANS onaylarinin hepsinden gecerse sanal broker'a ulasir.
- Bu katmanlar kar garantisi vermez; amac kotu girisleri azaltmak ve sermaye riskini sinirlamaktir.
