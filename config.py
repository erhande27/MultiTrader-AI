"""Tum ayarlar burada. Sistem yalnizca SANAL islem yapar."""
from dataclasses import dataclass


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

    timeframe_seconds: int = 3600       # 1 saatlik mum
    max_data_age_candles: int = 3       # daha eski veriyle islem yapilmaz
    scan_interval_seconds: int = 300

    atr_stop: float = 2.0               # stop = giris - 2 x ATR
    reward_ratio: float = 2.0           # kar al = riskin 2 kati

    state_file: str = "state.json"
    stop_file: str = "STOP"             # bu dosya varsa yeni alim yapilmaz

    # Yalnizca USD karsiligi pariteler (kur donusumu gerekmesin diye)
    symbols: tuple = (
        ("crypto", "BTC/USDT"), ("crypto", "ETH/USDT"), ("crypto", "SOL/USDT"),
        ("stock", "AAPL"), ("stock", "MSFT"), ("stock", "NVDA"),
        ("forex", "EURUSD=X"), ("forex", "GBPUSD=X"), ("forex", "AUDUSD=X"),
    )


CONFIG = Config()
