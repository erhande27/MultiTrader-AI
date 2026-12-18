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
    gap_stress_fraction: float = 0.08   # stopun otesinde ek %8 acilis boslugu senaryosu
    fee_rate: float = 0.001
    slippage: float = 0.0005

    strategy: str = "ema"               # ema, trend veya breakout
    timeframe_seconds: int = 3600       # 3600 = 1 saat, 14400 = 4 saat
    max_data_age_candles: int = 3       # daha eski veriyle islem yapilmaz
    scan_interval_seconds: int = 300

    atr_stop: float = 2.0               # stop = giris - 2 x ATR
    reward_ratio: float = 2.0           # kar al = riskin 2 kati

    state_file: str = "state.json"
    stop_file: str = "STOP"             # bu dosya varsa yeni alim yapilmaz

    # Yalnizca USD karsiligi pariteler (kur donusumu gerekmesin diye)
    symbols: tuple = (
        ("yahoo", "BTC-USD"), ("yahoo", "ETH-USD"), ("yahoo", "SOL-USD"),
        ("stock", "AAPL"), ("stock", "MSFT"), ("stock", "NVDA"),
        ("forex", "EURUSD=X"), ("forex", "GBPUSD=X"), ("forex", "AUDUSD=X"),
    )


# VARSAYIM olan maliyetler (komisyon, kayma). Kendi aracinizinkine gore degistirin.
COSTS = {
    "crypto": (0.001, 0.0005),
    "yahoo": (0.001, 0.0005),     # Yahoo'dan gelen kripto
    "stock": (0.0001, 0.0005),
    "forex": (0.00002, 0.0001),
}


def for_market(cfg, market):
    fee, slip = COSTS.get(market, (cfg.fee_rate, cfg.slippage))
    return replace(cfg, fee_rate=fee, slippage=slip)


CONFIG = Config()
