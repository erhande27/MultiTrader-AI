from fastapi.testclient import TestClient
from app import db, main

def make_bars(n):
    import math
    bars, previous = [], 100.0
    for i in range(n):
        close = 100 + 0.025 * i + 3.5 * math.sin(i / 7.0)
        bars.append({
            "timestamp": f"2026-01-{1 + i // 24:02d}T{i % 24:02d}:00:00+00:00",
            "open": previous, "high": max(previous, close) + 0.7,
            "low": min(previous, close) - 0.7, "close": close, "volume": 1000,
        })
        previous = close
    return bars

def test_strategy_endpoint_dispatches_breakout_to_breakout_engine(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "route.sqlite3")
    db.init_db()
    called = {"breakout": False}
    def fake_breakout(payload):
        called["breakout"] = True
        return {
            "trades": [],
            "metrics": {
                "closed_trades": 0, "total_trades": 0, "win_rate": None,
                "profit_factor": None, "net_pnl": 0, "expectancy_r": None,
                "max_drawdown_pct": 0, "out_of_sample": {
                    "closed_trades": 0, "profit_factor": None, "expectancy_r": None
                },
            },
        }
    monkeypatch.setattr(main, "run_breakout", fake_breakout)
    request = {
        "strategy_family": "breakout", "market": "gold", "symbol": "XAUUSD",
        "timeframe": "1h", "direction": "both", "bars": make_bars(140),
        "lookback": 10, "atr_period": 10, "stop_atr": 2, "reward_risk": 2,
        "fee_bps": 1, "slippage_bps": 1, "initial_equity": 10000,
        "risk_fraction": 0.005, "market_context": {},
    }
    with TestClient(main.app) as client:
        response = client.post("/backtests/strategy", json=request)
    assert response.status_code == 200
    assert called["breakout"] is True
    assert response.json()["metrics"]["strategy_family"] == "breakout"
    assert response.json()["evaluation"]["status"] == "manual_review"
