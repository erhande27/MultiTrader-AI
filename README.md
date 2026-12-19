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
`research.py` su anda yalnizca korunmus XAUUSD adayini sinar: breakout, H4, 2.5 ATR stop ve 2R hedef.
Ilk %60 egitim bolumunde uc kronolojik walk-forward penceresi kullanilir; son %40 holdout bolumu aday seciminde kullanilmaz.
Her pencere ayri 1.000 USD sanal portfoyle test edilir. Gecmis test sonucu gelecek kar garantisi degildir.
Komisyon ve kayma oranlari `config.py` icindeki varsayimlardir; BiQuote gercek maliyetleri olarak dogrulanmamistir.

## Aktif strateji (config.py)
- Alis: H4 kapanisi, EMA200 uzerinde ve onceki 48 mumun en yuksek seviyesinin uzerinde olmali; kirilim uzamasi 0.75 ATR'yi asmamali.
- Satis: onceki 24 mumun en dusuk seviyesinin altinda kapanis, stop veya 2R hedef.
- Islem basi risk %0.5; gunluk kayip siniri %2; toplam dusus kilidi %5.
- Sadece uzun pozisyon; aciga satis yok.
- Paper calistiricisi ayarlari dogrudan config.py dosyasindan alir; ayri stop/hedef degeri tanimlamaz.

## XAUUSD veri kaynagi siniri
`paper.py` su anda Yahoo Finance `GC=F` altin vadeli kontratini kullanir; bu BiQuote XAUUSD spot verisi degildir.
BiQuote baglantisi yalnizca fiyat, demo hesap ve OHLC icin salt-okunur dogrulama yapar. BiQuote tarafinda 220 mumluk strateji isindirma ihtiyaci karsilanmadigi icin XAUUSD paper entegrasyonu etkin degildir.
Dukascopy XAUUSD BID gecmisiyle yapilan backtest, GC=F paper akisiyla birebir ayni piyasa/veri kaynagi sayilamaz. Gercek demo entegrasyonundan once ayni sembol, fiyat turu, spread/komisyon ve kayma dogrulanmalidir.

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
