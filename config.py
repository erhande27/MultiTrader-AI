"""Tum ayarlar burada. Sistem yalnizca SANAL islem yapar."""
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Config:
    starting_capital: float = 1000.0
    risk_per_trade: float = 0.005       # islem basi risk: %0.5
    max_daily_loss: float = 0.02        # gunluk kayip siniri: %2
    max_total_drawdown: float = 0.05    # toplam dusus siniri: %5
    max_open_positions: int = 3
    max_position_fraction: float = 0.25 # tek islem en fazla bakiyenin %25'i
    fee_rate: float = 0.001
    slippage: float = 0.0005

    # Uc kronolojik dogrulamada secilen aday; yalnizca sanal islem.
    strategy: str = "breakout"          # ema, trend veya breakout
    timeframe_seconds: int = 14400      # 4 saat
    max_data_age_candles: int = 3
    scan_interval_seconds: int = 300

    atr_stop: float = 2.5               # stop = giris - 2.5 x ATR
    reward_ratio: float = 2.0           # kar al = riskin 2 kati

    state_file: str = "state.json"
    stop_file: str = "STOP"             # bu dosya varsa yeni alim yapilmaz

    # Yahoo Finance surekli altin vadeli kontrati; spot XAU/USD degildir.
    # Ana backtest ve paper bot ayni, veri saglayicida desteklenen sembolu kullanir.
    symbols: tuple = (("gold", "GC=F"),)


# VARSAYIM olan maliyetler (komisyon, kayma). Kendi aracinizinkine gore degistirin.
COSTS = {
    "crypto": (0.001, 0.0005),
    "yahoo": (0.001, 0.0005),
    "stock": (0.0001, 0.0005),
    "forex": (0.00002, 0.0001),
    # Varsayimsal altin maliyetleri; araci kurumun gercek spread/komisyonuyla kalibre edilmelidir.
    "gold": (0.0005, 0.0005),
}


def for_market(cfg, market):
    fee, slip = COSTS.get(market, (cfg.fee_rate, cfg.slippage))
    return replace(cfg, fee_rate=fee, slippage=slip)


CONFIG = Config()
