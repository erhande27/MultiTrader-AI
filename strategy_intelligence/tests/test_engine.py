from app.extractor import extract
from app.backtest import run_breakout

def test_extractor_finds_gold_h4_breakout():
    result = extract("I trade XAUUSD on 4h. Buy the breakout with RSI and ATR stop loss, target 2R.")
    assert result["market"] == "gold"
    assert result["timeframe"] == "4h"
    assert "RSI" in result["indicators"]
    assert "breakout" in result["entry_clues"]

def test_backtest_returns_metrics_and_no_fake_win_rate():
    bars = []
    price = 100.0
    for i in range(160):
        # Deterministic rising market with small pullbacks and breakout bars.
        price += 0.35 if i % 9 else -0.15
        bars.append({"timestamp": str(i), "open": price-0.1, "high": price+0.5,
                     "low": price-0.5, "close": price, "volume": 100})
    payload = {"bars": bars, "lookback": 10, "atr_period": 5, "stop_atr": 2.0,
               "reward_risk": 2.0, "fee_bps": 5.0, "slippage_bps": 2.0,
               "initial_equity": 10000.0, "risk_fraction": 0.005}
    result = run_breakout(payload)
    assert "metrics" in result
    assert "in_sample" in result["metrics"]
    assert "out_of_sample" in result["metrics"]
    assert result["metrics"]["drawdown_method"] == "bar_close_mark_to_market"

    assert "closed_trades" in result["metrics"]["out_of_sample"]
    assert result["metrics"]["total_trades"] >= 0
    if result["metrics"]["closed_trades"] == 0:
        assert result["metrics"]["win_rate"] is None

def test_unknown_market_is_not_guessed():
    assert extract("I use RSI and MACD for entries")["market"] == "unknown"


def test_short_breakout_generates_short_side_trades():
    bars = []
    price = 200.0
    for i in range(160):
        price -= 1.0
        bars.append({"timestamp": str(i), "open": price+0.1, "high": price+0.5,
                     "low": price-0.5, "close": price, "volume": 100})
    payload = {"bars": bars, "lookback": 10, "atr_period": 5, "stop_atr": 2.0,
               "reward_risk": 2.0, "fee_bps": 1.0, "slippage_bps": 1.0,
               "initial_equity": 10000.0, "risk_fraction": 0.005, "direction": "short"}
    result = run_breakout(payload)
    assert result["metrics"]["direction"] == "short"
    assert result["metrics"]["total_trades"] > 0
    assert all(t["side"] == "short" for t in result["trades"])
