import pytest
from pydantic import ValidationError
from app.schemas import Bar, BreakoutRequest

def sample_bars():
    return [Bar(timestamp=f"2026-01-{1 + i // 24:02d}T{i % 24:02d}:00:00Z",
                open=100, high=102, low=99, close=101, volume=10)
            for i in range(100)]

def test_bar_rejects_impossible_ohlc():
    with pytest.raises(ValidationError):
        Bar(timestamp="2026-01-01T00:00:00Z", open=100, high=99,
            low=98, close=100, volume=1)

def test_backtest_rejects_duplicate_or_unsorted_timestamps():
    bars = sample_bars()
    bars[10] = bars[9]
    with pytest.raises(ValidationError):
        BreakoutRequest(market="gold", symbol="XAUUSD", bars=bars)

def test_backtest_accepts_ordered_ohlcv():
    request = BreakoutRequest(market="gold", symbol="XAUUSD", bars=sample_bars())
    assert len(request.bars) == 100
