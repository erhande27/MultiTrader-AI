from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, HttpUrl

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
    confidence: float
    validation_status: str = "untested"

class Bar(BaseModel):
    timestamp: str
    open: float = Field(gt=0)
    high: float = Field(gt=0)
    low: float = Field(gt=0)
    close: float = Field(gt=0)
    volume: float = Field(default=0, ge=0)

class BreakoutRequest(BaseModel):
    market: Market
    symbol: str = Field(min_length=1, max_length=30)
    timeframe: str = "1h"
    bars: list[Bar] = Field(min_length=100, max_length=20000)
    lookback: int = Field(default=20, ge=5, le=200)
    atr_period: int = Field(default=14, ge=5, le=50)
    stop_atr: float = Field(default=2.5, gt=0, le=10)
    reward_risk: float = Field(default=2.0, gt=0.25, le=10)
    fee_bps: float = Field(default=5.0, ge=0, le=100)
    slippage_bps: float = Field(default=2.0, ge=0, le=100)
    initial_equity: float = Field(default=10000, gt=0)
    risk_fraction: float = Field(default=0.005, gt=0, le=0.02)
