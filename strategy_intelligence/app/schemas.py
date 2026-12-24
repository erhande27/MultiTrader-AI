from datetime import datetime, timezone
from typing import Literal
from pydantic import BaseModel, Field, field_validator, model_validator

Market = Literal["gold", "forex", "crypto", "equities", "futures", "unknown"]

class SourceIn(BaseModel):
    platform: str = Field(min_length=1, max_length=40)
    url: str | None = None
    title: str = Field(default="", max_length=300)
    language: str = Field(default="und", max_length=12)
    market: Market = "unknown"
    text: str = Field(min_length=10, max_length=30000)

class StrategyOut(BaseModel):
    id: int
    source_id: int
    name: str
    market: str
    instruments: list[str]
    timeframe: str | None
    direction: str | None
    indicators: list[str]
    entry_clues: list[str]
    exit_clues: list[str]
    strategy_families: list[str] = Field(default_factory=list)
    backtest_support: str = "not_yet_supported"
    confidence: float
    validation_status: str = "untested"

class Bar(BaseModel):
    timestamp: str
    open: float = Field(gt=0, allow_inf_nan=False)
    high: float = Field(gt=0, allow_inf_nan=False)
    low: float = Field(gt=0, allow_inf_nan=False)
    close: float = Field(gt=0, allow_inf_nan=False)
    volume: float = Field(default=0, ge=0, allow_inf_nan=False)

    @field_validator("timestamp")
    @classmethod
    def valid_timestamp(cls, value: str) -> str:
        try:
            datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("timestamp must be ISO-8601") from exc
        return value

    @model_validator(mode="after")
    def valid_ohlc_bounds(self):
        if self.high < max(self.open, self.close, self.low):
            raise ValueError("high must be the highest OHLC value")
        if self.low > min(self.open, self.close, self.high):
            raise ValueError("low must be the lowest OHLC value")
        return self

class BreakoutRequest(BaseModel):
    market: Market
    symbol: str = Field(min_length=1, max_length=30)
    timeframe: str = "1h"
    direction: Literal["long", "short", "both"] = "long"
    market_context: dict = Field(default_factory=dict)
    bars: list[Bar] = Field(min_length=100, max_length=20000)
    lookback: int = Field(default=20, ge=5, le=200)
    atr_period: int = Field(default=14, ge=5, le=50)
    stop_atr: float = Field(default=2.5, gt=0, le=10, allow_inf_nan=False)
    reward_risk: float = Field(default=2.0, gt=0.25, le=10, allow_inf_nan=False)
    fee_bps: float = Field(default=5.0, ge=0, le=100, allow_inf_nan=False)
    slippage_bps: float = Field(default=2.0, ge=0, le=100, allow_inf_nan=False)
    initial_equity: float = Field(default=10000, gt=0, allow_inf_nan=False)
    risk_fraction: float = Field(default=0.005, gt=0, le=0.02, allow_inf_nan=False)

    @model_validator(mode="after")
    def chronological_bars(self):
        stamps = [datetime.fromisoformat(bar.timestamp.replace("Z", "+00:00")) for bar in self.bars]
        stamps = [stamp.replace(tzinfo=timezone.utc) if stamp.tzinfo is None else stamp.astimezone(timezone.utc) for stamp in stamps]
        if any(current <= previous for previous, current in zip(stamps, stamps[1:])):
            raise ValueError("bars must have unique, strictly increasing timestamps")
        return self


class YouTubeCollectionRequest(BaseModel):
    market: Market
    terms: list[str] = Field(min_length=1, max_length=5)
    languages: list[str] = Field(default_factory=lambda: ["en"], max_length=5)
    limit: int = Field(default=10, ge=1, le=25)

    @field_validator("terms")
    @classmethod
    def clean_terms(cls, values):
        cleaned = [value.strip() for value in values if value and value.strip()]
        if not cleaned:
            raise ValueError("At least one non-empty search term is required.")
        return cleaned



class OrderFlowBar(BaseModel):
    timestamp: str
    buy_volume: float = Field(ge=0, allow_inf_nan=False)
    sell_volume: float = Field(ge=0, allow_inf_nan=False)

    @field_validator("timestamp")
    @classmethod
    def valid_orderflow_timestamp(cls, value: str) -> str:
        try:
            datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("timestamp must be ISO-8601") from exc
        return value

    @model_validator(mode="after")
    def has_volume(self):
        if self.buy_volume + self.sell_volume <= 0:
            raise ValueError("buy_volume plus sell_volume must be positive.")
        return self

class StrategyBacktestRequest(BreakoutRequest):
    strategy_family: Literal["breakout", "trend_following", "mean_reversion", "momentum", "scalping", "order_flow"]
    fast_period: int = Field(default=10, ge=2, le=100)
    slow_period: int = Field(default=30, ge=3, le=200)
    rsi_period: int = Field(default=14, ge=5, le=50)
    oversold: float = Field(default=30, gt=0, lt=50, allow_inf_nan=False)
    overbought: float = Field(default=70, gt=50, lt=100, allow_inf_nan=False)
    momentum_period: int = Field(default=10, ge=2, le=100)
    momentum_threshold_pct: float = Field(default=0.25, gt=0, le=10, allow_inf_nan=False)
    scalp_max_holding_bars: int = Field(default=5, ge=1, le=60)
    order_flow_bars: list[OrderFlowBar] | None = None
    order_flow_imbalance_threshold: float = Field(default=0.25, gt=0, lt=1, allow_inf_nan=False)
    folds: int = Field(default=3, ge=2, le=5)

    @model_validator(mode="after")
    def validate_strategy_parameters(self):
        if self.strategy_family in {"trend_following", "scalping"} and self.fast_period >= self.slow_period:
            raise ValueError("fast_period must be lower than slow_period.")
        if self.strategy_family == "mean_reversion" and self.oversold >= self.overbought:
            raise ValueError("oversold must be lower than overbought.")
        if self.strategy_family == "scalping" and self.timeframe not in {"1m", "3m", "5m", "15m"}:
            raise ValueError("The EMA scalp prototype requires a 1m, 3m, 5m, or 15m timeframe.")
        if self.strategy_family == "order_flow":
            if self.order_flow_bars is None or len(self.order_flow_bars) != len(self.bars):
                raise ValueError("order_flow_bars must be supplied with one record per OHLC bar.")
            if [x.timestamp for x in self.order_flow_bars] != [x.timestamp for x in self.bars]:
                raise ValueError("order_flow_bars timestamps must exactly match OHLC bar timestamps.")
        return self
