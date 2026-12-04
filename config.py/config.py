
from dataclasses import dataclass

@dataclass(frozen=True)
class TradingConfig:
    starting_capital: float = 1000.0

    max_risk_per_trade: float = 0.005
    max_daily_loss: float = 0.02
    max_total_drawdown: float = 0.05

    supported_markets: tuple = (
        "Forex",
        "Crypto",
        "Stocks"
    )

    trading_mode: str = "PAPER"
    real_trading_enabled: bool = False

    emergency_stop: bool = False

CONFIG = TradingConfig()
